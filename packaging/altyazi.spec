# PyInstaller spec for the desktop app (onedir, windowed).
# Build with: uv run python scripts/build_app.py
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src"
WEB_DIST = SRC / "altyazi" / "web_dist"
if not (WEB_DIST / "index.html").is_file():
    raise SystemExit("Frontend not built: run `npm run build` in web/ first")

datas = [(str(WEB_DIST), "altyazi/web_dist")]
datas += collect_data_files("rapidocr")  # config yaml + bundled ONNX models
binaries = []
for package in ("onnxruntime", "ctranslate2", "sentencepiece"):
    binaries += collect_dynamic_libs(package)

hiddenimports = collect_submodules("altyazi") + collect_submodules("uvicorn")
hiddenimports += ["ctranslate2", "sentencepiece", "rapidocr", "onnxruntime"]

# rapidocr can use other inference engines; only onnxruntime is shipped.
excludes = ["torch", "paddle", "openvino", "tensorrt", "tkinter", "matplotlib", "IPython", "pytest"]

a = Analysis(
    [str(Path(SPECPATH) / "launcher.py")],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PS5Altyazi",
    icon=str(Path(SPECPATH) / "app.ico"),
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="PS5Altyazi", upx=False)
