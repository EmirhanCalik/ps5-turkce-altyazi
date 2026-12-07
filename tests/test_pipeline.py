import numpy as np
import pytest

from altyazi.ocr import OcrLine
from altyazi.overlay import OverlayRenderer
from altyazi.pipeline import SubtitleProcessor
from altyazi.region import Region
from altyazi.synth import subtitle_frame
from altyazi.translate.base import TranslationError
from altyazi.translate.chain import TranslatorChain
from fakes import FakeOcr, FakeTranslator

REGION = Region(0.08, 0.70, 0.92, 0.97)
W, H = 1280, 720


def _frame(text, seed=0):
    frame, box = subtitle_frame(text, W, H, seed)
    return frame, box


def _ocr_line(text, frame_box, score=0.95):
    """OcrLine with the box converted to region-crop coordinates."""
    rx0, ry0, _, _ = REGION.to_pixels(W, H)
    x0, y0, x1, y1 = frame_box
    return OcrLine(text, score, (x0 - rx0, y0 - ry0, x1 - rx0, y1 - ry0))


def _processor(ocr, *translators, clock=None, min_show_s=0.0):
    chain = TranslatorChain(
        list(translators) or [FakeTranslator("fake")], clock=clock or (lambda: 0.0)
    )
    return SubtitleProcessor(REGION, ocr, chain, OverlayRenderer(), min_show_s=min_show_s)


@pytest.fixture(scope="module")
def stay_close():
    return _frame("Stay close to me.")


def test_no_subtitle_means_no_ocr():
    ocr = FakeOcr()
    proc = _processor(ocr)
    frame, _ = _frame(None)
    assert proc.process(frame) is None
    assert ocr.calls == 0
    assert proc.times.average("mask") >= 0


def test_new_subtitle_is_translated_and_rendered(stay_close):
    frame, box = stay_close
    translator = FakeTranslator("fake")
    proc = _processor(FakeOcr([_ocr_line("Stay close to me.", box)]), translator)
    state = proc.process(frame)
    assert state is not None
    assert state.english == "Stay close to me."
    assert state.turkish == "TR: Stay close to me."
    assert state.provider == "fake"
    assert state.cover == box
    bx0, by0, bx1, by1 = state.band.rect
    assert bx0 <= box[0] and by0 <= box[1] and bx1 >= box[2] and by1 >= box[3]
    assert proc.times.ocr_runs == 1 and proc.times.translations == 1


def test_unchanged_frame_skips_ocr(stay_close):
    frame, box = stay_close
    ocr = FakeOcr([_ocr_line("Stay close to me.", box)])
    proc = _processor(ocr)
    first = proc.process(frame)
    second = proc.process(frame.copy())
    assert second is first
    assert ocr.calls == 1


def test_ocr_jitter_keeps_translation(stay_close):
    frame, box = stay_close
    ocr = FakeOcr([_ocr_line("Stay close to me.", box)])
    translator = FakeTranslator("fake")
    proc = _processor(ocr, translator)
    first = proc.process(frame)
    ocr.lines = [_ocr_line("Stay close to me", box, 0.9)]  # OCR dropped the dot
    proc.detector.reset()
    second = proc.process(frame)
    assert second is first
    assert len(translator.calls) == 1


def test_same_subtitle_moving_box_rerenders_band(stay_close):
    frame, box = stay_close
    ocr = FakeOcr([_ocr_line("Stay close to me.", box)])
    translator = FakeTranslator("fake")
    proc = _processor(ocr, translator)
    first = proc.process(frame)
    moved = (box[0], box[1] - 80, box[2], box[3] - 80)  # well outside the old band
    ocr.lines = [_ocr_line("Stay close to me.", moved)]
    proc.detector.reset()
    second = proc.process(frame)
    assert second.turkish == first.turkish
    assert second.cover == moved
    assert second.band.rect != first.band.rect
    assert len(translator.calls) == 1


def test_next_subtitle_gets_previous_lines_as_context(stay_close):
    frame, box = stay_close
    ocr = FakeOcr([_ocr_line("Stay close to me.", box)])
    translator = FakeTranslator("fake")
    proc = _processor(ocr, translator)
    proc.process(frame)
    frame2, box2 = _frame("Where did you get that weapon?", seed=1)
    ocr.lines = [_ocr_line("Where did you get that weapon?", box2)]
    state = proc.process(frame2)
    assert state.english == "Where did you get that weapon?"
    assert translator.calls[-1] == ("Where did you get that weapon?", ["Stay close to me."])


def test_two_line_subtitle_is_joined_and_box_united():
    frame, _ = _frame("We need to find shelter")
    rx0, ry0, _, _ = REGION.to_pixels(W, H)
    lines = [
        OcrLine("We need to find", 0.9, (300, 20, 700, 50)),
        OcrLine("shelter before nightfall.", 0.9, (280, 60, 720, 90)),
    ]
    proc = _processor(FakeOcr(lines))
    state = proc.process(frame)
    assert state.english == "We need to find shelter before nightfall."
    assert state.cover == (280 + rx0, 20 + ry0, 720 + rx0, 90 + ry0)


def test_speaker_name_kept_out_of_translation(stay_close):
    frame, box = stay_close
    translator = FakeTranslator("fake")
    proc = _processor(FakeOcr([_ocr_line("ARTHUR: I don't trust him.", box)]), translator)
    state = proc.process(frame)
    assert translator.calls[0][0] == "I don't trust him."
    assert state.band.text == "ARTHUR: TR: I don't trust him."


@pytest.mark.parametrize(
    "lines",
    [
        [],
        [OcrLine("Stay close to me.", 0.3, (0, 0, 10, 10))],  # below min_score
        [OcrLine("#|# 1 ##", 0.99, (0, 0, 10, 10))],  # OCR noise
    ],
)
def test_unusable_ocr_results_give_no_state(stay_close, lines):
    frame, _ = stay_close
    translator = FakeTranslator("fake")
    proc = _processor(FakeOcr(lines), translator)
    assert proc.process(frame) is None
    assert translator.calls == []


def test_subtitle_disappearing_clears_state(stay_close):
    frame, box = stay_close
    proc = _processor(FakeOcr([_ocr_line("Stay close to me.", box)]))
    assert proc.process(frame) is not None
    empty, _ = _frame(None)
    assert proc.process(empty) is None
    assert proc.state is None


def test_translation_failure_shows_english_and_retries(stay_close):
    frame, box = stay_close
    ocr = FakeOcr([_ocr_line("Stay close to me.", box)])
    flaky = FakeTranslator("flaky", fail_with=TranslationError("down"))
    now = [0.0]
    proc = _processor(ocr, flaky, clock=lambda: now[0])
    assert proc.process(frame) is None
    assert "down" in proc.last_error
    now[0] += 100  # cooldown over
    flaky.fail_with = None
    state = proc.process(frame)  # same frame, but the detector was reset
    assert state is not None and state.provider == "flaky"
    assert ocr.calls == 2
    assert proc.last_error is None


def test_frame_is_not_modified(stay_close):
    frame, box = stay_close
    original = frame.copy()
    _processor(FakeOcr([_ocr_line("Stay close to me.", box)])).process(frame)
    assert np.array_equal(frame, original)


def test_late_translation_stays_for_min_show_time(stay_close):
    # A slow translation lands just before the English disappears: the Turkish
    # must stay long enough to read instead of flashing for a split second.
    frame, box = stay_close
    empty, _ = _frame(None)
    proc = _processor(FakeOcr([_ocr_line("Stay close to me.", box)]), min_show_s=1.5)
    shown = proc.process(frame, now=10.0)
    assert shown is not None
    assert proc.process(empty, now=10.4) is shown
    assert proc.process(empty, now=11.4) is shown
    assert proc.process(empty, now=11.6) is None
    assert proc.state is None


def test_min_show_time_does_not_block_the_next_line(stay_close):
    frame, box = stay_close
    nxt, nbox = _frame("Follow me.", seed=3)
    ocr = FakeOcr([_ocr_line("Stay close to me.", box)])
    proc = _processor(ocr, min_show_s=5.0)
    proc.process(frame, now=0.0)
    ocr.lines = [_ocr_line("Follow me.", nbox)]
    state = proc.process(nxt, now=0.5)
    assert state is not None and state.english == "Follow me."


def test_min_show_time_zero_clears_at_once(stay_close):
    frame, box = stay_close
    empty, _ = _frame(None)
    proc = _processor(FakeOcr([_ocr_line("Stay close to me.", box)]), min_show_s=0.0)
    assert proc.process(frame, now=0.0) is not None
    assert proc.process(empty, now=0.01) is None
