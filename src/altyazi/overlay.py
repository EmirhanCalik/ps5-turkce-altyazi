"""Draw a black band over the English subtitle and write the Turkish text on it.

Text is rendered once per subtitle (Pillow, full Unicode) and then pasted into
every frame with a plain numpy copy, so the per-frame cost stays tiny.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from altyazi.region import Rect

FONT_CANDIDATES = [
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]


def find_font(preferred: str | None = None) -> str | None:
    if preferred:
        if Path(preferred).is_file():
            return preferred
        print(f"Font not found: {preferred}, using a system font", file=sys.stderr)
    for candidate in FONT_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    return None


@lru_cache(maxsize=64)
def _load_font(path: str | None, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if path:
        return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


@dataclass(frozen=True)
class RenderedBand:
    x0: int
    y0: int
    image: np.ndarray  # BGR, already sized to fit inside the frame
    text: str
    # Per-pixel opacity 0-255 (HxW). None means fully opaque.
    alpha: np.ndarray | None = None

    @property
    def rect(self) -> Rect:
        h, w = self.image.shape[:2]
        return self.x0, self.y0, self.x0 + w, self.y0 + h


def wrap_text(text: str, font, max_width: int, draw: ImageDraw.ImageDraw) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        trial = f"{current} {word}"
        if draw.textlength(trial, font=font) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


class OverlayRenderer:
    def __init__(
        self,
        font_path: str | None = None,
        max_font_size: int = 46,
        min_font_size: int = 18,
        max_lines: int = 3,
        padding: int = 14,
        text_color: tuple[int, int, int] = (255, 255, 255),
        band_color: tuple[int, int, int] = (0, 0, 0),
        band_opacity: float = 1.0,
    ):
        self.band_color = band_color
        self.band_opacity = float(np.clip(band_opacity, 0.0, 1.0))
        self.font_path = find_font(font_path)
        self.max_font_size = max_font_size
        self.min_font_size = min_font_size
        self.max_lines = max_lines
        self.padding = padding
        self.text_color = text_color
        self._scratch = ImageDraw.Draw(Image.new("RGB", (1, 1)))

    @classmethod
    def from_settings(cls, settings) -> OverlayRenderer:
        from altyazi.config import parse_hex_color

        return cls(
            settings.font_path,
            settings.max_font_size,
            text_color=parse_hex_color(settings.text_color),
            band_color=parse_hex_color(settings.band_color),
            band_opacity=settings.band_opacity,
        )

    def _layout(self, text: str, max_width: int, size: int):
        font = _load_font(self.font_path, size)
        lines = wrap_text(text, font, max_width, self._scratch)
        ascent, descent = font.getmetrics()
        line_h = int((ascent + descent) * 1.1)
        widths = [self._scratch.textlength(line, font=font) for line in lines]
        return font, lines, line_h, (max(widths) if widths else 0)

    def prepare(self, text: str, frame_size: tuple[int, int], cover: Rect) -> RenderedBand:
        """Lay out `text` in a black band that covers `cover` (the English text box).

        frame_size is (width, height). The band is centred on the English text,
        at least as large as it, and grows if the Turkish text needs more room.
        """
        frame_w, frame_h = frame_size
        cx0, cy0, cx1, cy1 = cover
        pad = self.padding
        # Allow the band to be wider than the English line: Turkish is often longer.
        target_w = max(cx1 - cx0 + 2 * pad, int(frame_w * 0.6))
        target_w = min(target_w, frame_w)
        text_w_limit = max(target_w - 2 * pad, 20)
        cover_h = cy1 - cy0

        # Largest font that fits in max_lines; start near the English text height.
        start = min(self.max_font_size, max(self.min_font_size, int(cover_h * 0.75)))
        size = start
        font, lines, line_h, text_w = self._layout(text, text_w_limit, size)
        while size > self.min_font_size and len(lines) > self.max_lines:
            size -= 2
            font, lines, line_h, text_w = self._layout(text, text_w_limit, size)

        band_h = max(cover_h + 2 * pad, len(lines) * line_h + 2 * pad)
        band_h = min(band_h, frame_h)
        band_w = min(frame_w, max(cx1 - cx0 + 2 * pad, int(text_w) + 2 * pad))

        center_x = (cx0 + cx1) // 2
        center_y = (cy0 + cy1) // 2
        x0 = int(np.clip(center_x - band_w // 2, 0, frame_w - band_w))
        y0 = int(np.clip(center_y - band_h // 2, 0, frame_h - band_h))

        image = Image.new("RGB", (band_w, band_h), self.band_color)
        # Text mask drawn separately so a see-through band keeps solid text.
        mask = Image.new("L", (band_w, band_h), 0)
        draw = ImageDraw.Draw(image)
        mask_draw = ImageDraw.Draw(mask)
        total_h = len(lines) * line_h
        y = (band_h - total_h) // 2
        for line in lines:
            w = draw.textlength(line, font=font)
            draw.text(((band_w - w) / 2, y), line, font=font, fill=self.text_color)
            mask_draw.text(((band_w - w) / 2, y), line, font=font, fill=255)
            y += line_h
        bgr = np.asarray(image)[:, :, ::-1].copy()
        alpha = None
        if self.band_opacity < 1.0:
            text_alpha = np.asarray(mask, dtype=np.float32) / 255.0
            alpha = (self.band_opacity + (1.0 - self.band_opacity) * text_alpha) * 255.0
            alpha = alpha.round().astype(np.uint8)
        return RenderedBand(x0, y0, bgr, text, alpha)

    @staticmethod
    def apply(frame: np.ndarray, band: RenderedBand) -> np.ndarray:
        """Paste the band into the frame in place and return the frame."""
        x0, y0, x1, y1 = band.rect
        fh, fw = frame.shape[:2]
        x1c, y1c = min(x1, fw), min(y1, fh)
        if x1c <= x0 or y1c <= y0:
            return frame
        image = band.image[: y1c - y0, : x1c - x0]
        if band.alpha is None:
            frame[y0:y1c, x0:x1c] = image
            return frame
        a = band.alpha[: y1c - y0, : x1c - x0, None].astype(np.uint16)
        region = frame[y0:y1c, x0:x1c].astype(np.uint16)
        blended = (image.astype(np.uint16) * a + region * (255 - a) + 127) // 255
        frame[y0:y1c, x0:x1c] = blended.astype(np.uint8)
        return frame
