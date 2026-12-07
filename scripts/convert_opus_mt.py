"""Download the OPUS-MT English->Turkish model and convert it for CTranslate2 (int8).

One-time setup for offline translation. Needs internet and ~2 GB of temporary
downloads (PyTorch + the model); the result is ~250 MB in models/.

    uv run --with transformers --with torch --with sentencepiece python scripts/convert_opus_mt.py
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

DEFAULT_MODEL = "Helsinki-NLP/opus-mt-tc-big-en-tr"
DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent / "models" / "opus-mt-en-tr-ct2"
TOKENIZER_FILES = ["source.spm", "target.spm"]


def _use_ascii_hf_cache() -> None:
    """sentencepiece cannot read the Hugging Face cache under a non-ASCII home folder."""
    if os.environ.get("HF_HOME"):
        return
    cache = Path.home() / ".cache" / "huggingface"
    if str(cache).isascii():
        return
    cache.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
    from altyazi.paths import native_path

    os.environ["HF_HOME"] = native_path(cache)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Hugging Face model id")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--quantization", default="int8")
    parser.add_argument("--force", action="store_true", help="overwrite an existing model")
    args = parser.parse_args(argv)

    if (args.output / "model.bin").is_file() and not args.force:
        print(f"Model already exists: {args.output} (use --force to rebuild)")
        return 0
    _use_ascii_hf_cache()  # before transformers / huggingface_hub read HF_HOME
    try:
        from ctranslate2.converters import TransformersConverter
    except ImportError:
        print("ctranslate2 is missing. Run: uv sync --extra offline", file=sys.stderr)
        return 1
    try:
        import sentencepiece  # noqa: F401
        import torch  # noqa: F401
        import transformers  # noqa: F401
    except ImportError:
        print(
            "Conversion needs transformers, torch and sentencepiece. Run:\n"
            "  uv run --with transformers --with torch --with sentencepiece "
            "python scripts/convert_opus_mt.py",
            file=sys.stderr,
        )
        return 1

    print(f"Converting {args.model} -> {args.output} ({args.quantization})")
    converter = TransformersConverter(args.model, copy_files=TOKENIZER_FILES)
    converter.convert(str(args.output), quantization=args.quantization, force=True)
    missing = [f for f in ["model.bin", *TOKENIZER_FILES] if not (args.output / f).is_file()]
    if missing:
        print(f"Conversion finished but files are missing: {missing}", file=sys.stderr)
        return 1
    print('Done. Test it with: uv run altyazi translate "Where is my sword?" --offline-only')
    return 0


if __name__ == "__main__":
    sys.exit(main())
