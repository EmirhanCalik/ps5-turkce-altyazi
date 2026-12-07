"""Try translators in order, skip ones that are cooling down, cache the result."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from altyazi.translate.base import (
    AuthError,
    NotFound,
    RateLimited,
    TranslationError,
    Translator,
)
from altyazi.translate.cache import TranslationCache

log = logging.getLogger(__name__)

RATE_LIMIT_COOLDOWN_S = 60.0
AUTH_COOLDOWN_S = 3600.0
ERROR_COOLDOWN_S = 10.0


class AllProvidersFailed(TranslationError):
    pass


@dataclass(frozen=True)
class TranslationResult:
    text: str
    provider: str
    cached: bool
    elapsed_s: float


@dataclass
class _Slot:
    translator: Translator
    cooldown_until: float = 0.0
    failures: int = 0


class TranslatorChain:
    def __init__(
        self,
        translators: list[Translator],
        cache: TranslationCache | None = None,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._slots = [_Slot(t) for t in translators]
        self._cache = cache
        self._clock = clock
        self._lock = threading.Lock()

    @property
    def names(self) -> list[str]:
        return [s.translator.name for s in self._slots]

    def available(self) -> list[str]:
        now = self._clock()
        return [s.translator.name for s in self._slots if s.cooldown_until <= now]

    def translate(self, text: str, context: list[str] | None = None) -> TranslationResult:
        start = self._clock()
        if self._cache is not None:
            hit = self._cache.get(text)
            if hit is not None:
                return TranslationResult(hit[0], hit[1], True, self._clock() - start)

        errors: list[str] = []
        for slot in self._slots:
            with self._lock:
                if slot.cooldown_until > self._clock():
                    continue
            name = slot.translator.name
            try:
                result = slot.translator.translate(text, list(context or []))
            except NotFound:
                continue
            except RateLimited as exc:
                self._cool(slot, exc.retry_after or RATE_LIMIT_COOLDOWN_S)
                errors.append(str(exc))
                log.warning("%s rate limited, trying next", name)
                continue
            except AuthError as exc:
                self._cool(slot, AUTH_COOLDOWN_S)
                errors.append(str(exc))
                log.error("%s key rejected, disabled for 1 hour", name)
                continue
            except TranslationError as exc:
                self._cool(slot, ERROR_COOLDOWN_S * min(slot.failures + 1, 6))
                errors.append(str(exc))
                log.warning("%s failed: %s", name, exc)
                continue
            except Exception as exc:  # a buggy backend must not stop the overlay
                self._cool(slot, ERROR_COOLDOWN_S)
                errors.append(f"{name}: {exc!r}")
                log.exception("%s crashed", name)
                continue

            with self._lock:
                slot.failures = 0
            if self._cache is not None:
                self._cache.put(text, result, name)
            return TranslationResult(result, name, False, self._clock() - start)

        detail = "; ".join(errors) if errors else "no translator available"
        raise AllProvidersFailed(detail)

    def _cool(self, slot: _Slot, seconds: float) -> None:
        with self._lock:
            slot.failures += 1
            slot.cooldown_until = self._clock() + seconds
