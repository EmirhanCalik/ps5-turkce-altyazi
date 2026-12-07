"""Settings of the desktop app, saved as JSON in the user's app-data folder.

The CLI keeps using config.toml + .env; the app uses this store. Both end up
as the same `Settings` object, so the pipeline does not care which one ran.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
import uuid
from dataclasses import dataclass, fields
from pathlib import Path

from altyazi import keystore
from altyazi.config import (
    DEFAULT_ORDER,
    PROVIDER_DEFAULTS,
    PROVIDER_EXTRAS,
    ProviderConfig,
    Settings,
    _coerce,
)
from altyazi.packs import pack_file

APP_DIR_NAME = "PS5Altyazi"
THEMES = ("system", "light", "dark")
LANGUAGES = ("tr", "en")
OFFLINE_MODEL_NAME = "opus-mt-en-tr-ct2"

# Settings the user may edit from the app (paths and keys are managed here).
EDITABLE = [
    f.name
    for f in fields(Settings)
    if f.name not in ("providers", "cache_path", "offline_model_dir", "font_path", "pack_path")
]

PROVIDER_INFO = {
    "gemini": {"title": "Google Gemini", "url": "https://aistudio.google.com/apikey"},
    "groq": {"title": "Groq", "url": "https://console.groq.com/keys"},
    "nvidia": {"title": "NVIDIA NIM", "url": "https://build.nvidia.com/"},
    "openrouter": {"title": "OpenRouter", "url": "https://openrouter.ai/keys"},
}


def data_dir() -> Path:
    """Where settings, cache and logs live. ALTYAZI_HOME overrides (tests, portable)."""
    override = os.environ.get("ALTYAZI_HOME")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / APP_DIR_NAME
    return Path.home() / ".config" / APP_DIR_NAME.lower()


def app_base_dir() -> Path:
    """Folder of the installed app (PyInstaller) or the project root."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent.parent


def find_offline_model(home: Path) -> Path:
    """First folder that has a converted model, else where it should go."""
    candidates = [
        home / "models" / OFFLINE_MODEL_NAME,
        # Installer puts the optional model next to the exe ({app}\models).
        Path(sys.executable).parent / "models" / OFFLINE_MODEL_NAME,
        app_base_dir() / "models" / OFFLINE_MODEL_NAME,
        Path.cwd() / "models" / OFFLINE_MODEL_NAME,
    ]
    for path in candidates:
        if (path / "model.bin").is_file():
            return path
    return candidates[0]


@dataclass
class KeyEntry:
    id: str
    provider: str
    secret: str  # encrypted, see keystore
    enabled: bool = True
    added: float = 0.0


class AppStore:
    def __init__(self, path: Path | None = None):
        self.home = path.parent if path else data_dir()
        self.path = path or self.home / "settings.json"
        self._lock = threading.RLock()
        self.revision = 0  # bumped on every change; lets callers rebuild lazily
        self.settings: dict[str, object] = {}
        self.keys: list[KeyEntry] = []
        self.order: list[str] = list(DEFAULT_ORDER)
        self.models: dict[str, str] = {}
        self.ui: dict[str, str] = {"theme": "system", "language": "tr"}
        self.load()

    # --- persistence ---------------------------------------------------------

    def load(self) -> None:
        with self._lock:
            if not self.path.is_file():
                return
            data = json.loads(self.path.read_text(encoding="utf-8"))
            defaults = Settings()
            self.settings = {}
            for name, value in data.get("settings", {}).items():
                if name in EDITABLE:
                    try:
                        self.settings[name] = _coerce(name, value, getattr(defaults, name))
                    except (TypeError, ValueError):
                        continue  # ignore a broken value instead of refusing to start
            self.keys = [
                KeyEntry(**k)
                for k in data.get("keys", [])
                if k.get("provider") in PROVIDER_DEFAULTS
            ]
            order = [p for p in data.get("order", []) if p in PROVIDER_DEFAULTS]
            self.order = order + [p for p in DEFAULT_ORDER if p not in order]
            self.models = {
                k: v for k, v in data.get("models", {}).items() if k in PROVIDER_DEFAULTS and v
            }
            ui = data.get("ui", {})
            if ui.get("theme") in THEMES:
                self.ui["theme"] = ui["theme"]
            if ui.get("language") in LANGUAGES:
                self.ui["language"] = ui["language"]

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "version": 1,
                "settings": {
                    k: list(v) if isinstance(v, tuple) else v for k, v in self.settings.items()
                },
                "keys": [vars(k) for k in self.keys],
                "order": self.order,
                "models": self.models,
                "ui": self.ui,
            }
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.path)  # atomic: a crash never leaves half a file
            self.revision += 1

    # --- settings ------------------------------------------------------------

    def update_settings(self, patch: dict[str, object]) -> None:
        defaults = Settings()
        with self._lock:
            coerced = {}
            for name, value in patch.items():
                if name not in EDITABLE:
                    raise ValueError(f"Unknown setting: {name}")
                coerced[name] = _coerce(name, value, getattr(defaults, name))
            self.settings.update(coerced)
            self.save()

    def reset_settings(self) -> None:
        with self._lock:
            self.settings = {}
            self.save()

    def set_ui(self, theme: str | None = None, language: str | None = None) -> None:
        with self._lock:
            if theme is not None:
                if theme not in THEMES:
                    raise ValueError(f"theme must be one of {THEMES}")
                self.ui["theme"] = theme
            if language is not None:
                if language not in LANGUAGES:
                    raise ValueError(f"language must be one of {LANGUAGES}")
                self.ui["language"] = language
            self.save()

    # --- keys ----------------------------------------------------------------

    def add_key(self, provider: str, secret: str) -> KeyEntry:
        provider = provider.lower().strip()
        secret = secret.strip()
        if provider not in PROVIDER_DEFAULTS:
            raise ValueError(f"Unknown provider: {provider}")
        if len(secret) < 8 or any(ch.isspace() for ch in secret):
            raise ValueError("This does not look like an API key")
        with self._lock:
            if any(k.provider == provider and self.secret(k.id) == secret for k in self.keys):
                raise ValueError("This key is already added")
            entry = KeyEntry(
                uuid.uuid4().hex[:12], provider, keystore.protect(secret), True, time.time()
            )
            self.keys.append(entry)
            self.save()
            return entry

    def _entry(self, key_id: str) -> KeyEntry:
        for entry in self.keys:
            if entry.id == key_id:
                return entry
        raise KeyError(key_id)

    def secret(self, key_id: str) -> str:
        return keystore.unprotect(self._entry(key_id).secret)

    def remove_key(self, key_id: str) -> None:
        with self._lock:
            entry = self._entry(key_id)
            self.keys.remove(entry)
            self.save()

    def set_key_enabled(self, key_id: str, enabled: bool) -> None:
        with self._lock:
            self._entry(key_id).enabled = bool(enabled)
            self.save()

    def set_order(self, order: list[str]) -> None:
        if sorted(order) != sorted(DEFAULT_ORDER):
            raise ValueError(f"order must contain exactly: {', '.join(DEFAULT_ORDER)}")
        with self._lock:
            self.order = list(order)
            self.save()

    def set_model(self, provider: str, model: str | None) -> None:
        if provider not in PROVIDER_DEFAULTS:
            raise ValueError(f"Unknown provider: {provider}")
        with self._lock:
            if model and model.strip():
                self.models[provider] = model.strip()
            else:
                self.models.pop(provider, None)
            self.save()

    def import_env(self, env: dict[str, str]) -> int:
        """Add keys from a .env mapping (first start). Returns how many were added."""
        added = 0
        for provider in PROVIDER_DEFAULTS:
            upper = provider.upper()
            raw = env.get(f"{upper}_API_KEYS") or env.get(f"{upper}_API_KEY") or ""
            for secret in [k.strip() for k in raw.replace(";", ",").split(",") if k.strip()]:
                try:
                    self.add_key(provider, secret)
                    added += 1
                except ValueError:
                    continue
        return added

    # --- views ---------------------------------------------------------------

    def provider_config(self, entry: KeyEntry) -> ProviderConfig:
        base_url, default_model = PROVIDER_DEFAULTS[entry.provider]
        extra = tuple(sorted(PROVIDER_EXTRAS.get(entry.provider, {}).items()))
        model = self.models.get(entry.provider, default_model)
        return ProviderConfig(entry.provider, base_url, model, self.secret(entry.id), extra)

    @property
    def packs_dir(self) -> Path:
        return self.home / "packs"

    def to_settings(self) -> Settings:
        with self._lock:
            settings = Settings(**self.settings)  # type: ignore[arg-type]
            settings.cache_path = str(self.home / "cache" / "translations.sqlite")
            settings.offline_model_dir = str(find_offline_model(self.home))
            settings.pack_path = ""
            if settings.active_pack:
                try:
                    path = pack_file(self.packs_dir, settings.active_pack)
                except ValueError:
                    path = None
                settings.pack_path = str(path) if path and path.is_file() else ""
            providers = []
            for name in self.order:
                for entry in self.keys:
                    if entry.provider == name and entry.enabled:
                        providers.append(self.provider_config(entry))
            settings.providers = providers
            return settings

    def public(self) -> dict[str, object]:
        """Everything the UI needs. Keys are masked, never sent in full."""
        with self._lock:
            effective = self.to_settings()
            values = {name: getattr(effective, name) for name in EDITABLE}
            values["region"] = list(effective.region)
            keys = []
            for entry in self.keys:
                try:
                    masked = keystore.mask(self.secret(entry.id))
                    readable = True
                except ValueError:
                    masked, readable = "????", False
                keys.append(
                    {
                        "id": entry.id,
                        "provider": entry.provider,
                        "masked": masked,
                        "enabled": entry.enabled,
                        "readable": readable,
                    }
                )
            providers = [
                {
                    "id": name,
                    **PROVIDER_INFO[name],
                    "default_model": PROVIDER_DEFAULTS[name][1],
                    "model": self.models.get(name, PROVIDER_DEFAULTS[name][1]),
                }
                for name in self.order
            ]
            return {
                "settings": values,
                "defaults": {name: _jsonable(getattr(Settings(), name)) for name in EDITABLE},
                "keys": keys,
                "providers": providers,
                "ui": dict(self.ui),
            }


def _jsonable(value: object) -> object:
    return list(value) if isinstance(value, tuple) else value
