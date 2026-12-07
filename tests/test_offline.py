import sys
import types
from pathlib import Path

import pytest

from altyazi.config import Settings
from altyazi.translate.base import TranslationError
from altyazi.translate.offline import OpusMtTranslator

REAL_MODEL = Path(Settings().offline_model_dir)


def _model_dir(tmp_path: Path) -> Path:
    for name in ("model.bin", "source.spm", "target.spm"):
        (tmp_path / name).write_bytes(b"x")
    return tmp_path


class _FakeSpm:
    def __init__(self, model_proto: bytes):
        self.model_proto = model_proto

    def encode(self, text, out_type=str):
        return [f"▁{w}" for w in text.split()]

    def decode(self, pieces):
        return " ".join(p.lstrip("▁") for p in pieces)


class _FakeCt2Translator:
    instances: list["_FakeCt2Translator"] = []

    def __init__(self, path, device, compute_type, intra_threads):
        self.kwargs = dict(
            path=path, device=device, compute_type=compute_type, threads=intra_threads
        )
        self.batches = []
        self.output = ["▁Merhaba", "▁dünya", "</s>"]
        self.fail = False
        _FakeCt2Translator.instances.append(self)

    def translate_batch(self, batch, beam_size, max_decoding_length):
        if self.fail:
            raise RuntimeError("bad input")
        self.batches.append((batch, beam_size))
        return [types.SimpleNamespace(hypotheses=[list(self.output)])]


@pytest.fixture
def fake_backends(monkeypatch):
    _FakeCt2Translator.instances.clear()
    monkeypatch.setitem(
        sys.modules, "ctranslate2", types.SimpleNamespace(Translator=_FakeCt2Translator)
    )
    monkeypatch.setitem(
        sys.modules, "sentencepiece", types.SimpleNamespace(SentencePieceProcessor=_FakeSpm)
    )
    return _FakeCt2Translator.instances


def test_missing_model_files_are_listed(tmp_path: Path):
    (tmp_path / "model.bin").write_bytes(b"x")
    with pytest.raises(FileNotFoundError) as info:
        OpusMtTranslator(tmp_path)
    message = str(info.value)
    assert "source.spm" in message and "target.spm" in message
    assert "model.bin" not in message.split("missing")[1]
    assert "convert_opus_mt.py" in message


def test_translate_feeds_tokens_with_end_marker(tmp_path: Path, fake_backends):
    t = OpusMtTranslator(_model_dir(tmp_path), threads=2, beam_size=3)
    assert t.name == "offline"
    assert t.translate("Hello world", ["ignored context"]) == "Merhaba dünya"
    backend = fake_backends[0]
    assert backend.kwargs["compute_type"] == "int8"
    assert backend.kwargs["threads"] == 2
    batch, beam = backend.batches[0]
    assert batch == [["▁Hello", "▁world", "</s>"]]
    assert beam == 3


def test_translate_errors(tmp_path: Path, fake_backends):
    t = OpusMtTranslator(_model_dir(tmp_path))
    backend = fake_backends[0]
    backend.output = ["</s>", "<pad>"]
    with pytest.raises(TranslationError, match="empty"):
        t.translate("Hello", [])
    backend.fail = True
    with pytest.raises(TranslationError, match="bad input"):
        t.translate("Hello", [])


@pytest.mark.skipif(not (REAL_MODEL / "model.bin").is_file(), reason="offline model not converted")
def test_real_model_translates():
    t = OpusMtTranslator(REAL_MODEL)
    out = t.translate("Where is my sword?", [])
    assert out
    assert any(ch in out.lower() for ch in "ıçşğüö") or "kılıç" in out.lower()


def test_native_path_keeps_ascii_paths():
    from altyazi.paths import native_path

    assert native_path("models/opus-mt") == "models/opus-mt"


@pytest.mark.skipif(sys.platform != "win32", reason="8.3 short names are Windows only")
def test_native_path_gives_ascii_for_non_ascii_folder(tmp_path: Path):
    from altyazi.paths import native_path, short_path

    folder = tmp_path / "Çalık Türkçe"
    folder.mkdir()
    result = native_path(folder)
    if short_path(folder) and short_path(folder).isascii():
        assert result.isascii()
        assert Path(result).resolve() == folder.resolve()
    else:  # 8.3 names disabled on this volume
        assert result == str(folder.resolve())
