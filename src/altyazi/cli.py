"""Command line entry point: `altyazi <command>`."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

from altyazi.config import Settings, load_settings


def _settings(args: argparse.Namespace) -> Settings:
    return load_settings(Path(args.config), Path(args.env))


def _make_processor(settings: Settings, args: argparse.Namespace):
    from altyazi.ocr import RapidOcrEngine
    from altyazi.overlay import OverlayRenderer
    from altyazi.pipeline import SubtitleProcessor
    from altyazi.region import Region
    from altyazi.translate.factory import build_chain

    chain = build_chain(
        settings,
        use_online=not getattr(args, "offline_only", False),
        use_offline=not getattr(args, "online_only", False),
    )
    logging.info("Translators: %s", ", ".join(chain.names))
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


def _open_source(settings: Settings, args: argparse.Namespace):
    from altyazi.capture import CameraSource, VideoFileSource, open_camera

    if args.video:
        return VideoFileSource(args.video, realtime=True, loop=args.loop)
    index = settings.camera_index if args.camera is None else args.camera
    cap = open_camera(index, settings.width, settings.height, settings.fps, settings.pixel_format)
    source = CameraSource(cap)
    logging.info(
        "Capture card %d: %dx%d %s @ %.0f fps",
        index,
        source.width,
        source.height,
        source.pixel_format,
        source.fps,
    )
    return source


def cmd_run(args: argparse.Namespace) -> int:
    from altyazi.display import OutputWindow
    from altyazi.runner import LiveRunner

    settings = _settings(args)
    processor = _make_processor(settings, args)
    source = _open_source(settings, args)
    window = OutputWindow(
        monitor=settings.monitor if args.monitor is None else args.monitor,
        fullscreen=settings.fullscreen and not args.windowed,
    )
    print("Çalışıyor. Çıkış: q veya Esc. Türkçe bandı aç/kapat: boşluk tuşu.")
    runner = LiveRunner(
        source, processor, show=window.show, ocr_interval_s=settings.ocr_interval_ms / 1000
    )
    try:
        runner.run()
    finally:
        window.close()
    return 0


def cmd_probe(args: argparse.Namespace) -> int:
    from altyazi.probe import list_cameras, measure, verdict

    settings = _settings(args)
    if args.camera is None:
        cameras = list_cameras()
        if not cameras:
            print("Hiç kamera/capture kart bulunamadı. Kart takılı mı?")
            return 1
        print(f"Bulunan cihazlar: {cameras}")
        index = cameras[-1] if len(cameras) > 1 else cameras[0]
        print(f"Test edilen cihaz: {index} (başka biri için: altyazi probe --camera N)")
    else:
        index = args.camera
    results = []
    for fmt in ("YUY2", "MJPG"):
        print(f"{fmt} deneniyor ({args.seconds:.0f} sn)...")
        r = measure(index, fmt, args.seconds, settings.width, settings.height, settings.fps)
        results.append(r)
        if r.opened:
            print(
                f"  istenen {r.requested} -> gelen {r.actual_format} {r.width}x{r.height}, "
                f"bildirilen {r.reported_fps:.0f} fps, ölçülen {r.measured_fps:.1f} fps"
            )
        else:
            print("  açılamadı")
    print()
    print(verdict(results))
    return 0


def cmd_cameras(args: argparse.Namespace) -> int:
    from altyazi.probe import list_cameras

    cameras = list_cameras()
    print(f"Bulunan cihazlar: {cameras}" if cameras else "Hiç cihaz bulunamadı.")
    return 0 if cameras else 1


def cmd_snapshot(args: argparse.Namespace) -> int:
    import cv2

    from altyazi.region import Region

    settings = _settings(args)
    source = _open_source(settings, args)
    try:
        frame = None
        for _ in range(10):  # skip the first frames while the card settles
            frame = source.read()
    finally:
        source.close()
    if frame is None:
        print("Kare alınamadı.")
        return 1
    x0, y0, x1, y1 = Region.from_tuple(settings.region).to_pixels(frame.shape[1], frame.shape[0])
    cv2.rectangle(frame, (x0, y0), (x1, y1), (0, 255, 0), 3)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    # cv2.imwrite cannot handle non-ASCII Windows paths (e.g. "Çalık"): encode in memory.
    ok, data = cv2.imencode(out.suffix or ".png", frame)
    if not ok:
        print(f"Kaydedilemedi: {out}")
        return 1
    out.write_bytes(data.tobytes())
    print(f"Kaydedildi: {out}  (yeşil kutu = altyazı bölgesi, config.toml 'region')")
    return 0


def cmd_translate(args: argparse.Namespace) -> int:
    from altyazi.translate.chain import AllProvidersFailed
    from altyazi.translate.factory import build_chain

    settings = _settings(args)
    chain = build_chain(
        settings, use_online=not args.offline_only, use_offline=not args.online_only
    )
    print(f"Çeviriciler (sırayla): {', '.join(chain.names)}")
    try:
        result = chain.translate(args.text, [])
    except AllProvidersFailed as exc:
        print(f"Çeviri başarısız: {exc}")
        return 1
    source = "önbellek" if result.cached else result.provider
    print(f"[{source}, {result.elapsed_s * 1000:.0f} ms] {result.text}")
    return 0


def cmd_demo_video(args: argparse.Namespace) -> int:
    from altyazi.synth import make_demo_video

    path = make_demo_video(args.output)
    print(f"Demo video yazıldı: {path}")
    print(f"Denemek için: altyazi run --video {path} --windowed")
    return 0


def cmd_bench(args: argparse.Namespace) -> int:
    """Process a video as fast as possible and report what was read and translated."""
    from altyazi.capture import VideoFileSource

    settings = _settings(args)
    processor = _make_processor(settings, args)
    source = VideoFileSource(args.video, realtime=False)
    step = max(1, round(source.fps * settings.ocr_interval_ms / 1000))
    seen: list[tuple[str, str, str]] = []
    index = 0
    start = time.perf_counter()
    while True:
        frame = source.read()
        if frame is None:
            break
        if index % step == 0:
            state = processor.process(frame)
            if state and (not seen or seen[-1][0] != state.english):
                seen.append((state.english, state.turkish, state.provider))
        index += 1
    source.close()
    elapsed = time.perf_counter() - start
    for en, tr, provider in seen:
        print(f"[{provider}] {en}\n    -> {tr}")
    t = processor.times
    print(
        f"\n{index} kare, {elapsed:.1f} sn | OCR ort. {t.average('ocr'):.0f} ms "
        f"({t.ocr_runs} kez) | çeviri ort. {t.average('translate'):.0f} ms "
        f"({t.translations} kez) | maske ort. {t.average('mask'):.1f} ms"
    )
    return 0


def cmd_app(args: argparse.Namespace) -> int:
    from altyazi.app import main as app_main

    argv = []
    if args.browser:
        argv.append("--browser")
    if args.dev:
        argv.append("--dev")
    return app_main(argv)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="altyazi", description="PS5 anlık Türkçe altyazı")
    parser.add_argument("--config", default="config.toml", help="ayar dosyası")
    parser.add_argument("--env", default=".env", help="API anahtarları dosyası")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_source(p: argparse.ArgumentParser) -> None:
        p.add_argument("--camera", type=int, help="capture kart numarası")
        p.add_argument("--video", help="kart yerine video dosyası kullan")
        p.add_argument("--loop", action="store_true", help="videoyu başa sar")

    def add_engines(p: argparse.ArgumentParser) -> None:
        group = p.add_mutually_exclusive_group()
        group.add_argument("--offline-only", action="store_true", help="sadece internetsiz")
        group.add_argument("--online-only", action="store_true", help="sadece API'ler")

    p = sub.add_parser("run", help="canlı çeviri (TV'de tam ekran)")
    add_source(p)
    add_engines(p)
    p.add_argument("--monitor", type=int, help="ekran numarası (-1 = son ekran)")
    p.add_argument("--windowed", action="store_true", help="tam ekran yerine pencere")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("app", help="masaüstü uygulamasını aç (arayüz)")
    p.add_argument("--browser", action="store_true", help="arayüzü tarayıcıda aç")
    p.add_argument("--dev", action="store_true", help="geliştirme: sabit port 8765, pencere yok")
    p.set_defaults(func=cmd_app)

    p = sub.add_parser("probe", help="capture kartı test et (format + fps)")
    p.add_argument("--camera", type=int)
    p.add_argument("--seconds", type=float, default=3.0)
    p.set_defaults(func=cmd_probe)

    p = sub.add_parser("cameras", help="takılı cihazları listele")
    p.set_defaults(func=cmd_cameras)

    p = sub.add_parser("snapshot", help="tek kare kaydet, altyazı bölgesini göster")
    add_source(p)
    p.add_argument("output", nargs="?", default="captures/snapshot.png")
    p.set_defaults(func=cmd_snapshot)

    p = sub.add_parser("translate", help="tek cümle çevir (API anahtarlarını dene)")
    p.add_argument("text")
    add_engines(p)
    p.set_defaults(func=cmd_translate)

    p = sub.add_parser("demo-video", help="altyazılı deneme videosu üret")
    p.add_argument("output", nargs="?", default="captures/demo.mp4")
    p.set_defaults(func=cmd_demo_video)

    p = sub.add_parser("bench", help="video üzerinde hız ve doğruluk ölçümü")
    p.add_argument("video")
    add_engines(p)
    p.set_defaults(func=cmd_bench)
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    try:
        return args.func(args)
    except (RuntimeError, FileNotFoundError, ValueError) as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
