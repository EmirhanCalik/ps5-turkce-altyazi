import threading
import time

import numpy as np
import pytest

from altyazi.ocr import OcrLine
from altyazi.overlay import OverlayRenderer
from altyazi.pipeline import SubtitleProcessor
from altyazi.region import Region
from altyazi.runner import KEY_TOGGLE, LatestFrame, LiveRunner
from altyazi.synth import subtitle_frame
from altyazi.translate.chain import TranslatorChain
from fakes import FakeOcr, FakeTranslator

REGION = Region(0.08, 0.70, 0.92, 0.97)


class ListSource:
    def __init__(self, frames, live=False, delay=0.005):
        self.frames = list(frames)
        self.live = live
        self.fps = 60.0
        self.delay = delay
        self.closed = False

    def read(self):
        time.sleep(self.delay)
        return self.frames.pop(0) if self.frames else None

    def close(self):
        self.closed = True


def _subtitle_frames(n=60):
    frame, box = subtitle_frame("Stay close to me.", 640, 360)
    rx0, ry0, _, _ = REGION.to_pixels(640, 360)
    line = OcrLine(
        "Stay close to me.", 0.95, (box[0] - rx0, box[1] - ry0, box[2] - rx0, box[3] - ry0)
    )
    return [frame.copy() for _ in range(n)], line


def _processor(ocr):
    chain = TranslatorChain([FakeTranslator("fake")])
    return SubtitleProcessor(REGION, ocr, chain, OverlayRenderer())


def test_latest_frame_mailbox():
    box = LatestFrame()
    assert box.get(0, timeout=0.01) == (None, 0)
    a, b = np.zeros(1), np.ones(1)
    box.put(a)
    box.put(b)  # overwrites
    frame, seq = box.get(0)
    assert frame is b and seq == 2
    started = time.perf_counter()
    assert box.get(seq, timeout=0.05)[1] == 2  # nothing newer: times out
    assert time.perf_counter() - started >= 0.04


def test_latest_frame_end_wakes_waiters():
    box = LatestFrame()
    result = {}

    def wait():
        result["value"] = box.get(0, timeout=5)

    t = threading.Thread(target=wait)
    t.start()
    box.end()
    t.join(timeout=1)
    assert not t.is_alive()
    assert result["value"] == (None, 0)
    assert box.ended


def test_runner_shows_frames_with_turkish_band():
    frames, line = _subtitle_frames()
    original = frames[0].copy()
    source = ListSource(frames)
    shown = []
    runner = LiveRunner(
        source,
        _processor(FakeOcr([line])),
        show=lambda f: shown.append(f) or -1,
        ocr_interval_s=0.0,
    )
    runner.run(max_seconds=10)
    assert source.closed
    assert runner.captured == 60
    assert 0 < runner.displayed <= 60
    assert runner.state is not None
    assert any(not np.array_equal(f, original) for f in shown)  # band was pasted
    assert np.array_equal(frames[0], original)  # source frames untouched


def test_quit_key_stops_runner():
    frames, line = _subtitle_frames(500)
    source = ListSource(frames)
    runner = LiveRunner(source, _processor(FakeOcr([line])), show=lambda f: ord("q"))
    runner.run(max_seconds=10)
    assert runner.displayed == 1
    assert source.closed


def test_space_toggles_overlay():
    frames, line = _subtitle_frames(5)
    runner = LiveRunner(ListSource(frames), _processor(FakeOcr([line])), show=lambda f: KEY_TOGGLE)
    runner.run(max_seconds=10)
    assert runner.overlay_enabled is (runner.displayed % 2 == 0)


def test_compose_respects_toggle():
    frames, line = _subtitle_frames(1)
    proc = _processor(FakeOcr([line]))
    runner = LiveRunner(ListSource([]), proc)
    runner._state = proc.process(frames[0])
    composed = runner.compose(frames[0])
    assert not np.array_equal(composed, frames[0])
    runner.overlay_enabled = False
    assert runner.compose(frames[0]) is frames[0]


def test_processing_errors_do_not_stop_display():
    frames, _ = _subtitle_frames(30)
    runner = LiveRunner(
        ListSource(frames),
        _processor(FakeOcr(fail_with=RuntimeError("ocr died"))),
        show=lambda f: -1,
        ocr_interval_s=0.0,
    )
    runner.run(max_seconds=10)
    assert runner.displayed > 0
    assert runner.state is None


def test_live_source_gives_up_after_repeated_failures(monkeypatch):
    monkeypatch.setattr("altyazi.runner.time.sleep", lambda s: None)
    source = ListSource([], live=True, delay=0)
    runner = LiveRunner(source, _processor(FakeOcr()))
    started = time.perf_counter()
    runner.run(max_seconds=10)
    assert time.perf_counter() - started < 5
    assert runner.displayed == 0
    assert source.closed


def test_max_seconds_limits_run():
    frames, line = _subtitle_frames(10_000)
    runner = LiveRunner(
        ListSource(frames, delay=0.001), _processor(FakeOcr([line])), show=lambda f: -1
    )
    started = time.perf_counter()
    runner.run(max_seconds=0.3)
    assert time.perf_counter() - started < 3


def test_next_wait_polls_soon_after_a_cheap_pass():
    from altyazi.runner import next_wait

    # Only the change check ran: look again after the short poll time.
    assert next_wait(0.12, 0.002, ran_ocr=False) == pytest.approx(0.028)
    # OCR ran: wait out the rest of the interval to cap CPU use.
    assert next_wait(0.12, 0.09, ran_ocr=True) == pytest.approx(0.03)
    assert next_wait(0.12, 0.5, ran_ocr=True) == 0.0
    # The poll never waits longer than the interval itself.
    assert next_wait(0.01, 0.0, ran_ocr=False) == pytest.approx(0.01)
