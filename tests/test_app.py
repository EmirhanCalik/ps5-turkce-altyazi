from pathlib import Path

import pytest

from altyazi import app
from altyazi.store import AppStore


def test_parse_args_defaults():
    args = app.parse_args([])
    assert not args.dev
    assert not args.browser
    assert args.port is None
    assert not args.no_import


def test_parse_args_dev_flags():
    args = app.parse_args(["--dev", "--no-import", "--port", "9000"])
    assert args.dev and args.no_import
    assert args.port == 9000


def test_free_port_is_bindable():
    port = app.free_port()
    assert 1024 < port < 65536


def test_first_run_import_reads_env_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("GROQ_API_KEY=gsk_first_run_key_1\n", encoding="utf-8")
    store = AppStore(tmp_path / "home" / "settings.json")

    app.first_run_import(store)
    assert [k.provider for k in store.keys] == ["groq"]

    # A second launch must not re-import (even after the user deleted the key).
    store.remove_key(store.keys[0].id)
    app.first_run_import(AppStore(store.path))
    assert AppStore(store.path).keys == []


def test_first_run_import_without_env_creates_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(app, "app_base_dir", lambda: tmp_path)
    store = AppStore(tmp_path / "home" / "settings.json")
    app.first_run_import(store)
    assert store.keys == []
    assert store.path.is_file()


def test_web_dist_dir_finds_built_frontend(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(app, "__file__", str(tmp_path / "pkg" / "app.py"))
    monkeypatch.setattr(app, "app_base_dir", lambda: tmp_path)
    assert app.web_dist_dir() is None
    dist = tmp_path / "pkg" / "web_dist"
    dist.mkdir(parents=True)
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    assert app.web_dist_dir() == dist
