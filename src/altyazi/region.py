"""Subtitle region, bright-text mask and change detection."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

Rect = tuple[int, int, int, int]  # x0, y0, x1, y1 in pixels, x1/y1 exclusive


@dataclass(frozen=True)
class Region:
    x0: float
    y0: float
    x1: float
    y1: float

    @classmethod
    def from_tuple(cls, values: tuple[float, float, float, float]) -> Region:
        return cls(*values)

    def to_pixels(self, width: int, height: int) -> Rect:
        x0 = max(0, min(width - 1, round(self.x0 * width)))
        y0 = max(0, min(height - 1, round(self.y0 * height)))
        x1 = max(x0 + 1, min(width, round(self.x1 * width)))
        y1 = max(y0 + 1, min(height, round(self.y1 * height)))
        return x0, y0, x1, y1

    def crop(self, frame: np.ndarray) -> tuple[np.ndarray, Rect]:
        h, w = frame.shape[:2]
        rect = self.to_pixels(w, h)
        x0, y0, x1, y1 = rect
        return frame[y0:y1, x0:x1], rect


def text_mask(crop: np.ndarray, threshold: int = 190) -> np.ndarray:
    """Pixels bright enough to be subtitle text (white or yellow), as uint8 0/255."""
    # Max channel keeps yellow text (high R+G) bright as well as white.
    gray = crop if crop.ndim == 2 else crop.max(axis=2)
    _, mask = cv2.threshold(gray, threshold, 255, cv2.THRESH_BINARY)
    return mask


def text_ratio(mask: np.ndarray) -> float:
    return float(np.count_nonzero(mask)) / max(mask.size, 1)


def looks_like_text(mask: np.ndarray, low: float = 0.001, high: float = 0.35) -> bool:
    """Subtitle text covers a small but non-zero part of the region."""
    return low <= text_ratio(mask) <= high


class ChangeDetector:
    """Says whether the subtitle area changed enough to need a new OCR pass."""

    def __init__(self, threshold: float = 0.015, size: tuple[int, int] = (320, 48)):
        self.threshold = threshold
        self.size = size
        self._last: np.ndarray | None = None

    def reset(self) -> None:
        self._last = None

    def changed(self, mask: np.ndarray) -> bool:
        small = cv2.resize(mask, self.size, interpolation=cv2.INTER_AREA)
        small = (small > 64).astype(np.uint8)
        if self._last is None:
            self._last = small
            return True
        diff = np.count_nonzero(small != self._last) / small.size
        if diff >= self.threshold:
            self._last = small
            return True
        return False


def union_box(boxes: list[Rect]) -> Rect | None:
    if not boxes:
        return None
    return (
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    )


def offset_box(box: Rect, dx: int, dy: int) -> Rect:
    return box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy
