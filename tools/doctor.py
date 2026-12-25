"""Report optional components. Does not install packages or require network access."""

from pathlib import Path
import shutil
import sys
import os
from importlib.metadata import version, PackageNotFoundError


def show(k, v):
    print(f"{k:22} {v or 'not found'}")


root = Path(__file__).resolve().parents[1]
show("Python", sys.version.split()[0])
for package in ("Pillow", "imageio-ffmpeg", "numpy", "pypdf", "manim"):
    try:
        show(package, version(package))
    except PackageNotFoundError:
        show(package, None)
for name in ("latex", "dvisvgm", "node", "npm"):
    show(name, shutil.which(name))
js = root / "skills/academic-video/scripts/three/node_modules"
for package in ("three", "playwright-core"):
    show(package, "local" if (js / package / "package.json").is_file() else None)
paths = [
    os.getenv("CHROME_PATH"),
    shutil.which("chromium"),
    shutil.which("google-chrome"),
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
]
for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
    if os.getenv(var):
        paths += [
            Path(os.environ[var]) / suffix
            for suffix in (
                "Google/Chrome/Application/chrome.exe",
                "Microsoft/Edge/Application/msedge.exe",
            )
        ]
show("Browser", next((p for p in paths if p and Path(p).is_file()), None))
try:
    from imageio_ffmpeg import get_ffmpeg_exe

    show("FFmpeg", get_ffmpeg_exe())
except (RuntimeError, ImportError):
    show("FFmpeg", shutil.which("ffmpeg"))
print(
    "Manim, TeX and WebGL are optional. Run a preview to check fonts and render support."
)
