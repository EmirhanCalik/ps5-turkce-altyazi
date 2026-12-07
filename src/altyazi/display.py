"""Full-screen output window on the chosen monitor (the TV)."""

from __future__ import annotations

import sys
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class Monitor:
    x: int
    y: int
    width: int
    height: int


def list_monitors() -> list[Monitor]:
    """Monitors in Windows order. Elsewhere returns one dummy 1920x1080 monitor."""
    if sys.platform != "win32":
        return [Monitor(0, 0, 1920, 1080)]
    import ctypes
    from ctypes import wintypes

    monitors: list[Monitor] = []

    callback_type = ctypes.WINFUNCTYPE(
        ctypes.c_int,
        wintypes.HMONITOR,
        wintypes.HDC,
        ctypes.POINTER(wintypes.RECT),
        wintypes.LPARAM,
    )

    def _callback(_hmon, _hdc, rect_ptr, _data):
        r = rect_ptr.contents
        monitors.append(Monitor(r.left, r.top, r.right - r.left, r.bottom - r.top))
        return 1

    ctypes.windll.user32.SetProcessDPIAware()
    ctypes.windll.user32.EnumDisplayMonitors(None, None, callback_type(_callback), 0)
    return monitors or [Monitor(0, 0, 1920, 1080)]


def pick_monitor(monitors: list[Monitor], index: int) -> Monitor:
    """index -1 = last monitor; out-of-range indexes are clamped."""
    if not monitors:
        raise ValueError("no monitors")
    if index < 0:
        index = len(monitors) + index
    return monitors[max(0, min(index, len(monitors) - 1))]


class OutputWindow:
    def __init__(self, name: str = "PS5 Altyazi", monitor: int = -1, fullscreen: bool = True):
        self.name = name
        cv2.namedWindow(name, cv2.WINDOW_NORMAL)
        target = pick_monitor(list_monitors(), monitor)
        cv2.moveWindow(name, target.x, target.y)
        if fullscreen:
            cv2.setWindowProperty(name, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
        else:
            cv2.resizeWindow(name, min(1280, target.width), min(720, target.height))

    def show(self, frame: np.ndarray) -> int:
        """Show a frame; returns the pressed key code or -1."""
        cv2.imshow(self.name, frame)
        key = cv2.waitKey(1)
        return key & 0xFF if key != -1 else -1

    def is_open(self) -> bool:
        try:
            return cv2.getWindowProperty(self.name, cv2.WND_PROP_VISIBLE) >= 1
        except cv2.error:
            return False

    def close(self) -> None:
        cv2.destroyWindow(self.name)
