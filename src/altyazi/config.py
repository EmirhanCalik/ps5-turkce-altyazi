"""Settings: optional `config.toml` plus API keys from `.env` / environment."""

from __future__ import annotations

import json
import os
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path

# Default OpenAI-compatible endpoints. Model names change often, so every one
# can be overridden with <PROVIDER>_MODEL in .env.
# Defaults picked by a latency/quality test on game lines (2026-12-06).
PROVIDER_DEFAULTS: dict[str, tuple[str, str]] = {
    "groq": ("https://api.groq.com/openai/v1", "qwen/qwen3.8-27b"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-3.1-flash-lite"),
    "nvidia": ("https://integrate.api.nvidia.com/v1", "nvidia/nemotron-3.5-bolt-e4b"),
    "openrouter": ("https://openrouter.ai/api/v1", "meta-llama/llama-3.3-70b-instruct:free"),
}
# Groq first: in a live replay of a subtitled clip (2026-12-06) Groq showed the
# Turkish ~0.7 s after the English, Gemini ~2.4 s, and lines often ended before
# Gemini's answer came. Gemini writes better Turkish, so it is the first fallback.
DEFAULT_ORDER = ("groq", "gemini", "nvidia", "openrouter")
# Extra request fields per provider, overridable with <PROVIDER>_EXTRA_JSON.
# Thinking adds seconds of delay: off for Qwen on Groq, lowest level for Gemini 3.
PROVIDER_EXTRAS: dict[str, dict[str, object]] = {
    "groq": {"reasoning_effort": "none"},
    "gemini": {"reasoning_effort": "low"},
}


OCR_MODELS = ("tiny", "small")


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    base_url: str
    model: str
    api_key: str
    extra: tuple[tuple[str, object], ...] = ()

    @property
    def label(self) -> str:
        return f"{self.name}:{self.api_key[-4:]}" if self.api_key else self.name


@dataclass
class Settings:
    # Capture
    camera_index: int = 0
    width: int = 1920
    height: int = 1080
    fps: int = 60
    pixel_format: str = "auto"  # auto | YUY2 | MJPG
    # Subtitle area as fractions of the frame: x0, y0, x1, y1
    region: tuple[float, float, float, float] = (0.08, 0.70, 0.92, 0.97)
    text_threshold: int = 190  # brightness for subtitle pixels (0-255)
    ocr_interval_ms: int = 120
    min_ocr_score: float = 0.6
    ocr_det_size: int = 736  # lower = faster OCR, higher = better for small text
    # RapidOCR model size: "tiny" reads a subtitle in ~90 ms, "small" in ~450 ms
    # (measured on the RDR2 test clip, same accuracy for subtitles).
    ocr_model: str = "tiny"
    # Translation
    cache_path: str = "cache/translations.sqlite"
    offline_model_dir: str = "models/opus-mt-en-tr-ct2"
    request_timeout_s: float = 6.0
    uncensored: bool = True  # translate swearing as swearing
    context_lines: int = 4  # previous subtitles sent along for context
    glossary: dict[str, str] = field(default_factory=dict)  # fixed term translations
    active_pack: str = ""  # id of the game pack to look lines up in first ("" = none)
    pack_path: str = ""  # file of that pack (set by the app store, or in config.toml)
    providers: list[ProviderConfig] = field(default_factory=list)
    # Display
    font_path: str | None = None
    max_font_size: int = 46
    text_color: str = "#FFFFFF"
    band_color: str = "#000000"
    band_opacity: float = 1.0  # 0.3 (see-through) .. 1.0 (solid)
    min_show_ms: int = 1500  # a late translation stays at least this long
    monitor: int = -1  # -1 = last monitor (the TV when the laptop screen is first)
    fullscreen: bool = True


def parse_hex_color(value: str) -> tuple[int, int, int]:
    """'#RRGGBB' -> (r, g, b)."""
    text = value.strip().lstrip("#")
    if len(text) != 6:
        raise ValueError(f"Color must look like #RRGGBB: {value!r}")
    try:
        return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)
    except ValueError as exc:
        raise ValueError(f"Color must look like #RRGGBB: {value!r}") from exc


def parse_env_file(path: Path) -> dict[str, str]:
    """Minimal .env parser: KEY=VALUE lines, # comments, optional quotes."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        values[key] = value
    return values


def _split_keys(value: str) -> list[str]:
    return [k.strip() for k in value.replace(";", ",").split(",") if k.strip()]


def build_providers(env: dict[str, str]) -> list[ProviderConfig]:
    """One ProviderConfig per API key, in PROVIDER_ORDER order.

    Keys come from <NAME>_API_KEYS (comma separated) or <NAME>_API_KEY.
    """
    order_raw = env.get("PROVIDER_ORDER", "")
    order = [p.lower() for p in _split_keys(order_raw)] or list(DEFAULT_ORDER)
    providers: list[ProviderConfig] = []
    for name in order:
        if name not in PROVIDER_DEFAULTS:
            raise ValueError(f"Unknown provider in PROVIDER_ORDER: {name!r}")
        upper = name.upper()
        keys = _split_keys(env.get(f"{upper}_API_KEYS", "")) or _split_keys(
            env.get(f"{upper}_API_KEY", "")
        )
        base_url, model = PROVIDER_DEFAULTS[name]
        base_url = env.get(f"{upper}_BASE_URL", base_url).rstrip("/")
        model = env.get(f"{upper}_MODEL", model)
        extra_raw = env.get(f"{upper}_EXTRA_JSON")
        if extra_raw is not None:
            try:
                extra_dict = json.loads(extra_raw) if extra_raw.strip() else {}
            except json.JSONDecodeError as exc:
                raise ValueError(f"{upper}_EXTRA_JSON is not valid JSON") from exc
            if not isinstance(extra_dict, dict):
                raise ValueError(f"{upper}_EXTRA_JSON must be a JSON object")
        else:
            extra_dict = PROVIDER_EXTRAS.get(name, {})
        extra = tuple(sorted(extra_dict.items()))
        providers.extend(ProviderConfig(name, base_url, model, key, extra) for key in keys)
    return providers


def _coerce(name: str, value: object, current: object) -> object:
    if name == "region":
        if not (isinstance(value, list | tuple) and len(value) == 4):
            raise ValueError("region must be a list of 4 numbers: [x0, y0, x1, y1]")
        x0, y0, x1, y1 = (float(v) for v in value)
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            raise ValueError("region values must satisfy 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1")
        return (x0, y0, x1, y1)
    if name == "glossary":
        if not isinstance(value, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in value.items()
        ):
            raise ValueError("glossary must be a table of text = text")
        return dict(value)
    if name in ("text_color", "band_color"):
        parse_hex_color(str(value))  # raises on bad input
        return str(value)
    if name == "ocr_model":
        if value not in OCR_MODELS:
            raise ValueError(f"ocr_model must be one of {OCR_MODELS}")
        return value
    if name == "band_opacity":
        opacity = float(value)  # type: ignore[arg-type]
        if not 0.3 <= opacity <= 1.0:
            raise ValueError("band_opacity must be between 0.3 and 1.0")
        return opacity
    if isinstance(current, bool):
        if not isinstance(value, bool):
            raise ValueError(f"{name} must be true or false")
        return value
    if isinstance(current, int) and not isinstance(current, bool):
        return int(value)  # type: ignore[arg-type]
    if isinstance(current, float):
        return float(value)  # type: ignore[arg-type]
    return value


def load_settings(
    config_path: Path | None = None,
    env_path: Path | None = None,
    environ: dict[str, str] | None = None,
) -> Settings:
    """Load settings. Real environment variables override the .env file."""
    settings = Settings()
    config_path = config_path or Path("config.toml")
    if config_path.is_file():
        data = tomllib.loads(config_path.read_text(encoding="utf-8"))
        known = {f.name for f in fields(Settings)} - {"providers"}
        for key, value in data.items():
            if key not in known:
                raise ValueError(f"Unknown setting in {config_path}: {key!r}")
            setattr(settings, key, _coerce(key, value, getattr(settings, key)))

    env = parse_env_file(env_path or Path(".env"))
    env.update(os.environ if environ is None else environ)
    settings.providers = build_providers(env)
    return settings
