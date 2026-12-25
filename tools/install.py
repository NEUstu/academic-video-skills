"""Install one or all four Codex skills without replacing existing directories."""

import argparse
import os
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[1] / "skills"
NAMES = (
    "academic-video",
    "humanities-video",
    "tech-explainer-video",
    "research-showcase-video",
)
DEFAULT = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex") / "skills"
SKIP = {"__pycache__", "node_modules", ".git", ".ruff_cache", ".venv"}


def install(name, dest):
    folder = dest / name
    if folder.is_symlink() or folder.exists():
        raise FileExistsError(f"Will not overwrite {folder}")
    src = ROOT / name
    if not (src / "SKILL.md").is_file():
        raise ValueError(f"Missing {name}/SKILL.md")
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        staging = Path(tmp) / name
        for parent, dirs, files in os.walk(src):
            dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith(".")]
            base = Path(parent)
            target = staging / base.relative_to(src)
            target.mkdir(parents=True, exist_ok=True)
            for file in files:
                p = base / file
                if p.is_symlink() or not p.resolve().is_relative_to(src.resolve()):
                    raise ValueError("Unexpected external file")
                if p.suffix in {".py", ".md", ".csv", ".json", ".yaml", ".mjs"}:
                    shutil.copyfile(p, target / file)
        if folder.exists() or folder.is_symlink():
            raise FileExistsError(folder)
        staging.rename(folder)
    print("Installed", folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=Path, default=DEFAULT)
    parser.add_argument("--only", nargs="+", choices=NAMES)
    args = parser.parse_args()
    names = list(dict.fromkeys(args.only or NAMES))
    dest = args.dest.expanduser()
    if dest.resolve().is_relative_to(ROOT):
        parser.error("Use a destination outside the source skills tree")
    for name in names:
        if (dest / name).exists() or (dest / name).is_symlink():
            parser.error(
                f"Already installed: {dest / name}. Back it up first or use --only."
            )
    dest.mkdir(exist_ok=True, parents=True)
    for name in names:
        install(name, dest)


if __name__ == "__main__":
    main()
