"""Build the translator chain from settings."""

from __future__ import annotations

import logging
from pathlib import Path

from altyazi.config import Settings
from altyazi.translate.cache import TranslationCache
from altyazi.translate.chain import TranslatorChain
from altyazi.translate.openai_compat import (
    OpenAICompatTranslator,
    build_system_prompt,
    prompt_version,
)

log = logging.getLogger(__name__)

# Loaded packs by (path, modified time): a big pack takes a second to read and
# the app rebuilds the chain after every settings change.
_PACKS: dict[tuple[str, float], object] = {}


def load_pack(path: str):
    from altyazi.packs import SubtitlePack

    p = Path(path)
    key = (str(p.resolve()), p.stat().st_mtime)
    if key not in _PACKS:
        _PACKS.clear()  # keep one pack in memory
        _PACKS[key] = SubtitlePack.load(p)
    return _PACKS[key]


def build_chain(
    settings: Settings,
    use_online: bool = True,
    use_offline: bool = True,
    cache: TranslationCache | None = None,
) -> TranslatorChain:
    translators = []
    system_prompt = build_system_prompt(settings.uncensored, settings.glossary)
    cache_space = system_prompt
    if settings.pack_path:
        try:
            from altyazi.packs import PackTranslator

            pack = load_pack(settings.pack_path)
            translators.append(PackTranslator(pack))
            # Lines cached before the pack was chosen must not hide its translations.
            cache_space += f"|pack:{settings.pack_path}:{Path(settings.pack_path).stat().st_mtime}"
        except (OSError, ValueError, KeyError) as exc:
            log.warning("Game pack disabled: %s", exc)
    if use_online:
        for p in settings.providers:
            translator = OpenAICompatTranslator(
                p.label,
                p.base_url,
                p.api_key,
                p.model,
                timeout=settings.request_timeout_s,
                extra=dict(p.extra),
                system_prompt=system_prompt,
            )
            translators.append(translator)
    if use_offline:
        try:
            from altyazi.translate.offline import OpusMtTranslator

            translators.append(OpusMtTranslator(settings.offline_model_dir))
        except (FileNotFoundError, RuntimeError) as exc:
            log.warning("Offline translation disabled: %s", exc)
    if not translators:
        raise RuntimeError(
            "No translator configured. Add API keys to .env or create the offline model "
            "(scripts/convert_opus_mt.py)."
        )
    if cache is None:
        cache = TranslationCache(settings.cache_path, version=prompt_version(cache_space))
    return TranslatorChain(translators, cache)
