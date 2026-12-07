import numpy as np
import pytest

from altyazi.region import (
    ChangeDetector,
    Region,
    looks_like_text,
    offset_box,
    text_mask,
    text_ratio,
    union_box,
)
from altyazi.synth import subtitle_frame


def test_region_to_pixels_and_crop():
    region = Region(0.1, 0.5, 0.9, 1.0)
    assert region.to_pixels(1000, 200) == (100, 100, 900, 200)
    frame = np.zeros((200, 1000, 3), np.uint8)
    crop, rect = region.crop(frame)
    assert crop.shape == (100, 800, 3)
    assert rect == (100, 100, 900, 200)


def test_region_never_empty_on_tiny_frames():
    x0, y0, x1, y1 = Region(0.99, 0.99, 1.0, 1.0).to_pixels(10, 10)
    assert x1 > x0 and y1 > y0


def test_mask_finds_white_and_yellow_text_only():
    img = np.full((10, 30, 3), 40, np.uint8)
    img[:, 0:10] = (255, 255, 255)  # white
    img[:, 10:20] = (0, 220, 230)  # yellow in BGR
    mask = text_mask(img, threshold=190)
    assert mask[:, :20].all()
    assert not mask[:, 20:].any()
    assert text_ratio(mask) == pytest.approx(2 / 3)


def test_mask_accepts_grayscale():
    gray = np.zeros((4, 4), np.uint8)
    gray[0, 0] = 250
    assert np.count_nonzero(text_mask(gray)) == 1


def test_looks_like_text_on_synthetic_frames():
    region = Region(0.08, 0.70, 0.92, 0.97)
    with_text, _ = subtitle_frame("Stay close to me.", 1280, 720)
    without, _ = subtitle_frame(None, 1280, 720)
    assert looks_like_text(text_mask(region.crop(with_text)[0]))
    assert not looks_like_text(text_mask(region.crop(without)[0]))


def test_looks_like_text_rejects_all_white():
    assert not looks_like_text(np.full((20, 20), 255, np.uint8))


def test_change_detector():
    det = ChangeDetector()
    a = np.zeros((48, 320), np.uint8)
    a[10:30, 20:200] = 255
    b = a.copy()
    b[10:30, 200:300] = 255
    assert det.changed(a) is True  # first frame always counts as a change
    assert det.changed(a.copy()) is False
    noisy = a.copy()
    noisy[0, 0] = 255  # one pixel of noise is not a change
    assert det.changed(noisy) is False
    assert det.changed(b) is True
    det.reset()
    assert det.changed(b) is True


def test_box_helpers():
    assert union_box([]) is None
    assert union_box([(0, 5, 10, 20), (8, 2, 30, 18)]) == (0, 2, 30, 20)
    assert offset_box((1, 2, 3, 4), 10, 100) == (11, 102, 13, 104)
