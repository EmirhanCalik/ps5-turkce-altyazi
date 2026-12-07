"""Check what a capture card really delivers: pixel format, size and measured fps."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

import cv2

from altyazi.capture import CapFactory, default_backend, fourcc_to_str


@dataclass(frozen=True)
class ProbeResult:
    requested: str
    actual_format: str
    width: int
    height: int
    reported_fps: float
    measured_fps: float
    frames: int
    opened: bool

    @property
    def full_hd(self) -> bool:
        return self.width == 1920 and self.height == 1080


def measure(
    index: int,
    fmt: str,
    seconds: float = 3.0,
    width: int = 1920,
    height: int = 1080,
    fps: int = 60,
    backend: int | None = None,
    factory: CapFactory | None = None,
    clock: Callable[[], float] = time.perf_counter,
) -> ProbeResult:
    factory = factory or cv2.VideoCapture
    cap = factory(index, default_backend() if backend is None else backend)
    if not cap.isOpened():
        cap.release()
        return ProbeResult(fmt, "?", 0, 0, 0.0, 0.0, 0, False)
    try:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*fmt))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        cap.set(cv2.CAP_PROP_FPS, fps)
        # Warm-up: the first frames are often slow while the device starts.
        for _ in range(5):
            cap.read()
        frames = 0
        start = clock()
        while clock() - start < seconds:
            ok, _ = cap.read()
            if not ok:
                break
            frames += 1
        elapsed = max(clock() - start, 1e-6)
        return ProbeResult(
            requested=fmt,
            actual_format=fourcc_to_str(cap.get(cv2.CAP_PROP_FOURCC)),
            width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
            height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
            reported_fps=float(cap.get(cv2.CAP_PROP_FPS) or 0.0),
            measured_fps=frames / elapsed,
            frames=frames,
            opened=True,
        )
    finally:
        cap.release()


def verdict(results: list[ProbeResult]) -> str:
    """Turkish summary for the user."""
    ok = [r for r in results if r.opened and r.frames > 0]
    if not ok:
        return (
            "Kart görüntü vermedi. Kontrol: kart USB 3.0 (mavi) girişte mi, PS5 açık mı, "
            "PS5'te HDCP kapalı mı, başka bir program (OBS) kartı kullanıyor mu?"
        )
    yuy2 = next((r for r in ok if r.actual_format in ("YUY2", "YUYV")), None)
    mjpg = next((r for r in ok if r.actual_format == "MJPG"), None)
    if yuy2 and yuy2.full_hd and yuy2.measured_fps >= 50:
        return "Mükemmel: 1080p, sıkıştırmasız (YUY2), ~60 fps. Kart tam istediğimiz gibi."
    if mjpg and mjpg.full_hd and mjpg.measured_fps >= 50:
        extra = ""
        if yuy2:
            extra = f" YUY2 sadece ~{yuy2.measured_fps:.0f} fps veriyor."
        return (
            "Kullanılabilir: 1080p ~60 fps ama sıkıştırılmış (MJPG)."
            + extra
            + " Uygulama MJPG ile çalışır; iade gerekmez."
        )
    best = max(ok, key=lambda r: r.measured_fps)
    return (
        f"Zayıf: en iyi sonuç {best.actual_format} {best.width}x{best.height} "
        f"~{best.measured_fps:.0f} fps. PS5 çözünürlüğünü 1080p yap, kartı başka USB 3.0 "
        "girişe tak ve tekrar dene. Düzelmezse kartı iade etmeyi düşün."
    )


def list_cameras(
    max_index: int = 6, backend: int | None = None, factory: CapFactory | None = None
) -> list[int]:
    factory = factory or cv2.VideoCapture
    found = []
    for index in range(max_index):
        cap = factory(index, default_backend() if backend is None else backend)
        try:
            if cap.isOpened() and cap.read()[0]:
                found.append(index)
        finally:
            cap.release()
    return found
