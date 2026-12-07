"""Subtitle processing: region -> change check -> OCR -> clean -> translate -> render.

SubtitleProcessor is synchronous and has no threads, so it is easy to test.
LiveRunner (runner.py) calls it from a worker thread.
"""

from __future__ import annotations

import logging
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from altyazi.ocr import OcrEngine
from altyazi.overlay import OverlayRenderer, RenderedBand
from altyazi.region import ChangeDetector, Rect, Region, looks_like_text, offset_box, text_mask
from altyazi.region import union_box as _union
from altyazi.textclean import clean_lines, is_meaningful, same_subtitle
from altyazi.translate.chain import AllProvidersFailed, TranslationResult, TranslatorChain

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class SubtitleState:
    english: str
    turkish: str
    provider: str
    cover: Rect  # English text box in frame coordinates
    band: RenderedBand


@dataclass
class StageTimes:
    """Milliseconds spent in each stage for the last processed frame."""

    mask_ms: float = 0.0
    ocr_ms: float = 0.0
    translate_ms: float = 0.0
    render_ms: float = 0.0
    ocr_runs: int = 0
    translations: int = 0
    history: dict[str, deque] = field(default_factory=dict)

    def record(self, name: str, ms: float) -> None:
        setattr(self, f"{name}_ms", ms)
        self.history.setdefault(name, deque(maxlen=100)).append(ms)

    def average(self, name: str) -> float:
        values = self.history.get(name)
        return sum(values) / len(values) if values else 0.0


class SubtitleProcessor:
    def __init__(
        self,
        region: Region,
        ocr: OcrEngine,
        chain: TranslatorChain,
        renderer: OverlayRenderer,
        min_score: float = 0.6,
        text_threshold: int = 190,
        context_size: int = 4,
        min_show_s: float = 0.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.region = region
        self.ocr = ocr
        self.chain = chain
        self.renderer = renderer
        self.min_score = min_score
        self.text_threshold = text_threshold
        self.detector = ChangeDetector()
        self.context: deque[str] = deque(maxlen=context_size)
        # A translation that arrives late stays at least this long, even after
        # the English line is gone, so it can be read.
        self.min_show_s = min_show_s
        self.clock = clock
        self.state: SubtitleState | None = None
        self._shown_at = 0.0
        self.times = StageTimes()
        self.last_error: str | None = None
        # Called after every new translation (history, UI). Must be fast.
        self.on_translation: Callable[[SubtitleState, TranslationResult], None] | None = None

    def process(self, frame: np.ndarray, now: float | None = None) -> SubtitleState | None:
        """Update and return the subtitle state for this frame (None = no subtitle).

        now is the time the frame is processed (default: the clock). Replay
        passes its virtual time here.
        """
        start = self.clock() if now is None else now
        t0 = time.perf_counter()
        crop, rect = self.region.crop(frame)
        mask = text_mask(crop, self.text_threshold)
        has_text = looks_like_text(mask)
        changed = self.detector.changed(mask)
        self.times.record("mask", (time.perf_counter() - t0) * 1000)

        if not has_text:
            return self._clear(start)
        if not changed:
            return self.state

        t1 = time.perf_counter()
        lines = [ln for ln in self.ocr.read(crop) if ln.score >= self.min_score and ln.text]
        self.times.record("ocr", (time.perf_counter() - t1) * 1000)
        self.times.ocr_runs += 1
        if not lines:
            return self._clear(start)

        cleaned = clean_lines([ln.text for ln in lines])
        english = cleaned.text
        if not is_meaningful(english):
            return self._clear(start)

        box = _union([ln.box for ln in lines])
        assert box is not None
        cover = offset_box(box, rect[0], rect[1])

        if self.state is not None and same_subtitle(english, self.state.english):
            # Same line (OCR jitter or fade): keep the translation, follow the box.
            if cover != self.state.cover and not _inside(cover, self.state.band.rect):
                band = self._render(self.state.turkish, cleaned.speaker, frame, cover)
                self.state = SubtitleState(
                    self.state.english, self.state.turkish, self.state.provider, cover, band
                )
            return self.state

        t2 = time.perf_counter()
        try:
            result = self.chain.translate(english, list(self.context))
        except AllProvidersFailed as exc:
            self.last_error = str(exc)
            log.error("Translation failed: %s", exc)
            # Leave the English visible rather than covering it with nothing,
            # and retry on the next pass even if the frame does not change.
            self.state = None
            self.detector.reset()
            return None
        self.times.record("translate", (time.perf_counter() - t2) * 1000)
        self.times.translations += 1
        self.last_error = None
        self.context.append(english)

        band = self._render(result.text, cleaned.speaker, frame, cover)
        self.state = SubtitleState(english, result.text, result.provider, cover, band)
        self._shown_at = start + (time.perf_counter() - t0)
        log.info("[%s] %s -> %s", result.provider, english, result.text)
        if self.on_translation is not None:
            try:
                self.on_translation(self.state, result)
            except Exception:
                log.exception("on_translation callback failed")
        return self.state

    def _clear(self, now: float) -> SubtitleState | None:
        """No subtitle on screen: drop the band, unless it is still in its minimum time."""
        # min_show_s == 0 means "clear at once", even if `now` is earlier than the
        # measured show time (a slow translation finishes after the next frame's start).
        held = self.min_show_s > 0 and now - self._shown_at < self.min_show_s
        if self.state is not None and held:
            return self.state
        self.state = None
        return None

    def _render(
        self, turkish: str, speaker: str | None, frame: np.ndarray, cover: Rect
    ) -> RenderedBand:
        t = time.perf_counter()
        text = f"{speaker}: {turkish}" if speaker else turkish
        h, w = frame.shape[:2]
        band = self.renderer.prepare(text, (w, h), cover)
        self.times.record("render", (time.perf_counter() - t) * 1000)
        return band


def _inside(inner: Rect, outer: Rect) -> bool:
    ix0, iy0, ix1, iy1 = inner
    ox0, oy0, ox1, oy1 = outer
    return ix0 >= ox0 and iy0 >= oy0 and ix1 <= ox1 and iy1 <= oy1
