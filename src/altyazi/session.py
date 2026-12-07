"""One live translation session at a time, driven by the desktop app.

The session runs in its own thread: it builds the pipeline, opens the source
(capture card, video file or demo video), opens the full-screen TV window and
runs LiveRunner until stopped. The UI polls status() and preview_jpeg().
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np

from altyazi.config import Settings
from altyazi.pipeline import SubtitleProcessor, SubtitleState
from altyazi.runner import LiveRunner
from altyazi.translate.chain import TranslationResult

log = logging.getLogger(__name__)

HISTORY_SIZE = 500


@dataclass(frozen=True)
class HistoryEntry:
    t: float  # seconds since the session started
    wall: float  # unix time
    english: str
    turkish: str
    provider: str
    ms: float
    cached: bool


class History:
    def __init__(self, size: int = HISTORY_SIZE):
        self._items: deque[HistoryEntry] = deque(maxlen=size)
        self._lock = threading.Lock()

    def add(self, entry: HistoryEntry) -> None:
        with self._lock:
            self._items.append(entry)

    def items(self) -> list[HistoryEntry]:
        with self._lock:
            return list(self._items)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def to_srt(self, min_duration: float = 1.5, max_duration: float = 6.0) -> str:
        items = self.items()
        blocks = []
        for i, item in enumerate(items):
            nxt = items[i + 1].t if i + 1 < len(items) else float("inf")
            end = min(max(nxt - 0.05, item.t + min_duration), item.t + max_duration)
            blocks.append(f"{i + 1}\n{_srt_time(item.t)} --> {_srt_time(end)}\n{item.turkish}\n")
        return "\n".join(blocks)

    def to_text(self) -> str:
        return "\n".join(f"{item.english}\n{item.turkish}\n" for item in self.items())


def _srt_time(seconds: float) -> str:
    ms = int(round(max(seconds, 0) * 1000))
    h, rest = divmod(ms, 3_600_000)
    m, rest = divmod(rest, 60_000)
    s, ms = divmod(rest, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


# Factories are injectable so tests can run a session without a card or window.
ProcessorFactory = Callable[[Settings], SubtitleProcessor]
SourceFactory = Callable[[Settings, dict], object]
WindowFactory = Callable[[Settings], object]


def default_processor(settings: Settings) -> SubtitleProcessor:
    from altyazi.ocr import RapidOcrEngine
    from altyazi.overlay import OverlayRenderer
    from altyazi.region import Region
    from altyazi.translate.factory import build_chain

    chain = build_chain(settings)
    return SubtitleProcessor(
        Region.from_tuple(settings.region),
        RapidOcrEngine(det_size=settings.ocr_det_size, model=settings.ocr_model),
        chain,
        OverlayRenderer.from_settings(settings),
        min_score=settings.min_ocr_score,
        text_threshold=settings.text_threshold,
        context_size=settings.context_lines,
        min_show_s=settings.min_show_ms / 1000,
    )


def default_source(settings: Settings, source: dict):
    from altyazi.capture import CameraSource, VideoFileSource, open_camera

    kind = source.get("kind", "camera")
    if kind == "video":
        return VideoFileSource(source["path"], realtime=True, loop=bool(source.get("loop", True)))
    if kind == "demo":
        from altyazi.store import data_dir
        from altyazi.synth import make_demo_video

        path = data_dir() / "demo.mp4"
        if not path.is_file():
            make_demo_video(path)
        return VideoFileSource(path, realtime=True, loop=True)
    index = source.get("index")
    index = settings.camera_index if index is None else int(index)
    cap = open_camera(index, settings.width, settings.height, settings.fps, settings.pixel_format)
    return CameraSource(cap)


def default_window(settings: Settings):
    from altyazi.display import OutputWindow

    return OutputWindow(monitor=settings.monitor, fullscreen=settings.fullscreen)


class LiveSession:
    def __init__(
        self,
        settings_provider: Callable[[], Settings],
        processor_factory: ProcessorFactory = default_processor,
        source_factory: SourceFactory = default_source,
        window_factory: WindowFactory | None = default_window,
    ):
        self._settings_provider = settings_provider
        self._processor_factory = processor_factory
        self._source_factory = source_factory
        self._window_factory = window_factory
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self.runner: LiveRunner | None = None
        self.processor: SubtitleProcessor | None = None
        self.state = "idle"  # idle | starting | running | error
        self.error: str | None = None
        self.source_label = ""
        self.translators: list[str] = []
        self.history = History()
        self._started_wall: float | None = None
        self._preview: tuple[float, bytes] | None = None

    # --- control -------------------------------------------------------------

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, source: dict) -> None:
        with self._lock:
            if self.running:
                raise RuntimeError("A session is already running")
            self.state, self.error = "starting", None
            self.runner = None
            self._preview = None
            self.source_label = _describe(source)
            self._thread = threading.Thread(
                target=self._run, args=(dict(source),), name="session", daemon=True
            )
            self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        thread = self._thread
        runner = self.runner
        if runner is not None:
            runner.stop()
        if thread is not None:
            thread.join(timeout)

    def toggle_overlay(self) -> bool:
        runner = self.runner
        if runner is None:
            return True
        runner.overlay_enabled = not runner.overlay_enabled
        return runner.overlay_enabled

    def _run(self, source: dict) -> None:
        window = None
        src = None
        try:
            settings = self._settings_provider()
            processor = self._processor_factory(settings)
            processor.on_translation = self._record
            self.processor = processor
            self.translators = list(processor.chain.names)
            src = self._source_factory(settings, source)
            show = None
            if self._window_factory is not None:
                window = self._window_factory(settings)
                show = window.show
            runner = LiveRunner(
                src, processor, show=show, ocr_interval_s=settings.ocr_interval_ms / 1000
            )
            self.runner = runner
            src = None  # the runner closes it from now on
            self._started_wall = time.time()
            self.state = "running"
            runner.run()
            self.state = "idle"
        except Exception as exc:  # shown in the UI instead of crashing the app
            log.exception("Session failed")
            self.state, self.error = "error", _friendly(exc)
        finally:
            if src is not None:
                try:
                    src.close()
                except Exception:
                    log.exception("closing source failed")
            if window is not None:
                try:
                    window.close()
                except Exception:
                    log.exception("closing window failed")

    def _record(self, state: SubtitleState, result: TranslationResult) -> None:
        start = self.runner.started_at if self.runner and self.runner.started_at else None
        t = time.perf_counter() - start if start else 0.0
        self.history.add(
            HistoryEntry(
                t,
                time.time(),
                state.english,
                state.turkish,
                result.provider,
                result.elapsed_s * 1000,
                result.cached,
            )
        )

    # --- status --------------------------------------------------------------

    def status(self) -> dict[str, object]:
        runner, processor = self.runner, self.processor
        data: dict[str, object] = {
            "state": self.state if not (self.state == "running" and not self.running) else "idle",
            "error": self.error,
            "source": self.source_label,
            "translators": self.translators,
            "overlay_enabled": runner.overlay_enabled if runner else True,
            "current": None,
            "stats": None,
            "last_error": processor.last_error if processor else None,
        }
        if runner is not None and runner.started_at is not None:
            elapsed = max(time.perf_counter() - runner.started_at, 1e-6)
            times = processor.times if processor else None
            data["stats"] = {
                "uptime_s": round(elapsed, 1),
                "fps_in": round(runner.captured / elapsed, 1),
                "fps_out": round(runner.displayed / elapsed, 1),
                "ocr_ms": round(times.average("ocr")) if times else 0,
                "translate_ms": round(times.average("translate")) if times else 0,
                "translations": times.translations if times else 0,
            }
            state = runner.state
            if state is not None:
                data["current"] = {
                    "english": state.english,
                    "turkish": state.turkish,
                    "provider": state.provider,
                }
        return data

    def preview_jpeg(self, max_width: int = 960, min_interval: float = 0.15) -> bytes | None:
        """Newest output frame as JPEG, re-encoded at most every min_interval seconds."""
        runner = self.runner
        if runner is None or runner.last_output is None:
            return None
        now = time.perf_counter()
        if self._preview is not None and now - self._preview[0] < min_interval:
            return self._preview[1]
        data = encode_jpeg(runner.last_output, max_width)
        self._preview = (now, data)
        return data

    def latest_frame(self) -> np.ndarray | None:
        runner = self.runner
        return runner.latest_frame() if runner is not None and self.running else None

    def history_dicts(self) -> list[dict[str, object]]:
        return [asdict(item) for item in self.history.items()]


def encode_jpeg(frame: np.ndarray, max_width: int = 960, quality: int = 80) -> bytes:
    h, w = frame.shape[:2]
    if w > max_width:
        frame = cv2.resize(frame, (max_width, int(h * max_width / w)), interpolation=cv2.INTER_AREA)
    ok, data = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise RuntimeError("JPEG encoding failed")
    return data.tobytes()


def _describe(source: dict) -> str:
    kind = source.get("kind", "camera")
    if kind == "video":
        return f"video: {Path(str(source.get('path', ''))).name}"
    if kind == "demo":
        return "demo"
    index = source.get("index")
    return f"camera {index}" if index is not None else "camera"


def _friendly(exc: Exception) -> str:
    text = str(exc) or exc.__class__.__name__
    if "No translator configured" in text:
        return "no_translator"
    if "could not be opened" in text:
        return "camera_open_failed"
    if "RapidOCR is not installed" in text:
        return "ocr_missing"
    return text
