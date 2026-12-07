"""Desktop app: local API server + the UI in a native window (WebView2).

The UI window stays on the laptop screen; the translated picture goes full
screen to the TV through the OpenCV output window of the live session.
"""

from __future__ import annotations

import argparse
import logging
import logging.handlers
import secrets
import socket
import sys
import threading
import time
from pathlib import Path

from altyazi.store import AppStore, app_base_dir, data_dir

log = logging.getLogger(__name__)

WINDOW_TITLE = "PS5 Türkçe Altyazı"
DEV_PORT = 8765
DEV_TOKEN = "dev"  # matches web/.env.development; dev mode only binds to 127.0.0.1


def web_dist_dir() -> Path | None:
    """Built frontend: inside the package (installed) or web/dist (development)."""
    for candidate in (
        Path(__file__).resolve().parent / "web_dist",
        app_base_dir() / "altyazi" / "web_dist",
        app_base_dir() / "web" / "dist",
    ):
        if (candidate / "index.html").is_file():
            return candidate
    return None


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def setup_logging(home: Path) -> None:
    home.mkdir(parents=True, exist_ok=True)
    (home / "logs").mkdir(exist_ok=True)
    handlers: list[logging.Handler] = [
        logging.handlers.RotatingFileHandler(
            home / "logs" / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
    ]
    if sys.stderr is not None:  # windowed (no console) builds have no stderr
        handlers.append(logging.StreamHandler())
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )


def first_run_import(store: AppStore) -> None:
    """Pick up keys from a .env next to the app the first time (developer setup)."""
    if store.keys or store.path.is_file():
        return
    from altyazi.config import parse_env_file

    for env_path in (Path.cwd() / ".env", app_base_dir() / ".env"):
        env = parse_env_file(env_path)
        if env:
            added = store.import_env(env)
            log.info("Imported %d API keys from %s", added, env_path)
            return
    store.save()  # create the settings file so this runs only once


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="altyazi-app", description=WINDOW_TITLE)
    parser.add_argument("--browser", action="store_true", help="open the UI in the browser")
    parser.add_argument(
        "--dev",
        action="store_true",
        help=f"fixed port {DEV_PORT} and token '{DEV_TOKEN}', no window (for npm run dev)",
    )
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--no-import", action="store_true", help="do not import keys from .env")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    import uvicorn

    from altyazi.server import create_app
    from altyazi.session import LiveSession

    args = parse_args(argv)
    home = data_dir()
    setup_logging(home)
    store = AppStore()
    if not args.no_import:
        first_run_import(store)
    session = LiveSession(store.to_settings)
    token = DEV_TOKEN if args.dev else secrets.token_urlsafe(24)
    static = web_dist_dir()
    if static is None:
        log.error("Frontend build not found. Run: cd web && npm install && npm run build")
    app = create_app(store, session, token=token, static_dir=static)

    port = args.port or (DEV_PORT if args.dev else free_port())
    # log_config=None: keep our logging; uvicorn's own config touches sys.stdout,
    # which is None in the windowed (no console) build.
    config = uvicorn.Config(
        app, host="127.0.0.1", port=port, log_level="warning", access_log=False, log_config=None
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="api", daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    url = f"http://127.0.0.1:{port}/"
    log.info("UI at %s (data: %s)", url, home)

    try:
        webview = None
        if not (args.dev or args.browser):
            try:
                import webview
            except ImportError:
                webview = None
        if webview is not None:
            webview.create_window(
                WINDOW_TITLE,
                url,
                width=1280,
                height=840,
                min_size=(980, 660),
                background_color="#0b0d12",
            )
            webview.start()
        else:
            if not args.dev:
                import webbrowser

                webbrowser.open(url)
            print(f"UI: {url}  (Ctrl+C to quit)", flush=True)
            while thread.is_alive():
                time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        session.stop()
        server.should_exit = True
        thread.join(timeout=3)
    return 0


if __name__ == "__main__":
    sys.exit(main())
