from pathlib import Path

import cv2
import numpy as np
import pytest

from altyazi import cli
from altyazi.translate.chain import TranslatorChain
from fakes import HAS_RAPIDOCR, FakeTranslator


@pytest.fixture
def no_files(tmp_path: Path) -> list[str]:
    """Point --config/--env at files that do not exist, so the user's own are not read."""
    return ["--config", str(tmp_path / "none.toml"), "--env", str(tmp_path / "none.env")]


@pytest.fixture
def fake_chain(monkeypatch):
    chains = []

    def build_chain(settings, use_online=True, use_offline=True, cache=None):
        chain = TranslatorChain([FakeTranslator("fake")])
        chains.append((chain, use_online, use_offline))
        return chain

    monkeypatch.setattr("altyazi.translate.factory.build_chain", build_chain)
    return chains


def test_parser_run_options():
    args = cli.build_parser().parse_args(
        ["run", "--camera", "1", "--offline-only", "--monitor", "0", "--windowed"]
    )
    assert args.command == "run"
    assert args.camera == 1 and args.offline_only and not args.online_only
    assert args.monitor == 0 and args.windowed
    assert args.func is cli.cmd_run


def test_parser_rejects_conflicting_engines():
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["translate", "hi", "--offline-only", "--online-only"])


def test_parser_requires_a_command():
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args([])


def test_demo_video_command(tmp_path: Path, no_files, capsys):
    out = tmp_path / "demo.mp4"
    assert cli.main([*no_files, "demo-video", str(out)]) == 0
    assert out.is_file()
    cap = cv2.VideoCapture(str(out))
    assert cap.get(cv2.CAP_PROP_FRAME_COUNT) > 100
    cap.release()
    assert "altyazi run --video" in capsys.readouterr().out


def test_translate_command(no_files, fake_chain, capsys):
    assert cli.main([*no_files, "translate", "Stay close.", "--online-only"]) == 0
    out = capsys.readouterr().out
    assert "TR: Stay close." in out
    assert "[fake," in out
    assert fake_chain[0][1:] == (True, False)


def test_translate_without_translators_is_a_clean_error(no_files, tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)  # offline model path is relative: make sure it is missing
    assert cli.main([*no_files, "translate", "Hi", "--offline-only"]) == 2
    assert "No translator configured" in capsys.readouterr().err


def test_bad_config_is_a_clean_error(tmp_path: Path, capsys):
    cfg = tmp_path / "config.toml"
    cfg.write_text("nope = 1\n", encoding="utf-8")
    code = cli.main(["--config", str(cfg), "--env", str(tmp_path / "x.env"), "translate", "Hi"])
    assert code == 2
    assert "Unknown setting" in capsys.readouterr().err


def test_snapshot_from_video(tmp_path: Path, no_files, capsys):
    video = tmp_path / "demo.mp4"
    cli.main([*no_files, "demo-video", str(video)])
    out = tmp_path / "shots" / "snap.png"
    assert cli.main([*no_files, "snapshot", "--video", str(video), str(out)]) == 0
    image = cv2.imdecode(np.fromfile(out, np.uint8), cv2.IMREAD_COLOR)
    assert image is not None and image.shape == (720, 1280, 3)
    # The region rectangle is drawn in pure green.
    green = (image[:, :, 1] == 255) & (image[:, :, 0] == 0) & (image[:, :, 2] == 0)
    assert green.sum() > 1000


@pytest.mark.ocr
@pytest.mark.skipif(not HAS_RAPIDOCR, reason="rapidocr not installed")
def test_bench_reads_and_translates_demo_video(tmp_path: Path, no_files, fake_chain, capsys):
    from altyazi.synth import make_demo_video

    video = make_demo_video(
        tmp_path / "demo.mp4",
        ["Stay close to me.", "Where did you get that weapon?"],
        fps=10,
        seconds_per_line=1.0,
        gap_seconds=0.5,
    )
    assert cli.main([*no_files, "bench", str(video), "--online-only"]) == 0
    out = capsys.readouterr().out
    assert "TR: Stay close to me." in out
    assert "TR: Where did you get that weapon?" in out
    assert "OCR ort." in out
