"""Local HTTP API behind the desktop UI (127.0.0.1 only).

Every /api request must carry the per-launch token in the X-Altyazi-Token
header. The token is injected into index.html, so the app's own page has it,
but other web pages open in the user's browser cannot call the API (a custom
header forces a CORS preflight, which this server never allows).
"""

from __future__ import annotations

import base64
import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from altyazi import __version__
from altyazi.session import LiveSession, encode_jpeg
from altyazi.store import AppStore

log = logging.getLogger(__name__)

SAMPLE_LINE = "Stay close to me. Something's not right here."
TOKEN_HEADER = "x-altyazi-token"


class KeyIn(BaseModel):
    provider: str
    key: str


class KeyPatch(BaseModel):
    enabled: bool


class OrderIn(BaseModel):
    order: list[str]


class ModelIn(BaseModel):
    model: str | None = None


class UiIn(BaseModel):
    theme: str | None = None
    language: str | None = None


class TextIn(BaseModel):
    text: str


class SourceIn(BaseModel):
    kind: str = "camera"  # camera | video | demo
    index: int | None = None
    path: str | None = None
    loop: bool = True


class PackImportIn(BaseModel):
    name: str
    english: str | None = None  # string table XML with the game's English lines
    turkish: str | None = None  # string table XML with the same ids, in Turkish
    tsv: str | None = None  # or: "English<TAB>Turkish" lines
    source: str = ""


class ProbeIn(BaseModel):
    index: int | None = None
    seconds: float = 3.0


class Devices:
    """Hardware access, replaceable in tests."""

    def cameras(self) -> list[int]:
        from altyazi.probe import list_cameras

        return list_cameras()

    def monitors(self) -> list[dict[str, int]]:
        from altyazi.display import list_monitors

        return [vars(m) | {"index": i} for i, m in enumerate(list_monitors())]

    def probe(self, index: int, seconds: float, settings) -> dict[str, Any]:
        from altyazi.probe import measure, verdict

        results = [
            measure(index, fmt, seconds, settings.width, settings.height, settings.fps)
            for fmt in ("YUY2", "MJPG")
        ]
        return {
            "results": [vars(r) | {"full_hd": r.full_hd} for r in results],
            "verdict": verdict(results),
        }

    def grab(self, settings, source: SourceIn):
        """One frame from a camera or video file (not used while a session runs)."""
        from altyazi.session import default_source

        src = default_source(settings, source.model_dump())
        try:
            frame = None
            for _ in range(8 if source.kind == "camera" else 1):
                frame = src.read()
            return frame
        finally:
            src.close()


def create_app(
    store: AppStore,
    session: LiveSession,
    token: str | None = None,
    static_dir: Path | None = None,
    devices: Devices | None = None,
    translator_factory: Callable | None = None,
) -> FastAPI:
    app = FastAPI(title="PS5 Altyazı", version=__version__, docs_url=None, redoc_url=None)
    devices = devices or Devices()
    chain_cache: dict[str, Any] = {"revision": None, "chain": None}

    @app.middleware("http")
    async def require_token(request: Request, call_next):
        path = request.url.path
        if token and path.startswith("/api/") and request.headers.get(TOKEN_HEADER) != token:
            return JSONResponse({"detail": "forbidden"}, status_code=403)
        return await call_next(request)

    def chain():
        from altyazi.translate.factory import build_chain

        if chain_cache["revision"] != store.revision or chain_cache["chain"] is None:
            chain_cache["chain"] = build_chain(store.to_settings())
            chain_cache["revision"] = store.revision
        return chain_cache["chain"]

    def bad_request(exc: Exception) -> HTTPException:
        return HTTPException(status_code=400, detail=str(exc))

    # --- config --------------------------------------------------------------

    @app.get("/api/config")
    def get_config():
        return store.public()

    @app.put("/api/settings")
    def put_settings(patch: dict[str, Any]):
        try:
            store.update_settings(patch)
        except ValueError as exc:
            raise bad_request(exc) from exc
        return store.public()

    @app.post("/api/settings/reset")
    def reset_settings():
        store.reset_settings()
        return store.public()

    @app.put("/api/ui")
    def put_ui(body: UiIn):
        try:
            store.set_ui(body.theme, body.language)
        except ValueError as exc:
            raise bad_request(exc) from exc
        return store.public()

    # --- keys ----------------------------------------------------------------

    @app.post("/api/keys")
    def add_key(body: KeyIn):
        try:
            store.add_key(body.provider, body.key)
        except ValueError as exc:
            raise bad_request(exc) from exc
        return store.public()

    @app.delete("/api/keys/{key_id}")
    def delete_key(key_id: str):
        try:
            store.remove_key(key_id)
        except KeyError as exc:
            raise HTTPException(404, "key not found") from exc
        return store.public()

    @app.patch("/api/keys/{key_id}")
    def patch_key(key_id: str, body: KeyPatch):
        try:
            store.set_key_enabled(key_id, body.enabled)
        except KeyError as exc:
            raise HTTPException(404, "key not found") from exc
        return store.public()

    @app.post("/api/keys/{key_id}/test")
    def test_key(key_id: str):
        from altyazi.translate.openai_compat import OpenAICompatTranslator, build_system_prompt

        entry = next((k for k in store.keys if k.id == key_id), None)
        if entry is None:
            raise HTTPException(404, "key not found")
        settings = store.to_settings()
        p = store.provider_config(entry)
        make = translator_factory or OpenAICompatTranslator
        translator = make(
            p.name,
            p.base_url,
            p.api_key,
            p.model,
            timeout=15,
            extra=dict(p.extra),
            system_prompt=build_system_prompt(settings.uncensored, settings.glossary),
        )
        start = time.perf_counter()
        try:
            text = translator.translate(SAMPLE_LINE, [])
            return {
                "ok": True,
                "ms": round((time.perf_counter() - start) * 1000),
                "text": text,
                "model": p.model,
            }
        except Exception as exc:  # report, do not fail the request
            return {
                "ok": False,
                "ms": round((time.perf_counter() - start) * 1000),
                "error": str(exc),
                "model": p.model,
            }

    @app.put("/api/order")
    def put_order(body: OrderIn):
        try:
            store.set_order(body.order)
        except ValueError as exc:
            raise bad_request(exc) from exc
        return store.public()

    @app.put("/api/models/{provider}")
    def put_model(provider: str, body: ModelIn):
        try:
            store.set_model(provider, body.model)
        except ValueError as exc:
            raise bad_request(exc) from exc
        return store.public()

    # --- translation ---------------------------------------------------------

    @app.post("/api/translate")
    def translate(body: TextIn):
        from altyazi.translate.chain import AllProvidersFailed

        text = body.text.strip()
        if not text:
            raise HTTPException(400, "empty text")
        try:
            result = chain().translate(text, [])
        except RuntimeError as exc:
            raise bad_request(exc) from exc
        except AllProvidersFailed as exc:
            return {"ok": False, "error": str(exc)}
        return {
            "ok": True,
            "text": result.text,
            "provider": result.provider,
            "cached": result.cached,
            "ms": round(result.elapsed_s * 1000),
        }

    @app.get("/api/cache")
    def cache_info():
        from altyazi.translate.cache import TranslationCache

        path = Path(store.to_settings().cache_path)
        if not path.is_file():
            return {"entries": 0}
        cache = TranslationCache(path)
        try:
            return {"entries": len(cache)}
        finally:
            cache.close()

    @app.delete("/api/cache")
    def cache_clear():
        from altyazi.translate.cache import TranslationCache

        path = Path(store.to_settings().cache_path)
        if path.is_file():
            cache = TranslationCache(path)
            try:
                cache.clear()
            finally:
                cache.close()
        chain_cache["chain"] = None
        return {"entries": 0}

    # --- game packs ----------------------------------------------------------

    def packs_payload():
        from altyazi.packs import list_packs

        return {"packs": list_packs(store.packs_dir), "active": store.to_settings().active_pack}

    @app.get("/api/packs")
    def packs():
        return packs_payload()

    @app.post("/api/packs/import")
    def pack_import(body: PackImportIn):
        from altyazi.packs import (
            SubtitlePack,
            pack_file,
            pair_tables,
            parse_string_table,
            parse_tsv,
            slugify,
        )

        try:
            name = body.name.strip()
            pack_id = slugify(name)
            if body.tsv:
                pairs = parse_tsv(body.tsv)
            elif body.english and body.turkish:
                pairs = pair_tables(
                    parse_string_table(body.english), parse_string_table(body.turkish)
                )
            else:
                raise ValueError("Give both string tables (English and Turkish) or a TSV file")
            pack = SubtitlePack.from_pairs(name, pairs, body.source.strip())
        except ValueError as exc:
            raise bad_request(exc) from exc
        pack.save(pack_file(store.packs_dir, pack_id))
        store.update_settings({"active_pack": pack_id})  # use it right away
        return packs_payload() | {"imported": {"id": pack_id, "entries": len(pack)}}

    @app.delete("/api/packs/{pack_id}")
    def pack_delete(pack_id: str):
        from altyazi.packs import remove_pack

        try:
            remove_pack(store.packs_dir, pack_id)
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from exc
        if store.to_settings().active_pack == pack_id:
            store.update_settings({"active_pack": ""})
        return packs_payload()

    # --- devices -------------------------------------------------------------

    @app.get("/api/devices")
    def get_devices(scan: bool = False):
        cameras = devices.cameras() if scan and not session.running else None
        return {"cameras": cameras, "monitors": devices.monitors()}

    @app.post("/api/probe")
    def probe(body: ProbeIn):
        if session.running:
            raise HTTPException(409, "stop the live session first")
        settings = store.to_settings()
        index = settings.camera_index if body.index is None else body.index
        return devices.probe(index, max(1.0, min(body.seconds, 10.0)), settings)

    @app.post("/api/snapshot")
    def snapshot(body: SourceIn):
        """A frame for the region editor: live frame if a session runs, else one grab."""
        frame = session.latest_frame()
        if frame is None:
            try:
                frame = devices.grab(store.to_settings(), body)
            except (RuntimeError, FileNotFoundError) as exc:
                raise bad_request(exc) from exc
        if frame is None:
            raise HTTPException(400, "no frame")
        h, w = frame.shape[:2]
        return {"image": _data_url(encode_jpeg(frame, 1280)), "width": w, "height": h}

    @app.post("/api/overlay/preview")
    def overlay_preview(patch: dict[str, Any] | None = None):
        """Sample frame with the band drawn using the current (or given) style."""
        from dataclasses import replace

        from altyazi.config import _coerce
        from altyazi.overlay import OverlayRenderer
        from altyazi.synth import subtitle_frame

        settings = store.to_settings()
        changes = {}
        for name, value in (patch or {}).items():
            if name in ("text_color", "band_color", "band_opacity", "max_font_size"):
                try:
                    changes[name] = _coerce(name, value, getattr(settings, name))
                except ValueError as exc:
                    raise bad_request(exc) from exc
        settings = replace(settings, **changes)
        # Drawn at TV resolution so font size and band look as they will on screen.
        frame, box = subtitle_frame("Stay close to me. Something's not right here.", 1920, 1080, 3)
        renderer = OverlayRenderer.from_settings(settings)
        band = renderer.prepare("Yakınımdan ayrılma. Burada bir terslik var.", (1920, 1080), box)
        OverlayRenderer.apply(frame, band)
        return {"image": _data_url(encode_jpeg(frame, 1280, 85))}

    # --- session -------------------------------------------------------------

    @app.post("/api/session/start")
    def session_start(body: SourceIn):
        if body.kind not in ("camera", "video", "demo"):
            raise HTTPException(400, "unknown source")
        if body.kind == "video" and not (body.path and Path(body.path).is_file()):
            raise HTTPException(400, "video file not found")
        try:
            session.start(body.model_dump())
        except RuntimeError as exc:
            raise HTTPException(409, str(exc)) from exc
        return session.status()

    @app.post("/api/session/stop")
    def session_stop():
        session.stop()
        return session.status()

    @app.post("/api/session/overlay")
    def session_overlay():
        return {"overlay_enabled": session.toggle_overlay()}

    @app.get("/api/session/status")
    def session_status():
        return session.status()

    @app.get("/api/session/preview.jpg")
    def session_preview():
        data = session.preview_jpeg()
        if data is None:
            return Response(status_code=204)
        return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    # --- history -------------------------------------------------------------

    @app.get("/api/history")
    def history():
        return {"items": session.history_dicts()}

    @app.delete("/api/history")
    def history_clear():
        session.history.clear()
        return {"items": []}

    @app.get("/api/history/export")
    def history_export(format: str = "srt"):
        if format == "srt":
            body, name = session.history.to_srt(), "altyazi.srt"
        elif format == "txt":
            body, name = session.history.to_text(), "altyazi.txt"
        else:
            raise HTTPException(400, "format must be srt or txt")
        return PlainTextResponse(
            body, headers={"Content-Disposition": f'attachment; filename="{name}"'}
        )

    # --- system --------------------------------------------------------------

    @app.get("/api/system")
    def system():
        import importlib.util

        settings = store.to_settings()
        model_dir = Path(settings.offline_model_dir)
        return {
            "version": __version__,
            "data_dir": str(store.home),
            "offline_model": (model_dir / "model.bin").is_file(),
            "offline_model_dir": str(model_dir),
            "ocr_installed": importlib.util.find_spec("rapidocr") is not None,
            "keys": len([k for k in store.keys if k.enabled]),
        }

    # --- frontend ------------------------------------------------------------

    if static_dir is not None and (static_dir / "index.html").is_file():
        index_html = (static_dir / "index.html").read_text(encoding="utf-8")
        if token:
            index_html = index_html.replace(
                "<head>", f'<head><meta name="altyazi-token" content="{token}">', 1
            )

        @app.get("/", response_class=HTMLResponse)
        def index():
            return HTMLResponse(index_html, headers={"Cache-Control": "no-store"})

        app.mount("/", StaticFiles(directory=static_dir), name="static")

    return app


def _data_url(jpeg: bytes) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")
