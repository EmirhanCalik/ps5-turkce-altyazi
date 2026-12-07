import types

import numpy as np
import pytest

from altyazi.display import Monitor, list_monitors, pick_monitor
from altyazi.ocr import OcrLine, RapidOcrEngine, sort_reading_order
from altyazi.region import Region
from altyazi.synth import DEMO_LINES, subtitle_frame
from altyazi.textclean import clean_lines, similarity
from fakes import HAS_RAPIDOCR


def _line(text, x, y, h=30):
    return OcrLine(text, 0.9, (x, y, x + 100, y + h))


def test_sort_reading_order():
    lines = [_line("second", 300, 52), _line("third", 10, 100), _line("first", 10, 50)]
    assert [ln.text for ln in sort_reading_order(lines)] == ["first", "second", "third"]
    assert sort_reading_order([]) == []


def _engine_with(result) -> RapidOcrEngine:
    engine = RapidOcrEngine.__new__(RapidOcrEngine)
    engine._engine = lambda image, use_cls=False: result
    return engine


def test_rapidocr_result_is_converted_to_lines():
    result = types.SimpleNamespace(
        boxes=np.array(
            [
                [[10, 60], [200, 60], [200, 90], [10, 90]],
                [[12.4, 10], [180.2, 10], [180.2, 40.5], [12.4, 40.5]],
            ]
        ),
        txts=("bottom line", "top line"),
        scores=(0.8, 0.95),
    )
    lines = _engine_with(result).read(np.zeros((100, 300, 3), np.uint8))
    assert [ln.text for ln in lines] == ["top line", "bottom line"]
    assert lines[0].box == (12, 10, 181, 41)
    assert lines[0].score == pytest.approx(0.95)


@pytest.mark.parametrize(
    "result", [types.SimpleNamespace(boxes=None), types.SimpleNamespace(boxes=[])]
)
def test_rapidocr_empty_result(result):
    assert _engine_with(result).read(np.zeros((10, 10, 3), np.uint8)) == []


@pytest.mark.ocr
@pytest.mark.skipif(not HAS_RAPIDOCR, reason="rapidocr not installed")
def test_real_rapidocr_reads_synthetic_subtitles():
    engine = RapidOcrEngine()
    region = Region(0.08, 0.70, 0.92, 0.97)
    for seed, text in enumerate(DEMO_LINES):
        frame, _ = subtitle_frame(text, 1920, 1080, seed)
        crop, _ = region.crop(frame)
        lines = engine.read(crop)
        got = clean_lines([ln.text for ln in lines]).full
        assert similarity(got, text) >= 0.9, (got, text)


# --- display helpers (no window is opened) --------------------------------------


def test_pick_monitor():
    monitors = [Monitor(0, 0, 1920, 1080), Monitor(1920, 0, 1920, 1080)]
    assert pick_monitor(monitors, -1) == monitors[1]
    assert pick_monitor(monitors, 0) == monitors[0]
    assert pick_monitor(monitors, 9) == monitors[1]
    assert pick_monitor(monitors, -9) == monitors[0]
    with pytest.raises(ValueError):
        pick_monitor([], 0)


def test_list_monitors_returns_at_least_one():
    monitors = list_monitors()
    assert monitors
    assert all(m.width > 0 and m.height > 0 for m in monitors)


# --- model choice ---------------------------------------------------------------


@pytest.mark.skipif(not HAS_RAPIDOCR, reason="rapidocr not installed")
@pytest.mark.parametrize("model", ["tiny", "small"])
def test_rapidocr_engine_asks_for_the_chosen_model(monkeypatch, model):
    import rapidocr
    from rapidocr.utils.typings import ModelType

    seen = {}

    class FakeRapidOCR:
        def __init__(self, params):
            seen.update(params)

    monkeypatch.setattr(rapidocr, "RapidOCR", FakeRapidOCR)
    RapidOcrEngine(model=model, det_size=640)
    assert seen["Det.model_type"] is ModelType(model)
    assert seen["Rec.model_type"] is ModelType(model)
    assert seen["Det.limit_side_len"] == 640


def test_rapidocr_engine_rejects_unknown_model():
    with pytest.raises(ValueError, match="model"):
        RapidOcrEngine(model="huge")
