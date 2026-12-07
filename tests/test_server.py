import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from altyazi.ocr import OcrLine
from altyazi.overlay import OverlayRenderer
from altyazi.pipeline import SubtitleProcessor
from altyazi.region import Region
from altyazi.server import Devices, create_app
from altyazi.session import History, HistoryEntry, LiveSession
from altyazi.store import AppStore
from altyazi.synth import subtitle_frame
from altyazi.translate.chain import TranslatorChain
from fakes import FakeOcr, FakeTranslator

TOKEN = "test-token"


class ListSource:
    live = False
    fps = 30.0

    def __init__(self, frames, delay=0.01):
        self.frames = list(frames)
        self.delay = delay
        self.closed = False

    def read(self):
        time.sleep(self.delay)
        return self.frames.pop(0) if self.frames else None

    def close(self):
        self.closed = True


class FakeDevices(Devices):
    def cameras(self):
        return [0, 2]

    def monitors(self):
        return [{"x": 0, "y": 0, "width": 1920, "height": 1080, "index": 0}]

    def probe(self, index, seconds, settings):
        return {"results": [], "verdict": f"probe {index} {seconds}"}

    def grab(self, settings, source):
        return np.zeros((720, 1280, 3), np.uint8)


def _frames(n):
    frame, box = subtitle_frame("Stay close to me.", 640, 360)
    region = Region(0.08, 0.70, 0.92, 0.97)
    rx0, ry0, _, _ = region.to_pixels(640, 360)
    line = OcrLine(
        "Stay close to me.", 0.95, (box[0] - rx0, box[1] - ry0, box[2] - rx0, box[3] - ry0)
    )
    return [frame.copy() for _ in range(n)], line


def _processor_factory(line):
    def factory(settings):
        chain = TranslatorChain([FakeTranslator("fake")])
        return SubtitleProcessor(
            Region.from_tuple(settings.region), FakeOcr([line]), chain, OverlayRenderer()
        )

    return factory


@pytest.fixture
def env(tmp_path: Path):
    frames, line = _frames(400)
    store = AppStore(tmp_path / "settings.json")
    session = LiveSession(
        store.to_settings,
        processor_factory=_processor_factory(line),
        source_factory=lambda settings, source: ListSource(list(frames)),
        window_factory=None,
    )
    calls = []

    def translator_factory(name, base_url, api_key, model, **kwargs):
        calls.append((name, model, kwargs["system_prompt"]))
        if api_key.endswith("bad"):
            return FakeTranslator(name, fail_with=RuntimeError("HTTP 401"))
        return FakeTranslator(name)

    app = create_app(
        store, session, token=TOKEN, devices=FakeDevices(), translator_factory=translator_factory
    )
    client = TestClient(app, headers={"X-Altyazi-Token": TOKEN})
    yield store, session, client, calls
    session.stop()


def test_token_required(env):
    store, session, client, _ = env
    bare = TestClient(client.app)
    assert bare.get("/api/config").status_code == 403
    assert bare.get("/api/config", headers={"X-Altyazi-Token": "wrong"}).status_code == 403
    assert client.get("/api/config").status_code == 200


def test_config_and_settings_roundtrip(env):
    store, session, client, _ = env
    data = client.get("/api/config").json()
    assert data["ui"] == {"theme": "system", "language": "tr"}
    r = client.put("/api/settings", json={"band_opacity": 0.6, "max_font_size": 40})
    assert r.status_code == 200
    assert r.json()["settings"]["band_opacity"] == 0.6
    assert client.put("/api/settings", json={"band_opacity": 2}).status_code == 400
    assert client.put("/api/settings", json={"providers": []}).status_code == 400
    assert client.post("/api/settings/reset").json()["settings"]["band_opacity"] == 1.0
    assert client.put("/api/ui", json={"theme": "dark"}).json()["ui"]["theme"] == "dark"
    assert client.put("/api/ui", json={"theme": "pink"}).status_code == 400


def test_key_management(env):
    store, session, client, calls = env
    r = client.post("/api/keys", json={"provider": "groq", "key": "gsk_good_key_123456"})
    assert r.status_code == 200
    keys = r.json()["keys"]
    assert len(keys) == 1 and keys[0]["masked"] == "gsk_…3456"
    assert "gsk_good_key_123456" not in r.text
    key_id = keys[0]["id"]

    test = client.post(f"/api/keys/{key_id}/test").json()
    assert test["ok"] is True and test["text"].startswith("TR:")
    assert calls[-1][1] == "qwen/qwen3.8-27b"

    bad = client.post("/api/keys", json={"provider": "gemini", "key": "AQ.this_one_is_bad"}).json()
    bad_id = next(k["id"] for k in bad["keys"] if k["provider"] == "gemini")
    result = client.post(f"/api/keys/{bad_id}/test").json()
    assert result["ok"] is False and "401" in result["error"]

    assert (
        client.patch(f"/api/keys/{key_id}", json={"enabled": False}).json()["keys"][0]["enabled"]
        is False
    )
    assert client.delete(f"/api/keys/{key_id}").status_code == 200
    assert client.delete("/api/keys/missing").status_code == 404
    assert client.post("/api/keys/missing/test").status_code == 404
    assert client.post("/api/keys", json={"provider": "x", "key": "abcdefghij"}).status_code == 400


def test_order_and_models(env):
    store, session, client, _ = env
    r = client.put("/api/order", json={"order": ["groq", "gemini", "nvidia", "openrouter"]})
    assert [p["id"] for p in r.json()["providers"]][:2] == ["groq", "gemini"]
    assert client.put("/api/order", json={"order": ["groq"]}).status_code == 400
    r = client.put("/api/models/groq", json={"model": "openai/gpt-oss-120b"})
    groq = next(p for p in r.json()["providers"] if p["id"] == "groq")
    assert groq["model"] == "openai/gpt-oss-120b"
    assert client.put("/api/models/deepl", json={"model": "x"}).status_code == 400


def test_translate_without_translators_is_400(env, monkeypatch, tmp_path):
    store, session, client, _ = env
    monkeypatch.chdir(tmp_path)  # make sure no offline model is found
    monkeypatch.setattr("altyazi.store.app_base_dir", lambda: tmp_path)
    r = client.post("/api/translate", json={"text": "Hello"})
    assert r.status_code == 400
    assert "No translator" in r.json()["detail"]
    assert client.post("/api/translate", json={"text": "  "}).status_code == 400


def test_translate_uses_chain_and_cache(env, monkeypatch):
    store, session, client, _ = env
    monkeypatch.setattr(
        "altyazi.translate.factory.build_chain",
        lambda settings, **kw: TranslatorChain([FakeTranslator("fake")]),
    )
    r = client.post("/api/translate", json={"text": "Hello"}).json()
    assert r == {
        "ok": True,
        "text": "TR: Hello",
        "provider": "fake",
        "cached": False,
        "ms": r["ms"],
    }
    assert client.get("/api/cache").json() == {"entries": 0}
    assert client.delete("/api/cache").json() == {"entries": 0}


def test_devices_probe_snapshot_preview(env):
    store, session, client, _ = env
    assert client.get("/api/devices").json()["cameras"] is None
    assert client.get("/api/devices?scan=true").json()["cameras"] == [0, 2]
    assert (
        client.post("/api/probe", json={"index": 2, "seconds": 99}).json()["verdict"]
        == "probe 2 10.0"
    )
    snap = client.post("/api/snapshot", json={"kind": "camera"}).json()
    assert snap["image"].startswith("data:image/jpeg;base64,")
    assert (snap["width"], snap["height"]) == (1280, 720)
    preview = client.post(
        "/api/overlay/preview", json={"band_opacity": 0.5, "text_color": "#FFFF00"}
    )
    assert preview.status_code == 200 and preview.json()["image"].startswith("data:image/jpeg")
    assert client.post("/api/overlay/preview", json={"text_color": "red"}).status_code == 400


def test_live_session_lifecycle(env):
    store, session, client, _ = env
    assert client.get("/api/session/preview.jpg").status_code == 204
    assert client.post("/api/session/start", json={"kind": "nope"}).status_code == 400
    assert (
        client.post("/api/session/start", json={"kind": "video", "path": "missing.mp4"}).status_code
        == 400
    )
    r = client.post("/api/session/start", json={"kind": "camera", "index": 0})
    assert r.status_code == 200
    assert client.post("/api/session/start", json={"kind": "camera"}).status_code == 409
    deadline = time.time() + 5
    status = {}
    while time.time() < deadline:
        status = client.get("/api/session/status").json()
        if status["current"]:
            break
        time.sleep(0.05)
    assert status["state"] == "running"
    assert status["current"]["turkish"] == "TR: Stay close to me."
    assert status["stats"]["fps_in"] > 0
    assert client.post("/api/probe", json={}).status_code == 409  # card busy
    preview = client.get("/api/session/preview.jpg")
    assert preview.status_code == 200 and preview.headers["content-type"] == "image/jpeg"
    assert (
        client.post("/api/snapshot", json={"kind": "camera"}).json()["width"] == 640
    )  # live frame
    assert client.post("/api/session/overlay").json() == {"overlay_enabled": False}
    history = client.get("/api/history").json()["items"]
    assert history and history[0]["turkish"] == "TR: Stay close to me."
    srt = client.get("/api/history/export?format=srt")
    assert "TR: Stay close to me." in srt.text and "-->" in srt.text
    assert "attachment" in srt.headers["content-disposition"]
    assert client.get("/api/history/export?format=pdf").status_code == 400
    stopped = client.post("/api/session/stop").json()
    assert stopped["state"] == "idle"
    assert client.delete("/api/history").json() == {"items": []}


def test_session_error_is_reported(tmp_path):
    store = AppStore(tmp_path / "settings.json")

    def broken(settings):
        raise RuntimeError("No translator configured. Add API keys")

    session = LiveSession(store.to_settings, processor_factory=broken, window_factory=None)
    session.start({"kind": "demo"})
    session.stop()
    status = session.status()
    assert status["state"] == "error"
    assert status["error"] == "no_translator"


def test_system_info(env):
    store, session, client, _ = env
    info = client.get("/api/system").json()
    assert info["version"]
    assert info["keys"] == 0
    assert info["data_dir"] == str(store.home)


def test_history_export_formats():
    h = History()
    h.add(HistoryEntry(1.0, 0, "Hello.", "Merhaba.", "groq", 100, False))
    h.add(HistoryEntry(3.5, 0, "Run!", "Koş!", "groq", 100, False))
    srt = h.to_srt()
    assert "1\n00:00:01,000 --> 00:00:03,450\nMerhaba.\n" in srt
    assert "2\n00:00:03,500 --> 00:00:09,500\nKoş!\n" in srt
    assert h.to_text() == "Hello.\nMerhaba.\n\nRun!\nKoş!\n"


def test_index_gets_token(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html><head><title>x</title></head></html>", encoding="utf-8")
    (dist / "app.js").write_text("console.log(1)", encoding="utf-8")
    store = AppStore(tmp_path / "settings.json")
    app = create_app(store, LiveSession(store.to_settings), token="abc", static_dir=dist)
    client = TestClient(app)
    html = client.get("/").text
    assert '<meta name="altyazi-token" content="abc">' in html
    assert client.get("/app.js").text == "console.log(1)"


EN_TABLE = (
    '<StringTable><String id="0x1">~z~I killed him.</String>'
    '<String id="0x2">~z~About old Wolf Calloway.</String></StringTable>'
)
TR_TABLE = (
    '<StringTable><String id="0x1">~z~Onu öldürdüm.</String>'
    '<String id="0x2">~z~Yaşlı Kurt Calloway hakkında.</String></StringTable>'
)


def test_pack_import_activate_translate_delete(env, monkeypatch):
    store, session, client, _ = env
    monkeypatch.chdir(store.home)  # no offline model anywhere
    monkeypatch.setattr("altyazi.store.app_base_dir", lambda: store.home)
    assert client.get("/api/packs").json() == {"packs": [], "active": ""}

    r = client.post(
        "/api/packs/import",
        json={"name": "Red Dead Redemption 2", "english": EN_TABLE, "turkish": TR_TABLE},
    ).json()
    assert r["imported"] == {"id": "red-dead-redemption-2", "entries": 2}
    assert r["active"] == "red-dead-redemption-2"
    assert r["packs"][0]["name"] == "Red Dead Redemption 2"
    assert client.get("/api/config").json()["settings"]["active_pack"] == "red-dead-redemption-2"

    hit = client.post("/api/translate", json={"text": "I kiled him."}).json()
    assert hit == {"ok": False, "error": hit["error"]}  # too short for fuzzy, no API keys
    hit = client.post("/api/translate", json={"text": "Abovt old Wolf Calloway."}).json()
    assert hit["ok"] and hit["text"] == "Yaşlı Kurt Calloway hakkında."
    assert hit["provider"] == "paket:Red Dead Redemption 2"

    after = client.delete("/api/packs/red-dead-redemption-2").json()
    assert after == {"packs": [], "active": ""}
    assert client.delete("/api/packs/red-dead-redemption-2").status_code == 404


def test_pack_import_tsv_and_errors(env):
    store, session, client, _ = env
    ok = client.post("/api/packs/import", json={"name": "Test", "tsv": "Get down!\tYere yat!"})
    assert ok.json()["imported"] == {"id": "test", "entries": 1}
    bad = [
        {"name": "x"},
        {"name": "x", "english": EN_TABLE},
        {"name": "x", "english": "<oops", "turkish": TR_TABLE},
        {"name": "!!!", "tsv": "a\tb"},
        {"name": "x", "tsv": "no tab"},
    ]
    for body in bad:
        assert client.post("/api/packs/import", json=body).status_code == 400, body
