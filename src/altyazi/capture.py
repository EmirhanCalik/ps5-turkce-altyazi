"""Frame sources: capture card (UVC via OpenCV) or a video file."""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

import cv2
import numpy as np


class FrameSource(Protocol):
    fps: float
    live: bool  # True for a capture card (retry on read errors), False for files

    def read(self) -> np.ndarray | None:
        """Next BGR frame, or None when the source has ended or failed."""
        ...

    def close(self) -> None: ...


def fourcc_to_str(code: float | int) -> str:
    value = int(code)
    if value <= 0:
        return "?"
    chars = "".join(chr((value >> (8 * i)) & 0xFF) for i in range(4))
    return chars if chars.isprintable() else "?"


def default_backend() -> int:
    """DirectShow on Windows: it lets us pick YUY2/MJPG reliably."""
    return cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY


CapFactory = Callable[[int, int], cv2.VideoCapture]


def measure_fps(cap: cv2.VideoCapture, frames: int = 15, warmup: int = 3) -> float:
    """Frames per second actually delivered (0 if reading fails)."""
    for _ in range(warmup):
        cap.read()
    start = time.perf_counter()
    for _ in range(frames):
        ok, _ = cap.read()
        if not ok:
            return 0.0
    return frames / max(time.perf_counter() - start, 1e-6)


def open_camera(
    index: int,
    width: int = 1920,
    height: int = 1080,
    fps: int = 60,
    pixel_format: str = "auto",
    backend: int | None = None,
    factory: CapFactory | None = None,
) -> cv2.VideoCapture:
    """Open a UVC device and request size, fps and pixel format.

    pixel_format "auto" asks for YUY2 first (uncompressed, best for OCR) and
    falls back to MJPG if the card cannot reach the requested fps with YUY2.
    """
    factory = factory or cv2.VideoCapture
    backend = default_backend() if backend is None else backend
    formats = ["YUY2", "MJPG"] if pixel_format.lower() == "auto" else [pixel_format.upper()]

    for fmt in formats:
        cap = factory(index, backend)
        if not cap.isOpened():
            cap.release()
            raise RuntimeError(f"Capture device {index} could not be opened")
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*fmt))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        cap.set(cv2.CAP_PROP_FPS, fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        got_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        got_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        got_fps = cap.get(cv2.CAP_PROP_FPS) or 0
        good = got_w == width and got_h == height and got_fps >= fps * 0.9
        if good and len(formats) > 1 and fmt != formats[-1]:
            # Cheap cards report the requested fps but deliver ~10 fps in YUY2.
            good = measure_fps(cap, frames=15) >= fps * 0.8
        if good or fmt == formats[-1]:
            return cap
        cap.release()
    raise AssertionError("unreachable")  # pragma: no cover


class CameraSource:
    live = True

    def __init__(self, cap: cv2.VideoCapture):
        self._cap = cap
        self.fps = cap.get(cv2.CAP_PROP_FPS) or 60.0
        self.width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.pixel_format = fourcc_to_str(cap.get(cv2.CAP_PROP_FOURCC))

    def read(self) -> np.ndarray | None:
        ok, frame = self._cap.read()
        return frame if ok else None

    def close(self) -> None:
        self._cap.release()


class VideoFileSource:
    """Plays a video file. realtime=True paces frames at the file's fps."""

    live = False

    def __init__(self, path: str | Path, realtime: bool = True, loop: bool = False):
        self.path = Path(path)
        if not self.path.is_file():
            raise FileNotFoundError(f"Video not found: {self.path}")
        self._cap = cv2.VideoCapture(str(self.path))
        if not self._cap.isOpened():
            raise RuntimeError(f"Video could not be opened: {self.path}")
        self.fps = self._cap.get(cv2.CAP_PROP_FPS) or 30.0
        self.width = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.height = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.frame_count = int(self._cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.realtime = realtime
        self.loop = loop
        self._next_time: float | None = None

    def read(self) -> np.ndarray | None:
        ok, frame = self._cap.read()
        if not ok and self.loop:
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = self._cap.read()
        if not ok:
            return None
        if self.realtime:
            now = time.perf_counter()
            if self._next_time is None:
                self._next_time = now
            delay = self._next_time - now
            if delay > 0:
                time.sleep(delay)
            self._next_time = max(self._next_time, now - 0.5) + 1.0 / self.fps
        return frame

    def close(self) -> None:
        self._cap.release()
