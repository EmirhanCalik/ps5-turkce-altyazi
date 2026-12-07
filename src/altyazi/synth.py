"""Synthetic game-like frames with subtitles, for tests and demos (no card needed)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from altyazi.overlay import _load_font, find_font
from altyazi.region import Rect

DEMO_LINES = [
    "Stay close to me.",
    "We need to find shelter before nightfall.",
    "ARTHUR: I don't trust him. Not one bit.",
    "Where did you get that weapon?",
    "Let's go, the bridge won't hold much longer!",
]


def game_background(width: int, height: int, seed: int = 0) -> np.ndarray:
    """Darkish gradient with soft shapes: roughly what a game scene looks like."""
    rng = np.random.default_rng(seed)
    y = np.linspace(0, 1, height, dtype=np.float32)[:, None]
    x = np.linspace(0, 1, width, dtype=np.float32)[None, :]
    base = rng.uniform(30, 90, size=3)
    tint = rng.uniform(-40, 40, size=3)
    frame = np.empty((height, width, 3), dtype=np.float32)
    for c in range(3):
        frame[:, :, c] = base[c] + tint[c] * y + 20 * np.sin(6 * x + c)
    img = np.clip(frame, 0, 255).astype(np.uint8)
    for _ in range(12):
        center = (int(rng.integers(0, width)), int(rng.integers(0, int(height * 0.65))))
        radius = int(rng.integers(height // 30, height // 6))
        color = tuple(int(v) for v in rng.integers(20, 150, size=3))
        cv2.circle(img, center, radius, color, -1)
    return cv2.GaussianBlur(img, (0, 0), 3)


def draw_subtitle(
    frame: np.ndarray,
    text: str,
    font_size: int | None = None,
    bottom_margin: float = 0.08,
    color: tuple[int, int, int] = (255, 255, 255),
) -> Rect:
    """Draw white text with a black outline at the bottom centre (in place). Returns its box."""
    h, w = frame.shape[:2]
    font_size = font_size or max(16, h // 22)
    font = _load_font(find_font(), font_size)
    image = Image.fromarray(frame[:, :, ::-1])
    draw = ImageDraw.Draw(image)
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font, stroke_width=3)
    tw, th = right - left, bottom - top
    x = (w - tw) // 2 - left
    y = int(h * (1 - bottom_margin)) - th - top
    draw.text((x, y), text, font=font, fill=color, stroke_width=3, stroke_fill=(0, 0, 0))
    frame[:] = np.asarray(image)[:, :, ::-1]
    return x + left, y + top, x + right, y + bottom


def subtitle_frame(
    text: str | None, width: int = 1280, height: int = 720, seed: int = 0
) -> tuple[np.ndarray, Rect | None]:
    frame = game_background(width, height, seed)
    box = draw_subtitle(frame, text) if text else None
    return frame, box


def make_demo_video(
    path: str | Path,
    lines: list[str] | None = None,
    width: int = 1280,
    height: int = 720,
    fps: int = 30,
    seconds_per_line: float = 2.5,
    gap_seconds: float = 0.6,
) -> Path:
    """Write an mp4 where subtitles appear and disappear like in a game."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = lines or DEMO_LINES
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
    if not writer.isOpened():
        raise RuntimeError(f"Cannot write video: {path}")
    try:
        for i, line in enumerate(lines):
            background = game_background(width, height, seed=i)
            with_text = background.copy()
            draw_subtitle(with_text, line)
            for _ in range(int(seconds_per_line * fps)):
                writer.write(with_text)
            for _ in range(int(gap_seconds * fps)):
                writer.write(background)
    finally:
        writer.release()
    return path
