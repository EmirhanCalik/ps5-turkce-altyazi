"""Offline OPUS-MT (Marian) translation with CTranslate2 on the CPU.

Create the model folder once with scripts/convert_opus_mt.py.
"""

from __future__ import annotations

from pathlib import Path

from altyazi.paths import native_path
from altyazi.translate.base import TranslationError


class OpusMtTranslator:
    name = "offline"

    def __init__(self, model_dir: str | Path, threads: int = 4, beam_size: int = 2):
        model_dir = Path(model_dir)
        missing = [
            f for f in ("model.bin", "source.spm", "target.spm") if not (model_dir / f).is_file()
        ]
        if missing:
            raise FileNotFoundError(
                f"Offline model not found in {model_dir} (missing {', '.join(missing)}). "
                "Run: uv run python scripts/convert_opus_mt.py"
            )
        try:
            import ctranslate2
            import sentencepiece as spm
        except ImportError as exc:  # pragma: no cover - depends on install
            raise RuntimeError("Offline translation needs: uv sync --extra offline") from exc

        # CTranslate2 opens files with narrow-char APIs: give it an ASCII path.
        self._translator = ctranslate2.Translator(
            native_path(model_dir), device="cpu", compute_type="int8", intra_threads=threads
        )
        # Load tokenizers from bytes so non-ASCII folders work too.
        self._source = spm.SentencePieceProcessor(
            model_proto=(model_dir / "source.spm").read_bytes()
        )
        self._target = spm.SentencePieceProcessor(
            model_proto=(model_dir / "target.spm").read_bytes()
        )
        self._beam_size = beam_size

    def translate(self, text: str, context: list[str]) -> str:
        tokens = self._source.encode(text, out_type=str) + ["</s>"]
        try:
            results = self._translator.translate_batch(
                [tokens], beam_size=self._beam_size, max_decoding_length=256
            )
        except Exception as exc:
            raise TranslationError(f"offline: {exc}") from exc
        hypothesis = [t for t in results[0].hypotheses[0] if t not in ("</s>", "<pad>")]
        out = self._target.decode(hypothesis).strip()
        if not out:
            raise TranslationError("offline: empty output")
        return out
