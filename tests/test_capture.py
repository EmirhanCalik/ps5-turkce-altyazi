from pathlib import Path

import cv2
import pytest

from altyazi import capture
from altyazi.capture import CameraSource, VideoFileSource, fourcc_to_str, open_camera
from altyazi.probe import ProbeResult, list_cameras, measure, verdict
from altyazi.synth import make_demo_video
from fakes import FakeCap, FakeClock


def _factory(*caps):
    """Return a cv2.VideoCapture-like factory handing out the given caps in order."""
    queue = list(caps)
    made = []

    def factory(index, backend):
        cap = queue.pop(0) if queue else FakeCap()
        made.append(cap)
        return cap

    factory.made = made
    return factory


# --- fourcc and open_camera ---------------------------------------------------


def test_fourcc_to_str():
    assert fourcc_to_str(cv2.VideoWriter_fourcc(*"YUY2")) == "YUY2"
    assert fourcc_to_str(cv2.VideoWriter_fourcc(*"MJPG")) == "MJPG"
    assert fourcc_to_str(0) == "?"
    assert fourcc_to_str(-1) == "?"
    assert fourcc_to_str(0x01020304) == "?"


def test_auto_keeps_yuy2_when_it_really_delivers_60(monkeypatch):
    monkeypatch.setattr(capture, "measure_fps", lambda cap, frames=15: 59.0)
    factory = _factory(FakeCap())
    cap = open_camera(0, factory=factory)
    assert fourcc_to_str(cap.get(cv2.CAP_PROP_FOURCC)) == "YUY2"
    assert len(factory.made) == 1


def test_auto_falls_back_to_mjpg_when_yuy2_is_slow(monkeypatch):
    monkeypatch.setattr(capture, "measure_fps", lambda cap, frames=15: 10.0)
    first, second = FakeCap(), FakeCap()
    cap = open_camera(0, factory=_factory(first, second))
    assert cap is second
    assert first.released
    assert fourcc_to_str(cap.get(cv2.CAP_PROP_FOURCC)) == "MJPG"


def test_auto_falls_back_when_yuy2_cannot_do_1080p60(monkeypatch):
    monkeypatch.setattr(capture, "measure_fps", lambda cap, frames=15: pytest.fail("not needed"))
    supported = {"YUY2": (1920, 1080, 5.0), "MJPG": (1920, 1080, 60.0)}
    cap = open_camera(
        0, factory=_factory(FakeCap(supported=supported), FakeCap(supported=supported))
    )
    assert fourcc_to_str(cap.get(cv2.CAP_PROP_FOURCC)) == "MJPG"


def test_auto_returns_last_format_even_if_poor(monkeypatch):
    supported = {"YUY2": (1280, 720, 30.0), "MJPG": (1280, 720, 30.0)}
    cap = open_camera(
        0, factory=_factory(FakeCap(supported=supported), FakeCap(supported=supported))
    )
    assert fourcc_to_str(cap.get(cv2.CAP_PROP_FOURCC)) == "MJPG"


def test_explicit_format_is_used_without_measuring(monkeypatch):
    monkeypatch.setattr(capture, "measure_fps", lambda cap, frames=15: pytest.fail("not needed"))
    factory = _factory(FakeCap())
    cap = open_camera(0, pixel_format="yuy2", factory=factory)
    assert fourcc_to_str(cap.get(cv2.CAP_PROP_FOURCC)) == "YUY2"


def test_unopenable_device_raises():
    cap = FakeCap(opened=False)
    with pytest.raises(RuntimeError, match="could not be opened"):
        open_camera(3, factory=_factory(cap))
    assert cap.released


def test_measure_fps_counts_frames():
    assert capture.measure_fps(FakeCap(), frames=5, warmup=1) > 0
    assert capture.measure_fps(FakeCap(frames=3), frames=5, warmup=1) == 0.0


def test_camera_source_reads_frames():
    fake = FakeCap(frames=1)
    fake.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    source = CameraSource(fake)
    assert source.live is True
    assert (source.width, source.height, source.fps) == (1920, 1080, 60.0)
    assert source.pixel_format == "MJPG"
    assert source.read().shape == (1080, 1920, 3)
    assert source.read() is None
    source.close()
    assert fake.released


# --- video files --------------------------------------------------------------


@pytest.fixture(scope="module")
def demo_video(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("video") / "demo.mp4"
    return make_demo_video(
        path,
        ["Hello there.", "Run!"],
        width=320,
        height=180,
        fps=10,
        seconds_per_line=0.5,
        gap_seconds=0.2,
    )


def test_video_file_source_plays_all_frames(demo_video):
    source = VideoFileSource(demo_video, realtime=False)
    assert source.live is False
    assert (source.width, source.height) == (320, 180)
    assert source.fps == pytest.approx(10, abs=0.5)
    frames = 0
    while source.read() is not None:
        frames += 1
    source.close()
    assert frames == source.frame_count == 2 * (5 + 2)


def test_video_file_source_loops(demo_video):
    source = VideoFileSource(demo_video, realtime=False, loop=True)
    for _ in range(source.frame_count * 2 + 3):
        assert source.read() is not None
    source.close()


def test_video_file_source_realtime_paces_frames(demo_video):
    import time

    source = VideoFileSource(demo_video, realtime=True)
    start = time.perf_counter()
    for _ in range(4):
        source.read()
    source.close()
    assert time.perf_counter() - start >= 0.25  # 3 intervals of 0.1 s


def test_video_file_source_missing(tmp_path):
    with pytest.raises(FileNotFoundError):
        VideoFileSource(tmp_path / "nope.mp4")


# --- probe --------------------------------------------------------------------


def test_probe_measure_reports_format_and_fps():
    clock = FakeClock(start=0.0, step=0.01)  # every clock read moves 10 ms: ~100 reads/s
    result = measure(0, "YUY2", seconds=1.0, factory=_factory(FakeCap()), clock=clock)
    assert result.opened
    assert result.actual_format == "YUY2"
    assert result.full_hd
    assert result.reported_fps == 60.0
    assert 90 <= result.measured_fps <= 101
    assert result.frames > 0


def test_probe_measure_unopened_device():
    result = measure(0, "MJPG", factory=_factory(FakeCap(opened=False)))
    assert result == ProbeResult("MJPG", "?", 0, 0, 0.0, 0.0, 0, False)


def test_probe_measure_stops_when_frames_stop():
    cap = FakeCap(frames=5 + 3)  # 5 warm-up reads, then 3 frames
    result = measure(0, "YUY2", seconds=10, factory=_factory(cap), clock=FakeClock(0.0, 0.01))
    assert result.frames == 3
    assert cap.released


def _r(fmt, fps, w=1920, h=1080, frames=100, opened=True):
    return ProbeResult(fmt, fmt, w, h, 60.0, fps, frames, opened)


@pytest.mark.parametrize(
    ("results", "start"),
    [
        ([_r("YUY2", 59), _r("MJPG", 60)], "Mükemmel"),
        ([_r("YUY2", 10), _r("MJPG", 58)], "Kullanılabilir"),
        ([_r("YUY2", 10), _r("MJPG", 25)], "Zayıf"),
        ([_r("YUY2", 60, 1280, 720), _r("MJPG", 60, 1280, 720)], "Zayıf"),
        ([_r("YUY2", 0, frames=0), _r("MJPG", 0, opened=False)], "Kart görüntü vermedi"),
    ],
)
def test_verdict(results, start):
    assert verdict(results).startswith(start)


def test_verdict_mentions_slow_yuy2():
    assert "~10 fps" in verdict([_r("YUY2", 10), _r("MJPG", 58)])


def test_list_cameras():
    caps = [FakeCap(), FakeCap(opened=False), FakeCap(frames=0), FakeCap()]
    found = list_cameras(max_index=4, factory=_factory(*caps))
    assert found == [0, 3]
    assert all(c.released for c in caps)
