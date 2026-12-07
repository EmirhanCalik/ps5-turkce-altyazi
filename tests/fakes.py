"""Test doubles shared by several test modules."""

from __future__ import annotations

import importlib.util

import numpy as np

from altyazi.ocr import OcrLine

HAS_RAPIDOCR = importlib.util.find_spec("rapidocr") is not None


class FakeOcr:
    """Returns scripted lines; records how often it was called."""

    def __init__(self, lines: list[OcrLine] | None = None, fail_with: Exception | None = None):
        self.lines = lines or []
        self.fail_with = fail_with
        self.calls = 0

    def read(self, image: np.ndarray) -> list[OcrLine]:
        self.calls += 1
        if self.fail_with is not None:
            raise self.fail_with
        return list(self.lines)


class FakeTranslator:
    def __init__(self, name: str = "fake", prefix: str = "TR:", fail_with: Exception | None = None):
        self.name = name
        self.prefix = prefix
        self.fail_with = fail_with
        self.calls: list[tuple[str, list[str]]] = []

    def translate(self, text: str, context: list[str]) -> str:
        self.calls.append((text, list(context)))
        if self.fail_with is not None:
            raise self.fail_with
        return f"{self.prefix} {text}"


class FakeClock:
    def __init__(self, start: float = 1000.0, step: float = 0.0):
        self.now = start
        self.step = step  # added after every read, to simulate time passing

    def __call__(self) -> float:
        value = self.now
        self.now += self.step
        return value

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeCap:
    """Stand-in for cv2.VideoCapture.

    supported maps a FOURCC string to (width, height, fps) the device accepts;
    other formats keep the previous values, like real drivers do.
    """

    def __init__(
        self,
        opened: bool = True,
        supported: dict[str, tuple[int, int, float]] | None = None,
        frames: int | None = None,
        frame_shape: tuple[int, int] = (1080, 1920),
    ):
        import cv2

        self._cv2 = cv2
        self.opened = opened
        self.supported = supported or {"YUY2": (1920, 1080, 60.0), "MJPG": (1920, 1080, 60.0)}
        self.frames_left = frames
        self.frame_shape = frame_shape
        self.props: dict[int, float] = {
            cv2.CAP_PROP_FRAME_WIDTH: 640,
            cv2.CAP_PROP_FRAME_HEIGHT: 480,
            cv2.CAP_PROP_FPS: 30.0,
            cv2.CAP_PROP_FOURCC: 0,
        }
        self.released = False
        self.reads = 0

    def isOpened(self) -> bool:  # noqa: N802 - OpenCV name
        return self.opened

    def set(self, prop: int, value: float) -> bool:
        cv2 = self._cv2
        if prop == cv2.CAP_PROP_FOURCC:
            fourcc = "".join(chr((int(value) >> (8 * i)) & 0xFF) for i in range(4))
            if fourcc in self.supported:
                w, h, fps = self.supported[fourcc]
                self.props.update(
                    {
                        cv2.CAP_PROP_FOURCC: value,
                        cv2.CAP_PROP_FRAME_WIDTH: w,
                        cv2.CAP_PROP_FRAME_HEIGHT: h,
                        cv2.CAP_PROP_FPS: fps,
                    }
                )
            return True
        return True  # size/fps requests are ignored: the format decides

    def get(self, prop: int) -> float:
        return self.props.get(prop, 0.0)

    def read(self):
        self.reads += 1
        if self.frames_left is not None:
            if self.frames_left <= 0:
                return False, None
            self.frames_left -= 1
        return True, np.zeros((*self.frame_shape, 3), np.uint8)

    def release(self) -> None:
        self.released = True
