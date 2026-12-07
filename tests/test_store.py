import json
import sys
from pathlib import Path

import pytest

from altyazi import keystore
from altyazi.config import DEFAULT_ORDER, Settings
from altyazi.store import AppStore, data_dir


@pytest.fixture
def store(tmp_path: Path) -> AppStore:
    return AppStore(tmp_path / "settings.json")


# --- keystore -------------------------------------------------------------------


def test_protect_roundtrip_and_never_plain_on_windows():
    secret = "gsk_TEST1234567890abcdef"
    stored = keystore.protect(secret)
    assert keystore.unprotect(stored) == secret
    if sys.platform == "win32":
        assert stored.startswith("dpapi:")
        assert secret not in stored
        assert "TEST1234" not in stored


def test_unprotect_rejects_unknown_format():
    with pytest.raises(ValueError):
        keystore.unprotect("nope")


def test_mask():
    assert keystore.mask("gsk_abcdefghijklmnopMf0K") == "gsk_…Mf0K"
    assert keystore.mask("short") == "…rt"


# --- store ----------------------------------------------------------------------


def test_data_dir_override(monkeypatch, tmp_path):
    monkeypatch.setenv("ALTYAZI_HOME", str(tmp_path / "home"))
    assert data_dir() == tmp_path / "home"


def test_new_store_has_defaults(store: AppStore):
    settings = store.to_settings()
    defaults = Settings()
    assert settings.region == defaults.region
    assert settings.providers == []
    assert settings.cache_path.endswith("translations.sqlite")
    assert Path(settings.cache_path).parent.parent == store.home
    assert store.order == list(DEFAULT_ORDER)


def test_keys_are_saved_encrypted_and_reloaded(store: AppStore, tmp_path: Path):
    a = store.add_key("groq", "gsk_firstKEY_1234567890")
    store.add_key("gemini", "AQ.secondKEY_1234567890")
    raw = (tmp_path / "settings.json").read_text(encoding="utf-8")
    assert "firstKEY" not in raw and "secondKEY" not in raw
    reloaded = AppStore(tmp_path / "settings.json")
    assert reloaded.secret(a.id) == "gsk_firstKEY_1234567890"
    providers = reloaded.to_settings().providers
    assert [p.name for p in providers] == ["groq", "gemini"]  # default order
    assert providers[0].api_key == "gsk_firstKEY_1234567890"
    assert providers[0].model == "qwen/qwen3.8-27b"
    assert dict(providers[0].extra) == {"reasoning_effort": "none"}


@pytest.mark.parametrize(
    ("provider", "key", "message"),
    [
        ("deepl", "abcdefghijk", "Unknown provider"),
        ("groq", "short", "does not look like"),
        ("groq", "has space inside", "does not look like"),
    ],
)
def test_add_key_validation(store, provider, key, message):
    with pytest.raises(ValueError, match=message):
        store.add_key(provider, key)


def test_duplicate_key_rejected(store):
    store.add_key("groq", "gsk_same_key_123456")
    with pytest.raises(ValueError, match="already added"):
        store.add_key("groq", "  gsk_same_key_123456 ")


def test_disable_remove_order_and_model(store):
    g = store.add_key("groq", "gsk_key_one_123456")
    n = store.add_key("nvidia", "nvapi-key_two_123456")
    store.set_key_enabled(g.id, False)
    assert [p.name for p in store.to_settings().providers] == ["nvidia"]
    store.set_key_enabled(g.id, True)
    store.set_order(["nvidia", "groq", "gemini", "openrouter"])
    assert [p.name for p in store.to_settings().providers] == ["nvidia", "groq"]
    store.set_model("groq", "openai/gpt-oss-120b")
    assert store.to_settings().providers[1].model == "openai/gpt-oss-120b"
    store.set_model("groq", "")
    assert store.to_settings().providers[1].model == "qwen/qwen3.8-27b"
    store.remove_key(n.id)
    assert [p.name for p in store.to_settings().providers] == ["groq"]
    with pytest.raises(KeyError):
        store.remove_key("missing")
    with pytest.raises(ValueError):
        store.set_order(["groq"])
    with pytest.raises(ValueError):
        store.set_model("deepl", "x")


def test_update_settings_validates_and_persists(store, tmp_path):
    store.update_settings(
        {"band_opacity": 0.7, "region": [0.1, 0.6, 0.9, 0.95], "uncensored": False}
    )
    reloaded = AppStore(tmp_path / "settings.json")
    s = reloaded.to_settings()
    assert s.band_opacity == 0.7
    assert s.region == (0.1, 0.6, 0.9, 0.95)
    assert s.uncensored is False
    with pytest.raises(ValueError, match="Unknown setting"):
        store.update_settings({"cache_path": "x"})
    with pytest.raises(ValueError):
        store.update_settings({"band_opacity": 5})
    store.reset_settings()
    assert store.to_settings().band_opacity == 1.0


def test_ui_settings(store):
    store.set_ui(theme="dark", language="en")
    assert store.ui == {"theme": "dark", "language": "en"}
    with pytest.raises(ValueError):
        store.set_ui(theme="pink")
    with pytest.raises(ValueError):
        store.set_ui(language="de")


def test_broken_values_in_file_are_ignored(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps(
            {
                "settings": {"band_opacity": 9, "fps": 30, "nonsense": 1},
                "keys": [{"id": "x", "provider": "deepl", "secret": "plain:eA=="}],
                "order": ["groq", "bogus"],
                "ui": {"theme": "pink"},
            }
        ),
        encoding="utf-8",
    )
    s = AppStore(path)
    assert s.to_settings().fps == 30
    assert s.to_settings().band_opacity == 1.0
    assert s.keys == []
    assert s.order[0] == "groq" and sorted(s.order) == sorted(DEFAULT_ORDER)
    assert s.ui["theme"] == "system"


def test_import_env(store):
    added = store.import_env(
        {
            "GROQ_API_KEYS": "gsk_aaaaaaaaaa1,gsk_bbbbbbbbbb2",
            "GEMINI_API_KEY": "AQ.cccccccccc3",
            "X": "y",
        }
    )
    assert added == 3
    assert store.import_env({"GROQ_API_KEYS": "gsk_aaaaaaaaaa1"}) == 0  # duplicates skipped


def test_public_view_masks_keys(store):
    store.add_key("groq", "gsk_verysecretvalue_Mf0K")
    view = store.public()
    text = json.dumps(view)
    assert "verysecretvalue" not in text
    assert view["keys"][0]["masked"] == "gsk_…Mf0K"
    assert {p["id"] for p in view["providers"]} == set(DEFAULT_ORDER)
    assert view["settings"]["region"] == [0.08, 0.70, 0.92, 0.97]
    assert "providers" not in view["settings"]


def test_revision_changes_on_save(store):
    before = store.revision
    store.set_ui(theme="light")
    assert store.revision == before + 1


def test_find_offline_model_next_to_installed_exe(tmp_path, monkeypatch):
    from altyazi import store as store_module

    exe_dir = tmp_path / "Program Files" / "PS5Altyazi"
    model = exe_dir / "models" / store_module.OFFLINE_MODEL_NAME
    model.mkdir(parents=True)
    (model / "model.bin").write_bytes(b"x")
    monkeypatch.setattr(sys, "executable", str(exe_dir / "PS5Altyazi.exe"))
    monkeypatch.chdir(tmp_path)
    assert store_module.find_offline_model(tmp_path / "home") == model


def test_find_offline_model_defaults_to_home(tmp_path, monkeypatch):
    from altyazi import store as store_module

    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    monkeypatch.setattr(store_module, "app_base_dir", lambda: tmp_path / "base")
    monkeypatch.chdir(tmp_path)
    expected = tmp_path / "home" / "models" / store_module.OFFLINE_MODEL_NAME
    assert store_module.find_offline_model(tmp_path / "home") == expected
