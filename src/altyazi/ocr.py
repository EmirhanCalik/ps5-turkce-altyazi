"""OCR engines. RapidOCR is the real one; tests use a fake with the same shape."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import numpy as np

from altyazi.region import Rect


@dataclass(frozen=True)
class OcrLine:
    text: str
    score: float
    box: Rect  # in the coordinates of the image given to read()


class OcrEngine(Protocol):
    def read(self, image: np.ndarray) -> list[OcrLine]: ...


def sort_reading_order(lines: list[OcrLine]) -> list[OcrLine]:
    """Top-to-bottom, then left-to-right for boxes on the same row."""
    if not lines:
        return []
    heights = [ln.box[3] - ln.box[1] for ln in lines]
    row = max(1, int(np.median(heights) * 0.6))
    return sorted(lines, key=lambda ln: (ln.box[1] // row, ln.box[0]))


class RapidOcrEngine:
    """RapidOCR (PaddleOCR models on ONNX Runtime), CPU only."""

    def __init__(self, lang: str | None = "en", det_size: int = 736, model: str = "tiny"):
        if model not in ("tiny", "small"):
            raise ValueError(f"Unknown OCR model: {model!r} (tiny or small)")
        try:
            import rapidocr
            from rapidocr.utils.typings import ModelType
        except ImportError as exc:  # pragma: no cover - depends on install
            raise RuntimeError("RapidOCR is not installed. Run: uv sync --extra ocr") from exc
        # The default limit_type "min" scales the short side of the image up to
        # 736 px. A wide, short subtitle strip then becomes ~4000 px wide and
        # detection takes ~1 s. Limiting the long side instead is ~8x faster.
        base: dict[str, object] = {
            "Global.log_level": "warning",
            "Det.limit_type": "max",
            "Det.limit_side_len": det_size,
            # PP-OCRv6 tiny is ~5x faster than small and reads game subtitles as well.
            "Det.model_type": ModelType(model),
            "Rec.model_type": ModelType(model),
        }
        params = dict(base)
        if lang:
            params["Rec.lang_type"] = lang
        try:
            self._engine = rapidocr.RapidOCR(params=params)
        except Exception:
            # Older rapidocr builds may not know the language code; use defaults.
            self._engine = rapidocr.RapidOCR(params=base)

    def read(self, image: np.ndarray) -> list[OcrLine]:
        result = self._engine(image, use_cls=False)
        boxes = getattr(result, "boxes", None)
        if boxes is None or len(boxes) == 0:
            return []
        lines = []
        for box, text, score in zip(boxes, result.txts, result.scores, strict=False):
            pts = np.asarray(box)
            rect = (
                int(pts[:, 0].min()),
                int(pts[:, 1].min()),
                int(np.ceil(pts[:, 0].max())),
                int(np.ceil(pts[:, 1].max())),
            )
            lines.append(OcrLine(str(text), float(score), rect))
        return sort_reading_order(lines)
