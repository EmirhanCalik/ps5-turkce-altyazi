"""Compare translation providers on one subtitled clip, as the TV would show it live.

    uv run python scripts/compare_providers.py clip.mp4 --srt clip.srt --out out/

For every provider (default: gemini, groq, nvidia) the clip is replayed on a
virtual clock (see altyazi.replay): OCR and the real API call are timed, and
the Turkish band appears in the output video that much later. A corner label
shows the provider and how late each line came. Also writes a 2x2 grid video
(original + three providers) and report.md with every line and its delay.
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from altyazi.capture import VideoFileSource
from altyazi.config import load_settings
from altyazi.ocr import RapidOcrEngine
from altyazi.overlay import OverlayRenderer, _load_font, find_font
from altyazi.pipeline import SubtitleProcessor
from altyazi.region import Region
from altyazi.replay import Event, Timeline, delays, load_cues, schedule
from altyazi.translate.cache import TranslationCache
from altyazi.translate.factory import build_chain

TITLES = {"gemini": "Gemini", "groq": "Groq", "nvidia": "NVIDIA", "openrouter": "OpenRouter"}


def frames_of(path: Path):
    source = VideoFileSource(path, realtime=False)
    try:
        while (frame := source.read()) is not None:
            yield frame
    finally:
        source.close()


def make_processor(settings) -> SubtitleProcessor:
    # In-memory cache: every provider starts cold, like a first playthrough.
    chain = build_chain(settings, use_online=True, use_offline=False, cache=TranslationCache())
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


def warm_up(processor: SubtitleProcessor, size: tuple[int, int]) -> None:
    """Load the OCR model and open the HTTPS connection before the clip starts."""
    w, h = size
    processor.ocr.read(np.zeros((h // 4, w // 2, 3), np.uint8))
    processor.chain.translate("Hello there.", [])


class Hud:
    """Corner label: provider, model and the delay of the latest line."""

    def __init__(self, title: str, model: str):
        self.title = title
        self.model = model
        path = find_font()
        self.big = _load_font(path, 34)
        self.small = _load_font(path, 24)
        self._cache: dict[str, np.ndarray] = {}

    def image(self, line: str) -> np.ndarray:
        if line not in self._cache:
            width = 48 + int(max(self.big.getlength(self.title), self.small.getlength(line), 512))
            img = Image.new("RGB", (width, 112), (16, 18, 24))
            draw = ImageDraw.Draw(img)
            draw.rectangle((0, 0, 7, 111), fill=(255, 214, 10))
            draw.text((24, 12), self.title, font=self.big, fill=(255, 255, 255))
            draw.text((24, 62), line, font=self.small, fill=(200, 205, 215))
            self._cache[line] = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
        return self._cache[line]


def ffmpeg_writer(out: Path, size: tuple[int, int], fps: float, audio_from: Path):
    w, h = size
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", f"{fps}", "-i", "-",
        "-i", str(audio_from), "-map", "0:v", "-map", "1:a?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-shortest", str(out),
    ]  # fmt: skip
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def render(video: Path, out: Path, events: list[Event], line_delay: dict[int, float], hud: Hud):
    source = VideoFileSource(video, realtime=False)
    fps, size = source.fps, (source.width, source.height)
    timeline = Timeline(events)
    writer = ffmpeg_writer(out, size, fps, video)
    label = "Bekleniyor..."
    index = 0
    while (frame := source.read()) is not None:
        event = timeline.at(index / fps)
        if event is not None and event.state is not None:
            OverlayRenderer.apply(frame, event.state.band)
            if event.frame_index in line_delay:
                label = f"Son satır {line_delay[event.frame_index]:.1f} sn gecikmeli"
        patch = hud.image(label)
        ph, pw = patch.shape[:2]
        frame[24 : 24 + ph, 24 : 24 + pw] = patch
        writer.stdin.write(frame.tobytes())
        index += 1
    source.close()
    writer.stdin.close()
    if writer.wait() != 0:
        raise SystemExit(f"ffmpeg failed for {out}")


def grid(video: Path, outputs: list[tuple[str, Path]], out: Path) -> None:
    """2x2 grid at the source size: original top left, providers after."""
    sources = [VideoFileSource(video, realtime=False)] + [
        VideoFileSource(p, realtime=False) for _, p in outputs
    ]
    w, h = sources[0].width, sources[0].height
    cw, ch = w // 2, h // 2
    font = _load_font(find_font(), 30)
    tag = Image.new("RGB", (300, 52), (16, 18, 24))
    ImageDraw.Draw(tag).text((16, 8), "Orijinal", font=font, fill=(255, 255, 255))
    tag_img = cv2.cvtColor(np.asarray(tag), cv2.COLOR_RGB2BGR)
    writer = ffmpeg_writer(out, (w, h), sources[0].fps, video)
    while True:
        frames = [s.read() for s in sources]
        if any(f is None for f in frames):
            break
        canvas = np.zeros((h, w, 3), np.uint8)
        for i, f in enumerate(frames[:4]):
            cell = cv2.resize(f, (cw, ch), interpolation=cv2.INTER_AREA)
            if i == 0:
                cell[12 : 12 + 52, 12 : 12 + 300] = tag_img
            y, x = divmod(i, 2)
            canvas[y * ch : (y + 1) * ch, x * cw : (x + 1) * cw] = cell
        writer.stdin.write(canvas.tobytes())
    for s in sources:
        s.close()
    writer.stdin.close()
    writer.wait()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("video", type=Path)
    parser.add_argument("--srt", type=Path, help="English cues, used to measure delays")
    parser.add_argument("--out", type=Path, default=Path("captures/compare"))
    parser.add_argument("--providers", nargs="+", default=["gemini", "groq", "nvidia"])
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--env", type=Path, default=Path(".env"))
    parser.add_argument("--no-grid", action="store_true")
    parser.add_argument(
        "--pack", type=Path, help="game pack (.pack.json.gz) asked before the provider"
    )
    args = parser.parse_args()

    base = load_settings(args.config, args.env)
    base.pack_path = str(args.pack) if args.pack else ""
    suffix = "_paket" if args.pack else ""
    cues = load_cues(args.srt) if args.srt else []
    args.out.mkdir(parents=True, exist_ok=True)
    probe = VideoFileSource(args.video, realtime=False)
    fps, size = probe.fps, (probe.width, probe.height)
    probe.close()

    report: dict[str, dict] = {}
    outputs: list[tuple[str, Path]] = []
    for name in args.providers:
        configs = [p for p in base.providers if p.name == name]
        if not configs:
            print(f"{name}: no API key, skipped", flush=True)
            continue
        base.providers, all_providers = configs, base.providers
        processor = make_processor(base)
        base.providers = all_providers
        warm_up(processor, size)
        print(f"{name}: replaying ({configs[0].model})", flush=True)
        events = schedule(
            frames_of(args.video),
            fps,
            processor.process,
            base.ocr_interval_ms / 1000,
            ocr_runs=lambda p=processor: p.times.ocr_runs,
        )
        measured = delays(events, cues) if cues else []
        line_delay = {e.frame_index: d for e, d in measured}
        title = f"{TITLES.get(name, name)} ({configs[0].model.split('/')[-1]})"
        if args.pack:
            title += " + oyun paketi"
        out = args.out / f"{name}{suffix}.mp4"
        render(args.video, out, events, line_delay, Hud(title, configs[0].model))
        outputs.append((name, out))
        values = [d for _, d in measured]
        from_pack = [
            e
            for e in events
            if e.new_translation and e.state and e.state.provider.startswith("paket:")
        ]
        report[name] = {
            "pack_lines": len(from_pack),
            "model": configs[0].model,
            "lines": [
                {
                    "at": round(e.frame_time, 2),
                    "english": e.state.english,
                    "turkish": e.state.turkish,
                    "provider": e.state.provider,
                    "work_s": round(e.work_s, 2),
                    "delay_s": round(line_delay[e.frame_index], 2)
                    if e.frame_index in line_delay
                    else None,
                }
                for e in events
                if e.new_translation and e.state is not None
            ],
            "translate_ms_avg": round(processor.times.average("translate")),
            "ocr_ms_avg": round(processor.times.average("ocr")),
            "delay_avg_s": round(statistics.mean(values), 2) if values else None,
            "delay_median_s": round(statistics.median(values), 2) if values else None,
            "delay_max_s": round(max(values), 2) if values else None,
            "lines_measured": len(values),
            "cues": len(cues),
        }
        r = report[name]
        print(
            f"{name}: avg {r['delay_avg_s']} s, median {r['delay_median_s']} s, "
            f"max {r['delay_max_s']} s, {r['lines_measured']}/{r['cues']} lines -> {out}",
            flush=True,
        )

    (args.out / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if len(outputs) >= 2 and not args.no_grid:
        grid(args.video, outputs[:3], args.out / "hepsi_yan_yana.mp4")
        print(f"grid -> {args.out / 'hepsi_yan_yana.mp4'}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
