"""Build the Windows desktop app: frontend, PyInstaller folder, installer.

    uv run python scripts/build_app.py            # everything
    uv run python scripts/build_app.py --no-model # installer without the offline model
    uv run python scripts/build_app.py --zip      # also a portable zip

Outputs land in dist/: the PS5Altyazi/ folder, PS5AltyaziSetup-<version>.exe
(when Inno Setup 6 is installed) and optionally a portable zip.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
PACKAGING = ROOT / "packaging"
DIST = ROOT / "dist"
MODEL = ROOT / "models" / "opus-mt-en-tr-ct2"


def run(cmd: list[str], cwd: Path = ROOT) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True, shell=sys.platform == "win32" and cmd[0] == "npm")


def version() -> str:
    sys.path.insert(0, str(ROOT / "src"))
    from altyazi import __version__

    return __version__


def find_iscc() -> Path | None:
    found = shutil.which("ISCC") or shutil.which("iscc")
    if found:
        return Path(found)
    for base in (
        os.environ.get("PROGRAMFILES(X86)"),
        os.environ.get("PROGRAMFILES"),
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs"),
    ):
        if base:
            candidate = Path(base) / "Inno Setup 6" / "ISCC.exe"
            if candidate.is_file():
                return candidate
    return None


def build_frontend() -> None:
    if not (WEB / "node_modules").is_dir():
        run(["npm", "ci"], cwd=WEB)
    run(["npm", "run", "build"], cwd=WEB)


def build_folder() -> Path:
    if not (PACKAGING / "app.ico").is_file():
        run([sys.executable, str(PACKAGING / "make_icon.py")])
    run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            str(PACKAGING / "altyazi.spec"),
            "--noconfirm",
            "--clean",
            "--distpath",
            str(DIST),
            "--workpath",
            str(ROOT / "build"),
        ]
    )
    folder = DIST / "PS5Altyazi"
    if not (folder / "PS5Altyazi.exe").is_file():
        raise SystemExit("PyInstaller did not produce PS5Altyazi.exe")
    return folder


def build_installer(with_model: bool) -> Path | None:
    iscc = find_iscc()
    if iscc is None:
        print(
            "\nInno Setup 6 not found, skipping the installer. Install it with:\n"
            "  winget install JRSoftware.InnoSetup\n"
            "then run this script again.",
            flush=True,
        )
        return None
    cmd = [str(iscc), f"/DAppVersion={version()}"]
    if with_model:
        cmd.append("/DWithModel")
    cmd.append(str(PACKAGING / "installer.iss"))
    run(cmd)
    setup = DIST / f"PS5AltyaziSetup-{version()}.exe"
    return setup if setup.is_file() else None


def build_zip(folder: Path, with_model: bool) -> Path:
    staging = DIST / "portable" / "PS5Altyazi"
    if staging.parent.exists():
        shutil.rmtree(staging.parent)
    shutil.copytree(folder, staging)
    if with_model:
        shutil.copytree(MODEL, staging / "models" / MODEL.name)
    archive = shutil.make_archive(
        str(DIST / f"PS5Altyazi-{version()}-portable"), "zip", staging.parent
    )
    shutil.rmtree(staging.parent)
    return Path(archive)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-model", action="store_true", help="leave the offline model out")
    parser.add_argument("--zip", action="store_true", help="also write a portable zip")
    parser.add_argument("--skip-frontend", action="store_true")
    args = parser.parse_args()

    with_model = not args.no_model and (MODEL / "model.bin").is_file()
    if not args.no_model and not with_model:
        print(f"Offline model not found at {MODEL}; building without it.", flush=True)

    if not args.skip_frontend:
        build_frontend()
    folder = build_folder()
    print(f"\nApp folder: {folder}", flush=True)
    setup = build_installer(with_model)
    if setup:
        print(f"Installer:  {setup}", flush=True)
    if args.zip:
        print(f"Portable:   {build_zip(folder, with_model)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
