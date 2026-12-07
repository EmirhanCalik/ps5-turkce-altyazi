"""Live loop: capture thread, OCR/translate worker thread, display on the main thread.

The display never waits for OCR or translation. It always shows the newest
frame and pastes the newest finished Turkish band on top of it.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

import numpy as np

from altyazi.capture import FrameSource
from altyazi.overlay import OverlayRenderer
from altyazi.pipeline import SubtitleProcessor, SubtitleState

log = logging.getLogger(__name__)

KEY_QUIT = {ord("q"), 27}  # q or Esc
KEY_TOGGLE = ord(" ")  # space: overlay on/off


class LatestFrame:
    """Single-slot mailbox: writers overwrite, readers get the newest frame."""

    def __init__(self):
        self._cond = threading.Condition()
        self._frame: np.ndarray | None = None
        self._seq = 0
        self.ended = False

    def put(self, frame: np.ndarray) -> None:
        with self._cond:
            self._frame = frame
            self._seq += 1
            self._cond.notify_all()

    def end(self) -> None:
        with self._cond:
            self.ended = True
            self._cond.notify_all()

    def get(self, after_seq: int, timeout: float = 1.0) -> tuple[np.ndarray | None, int]:
        """Wait for a frame newer than after_seq. Returns (frame, seq)."""
        with self._cond:
            self._cond.wait_for(lambda: self._seq > after_seq or self.ended, timeout)
            return self._frame, self._seq


# A pass that only checks whether the subtitle area changed costs ~2 ms, so the
# worker looks again this soon instead of waiting the whole OCR interval.
POLL_S = 0.03


def next_wait(interval_s: float, elapsed_s: float, ran_ocr: bool, poll_s: float = POLL_S) -> float:
    """Seconds to wait before the worker takes the next frame.

    After an OCR pass the worker waits out the interval (caps CPU use). After a
    cheap pass (nothing changed) it looks again after `poll_s`, so a new line is
    noticed within ~30 ms instead of up to a whole interval later.
    """
    target = interval_s if ran_ocr else min(poll_s, interval_s)
    return max(0.0, target - elapsed_s)


class LiveRunner:
    def __init__(
        self,
        source: FrameSource,
        processor: SubtitleProcessor,
        show: Callable[[np.ndarray], int] | None = None,
        ocr_interval_s: float = 0.12,
        stats_every_s: float = 10.0,
    ):
        self.source = source
        self.processor = processor
        self.show = show
        self.ocr_interval_s = ocr_interval_s
        self.stats_every_s = stats_every_s
        self.frames = LatestFrame()
        self.stop_event = threading.Event()
        self.overlay_enabled = True
        self._state: SubtitleState | None = None
        self._state_lock = threading.Lock()
        self.displayed = 0
        self.captured = 0
        self.started_at: float | None = None
        self.last_output: np.ndarray | None = None  # newest composed frame (preview)

    def stop(self) -> None:
        self.stop_event.set()

    def latest_frame(self) -> np.ndarray | None:
        """Newest raw frame from the source (no overlay)."""
        frame, _ = self.frames.get(-1, timeout=0)
        return frame

    @property
    def state(self) -> SubtitleState | None:
        with self._state_lock:
            return self._state

    def _capture_loop(self) -> None:
        failures = 0
        while not self.stop_event.is_set():
            frame = self.source.read()
            if frame is None:
                failures += 1
                if failures >= 30 or not getattr(self.source, "live", False):
                    # Video ended, or the card stopped delivering frames.
                    break
                time.sleep(0.05)
                continue
            failures = 0
            self.captured += 1
            self.frames.put(frame)
        self.frames.end()

    def _worker_loop(self) -> None:
        seq = 0
        while not self.stop_event.is_set():
            started = time.perf_counter()
            frame, new_seq = self.frames.get(seq)
            if frame is None or new_seq == seq:
                if self.frames.ended:
                    break
                continue
            seq = new_seq
            ocr_runs = self.processor.times.ocr_runs
            try:
                state = self.processor.process(frame)
            except Exception:
                log.exception("Subtitle processing failed")
                state = None
            with self._state_lock:
                self._state = state
            if self.frames.ended:
                break
            ran_ocr = self.processor.times.ocr_runs != ocr_runs
            remaining = next_wait(self.ocr_interval_s, time.perf_counter() - started, ran_ocr)
            if remaining > 0:
                self.stop_event.wait(remaining)

    def compose(self, frame: np.ndarray) -> np.ndarray:
        state = self.state
        if state is not None and self.overlay_enabled:
            frame = frame.copy()
            OverlayRenderer.apply(frame, state.band)
        return frame

    def run(self, max_seconds: float | None = None) -> None:
        threads = [
            threading.Thread(target=self._capture_loop, name="capture", daemon=True),
            threading.Thread(target=self._worker_loop, name="ocr", daemon=True),
        ]
        for t in threads:
            t.start()
        start = last_stats = time.perf_counter()
        self.started_at = start
        seq = 0
        try:
            while not self.stop_event.is_set():
                frame, new_seq = self.frames.get(seq, timeout=0.5)
                if frame is None or new_seq == seq:  # timed out or source ended
                    if self.frames.ended:
                        break
                    continue
                seq = new_seq
                out = self.compose(frame)
                self.last_output = out
                self.displayed += 1
                if self.show is not None:
                    key = self.show(out)
                    if key in KEY_QUIT:
                        break
                    if key == KEY_TOGGLE:
                        self.overlay_enabled = not self.overlay_enabled
                now = time.perf_counter()
                if now - last_stats >= self.stats_every_s:
                    self._log_stats(now - start)
                    last_stats = now
                if max_seconds is not None and now - start >= max_seconds:
                    break
                if self.frames.ended:
                    break
        finally:
            self.stop_event.set()
            for t in threads:
                t.join(timeout=2)
            self.source.close()

    def _log_stats(self, elapsed: float) -> None:
        t = self.processor.times
        log.info(
            "fps in/out %.1f/%.1f | OCR %.0f ms | translate %.0f ms | %d translations",
            self.captured / elapsed,
            self.displayed / elapsed,
            t.average("ocr"),
            t.average("translate"),
            t.translations,
        )
