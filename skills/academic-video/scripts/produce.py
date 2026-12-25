"""Check a Codex-authored plan against source locations and bind CSV values before rendering."""

import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import shutil

from intake import build_index, inputs
from render import build, check


def bind(plan, index, paths):
    locations = {
        unit["ref"]
        for f in index["sources"]
        for unit in f.get("segments", f.get("symbols", []))
    }
    tables = {
        f["id"]: (f, path)
        for f, (_, path, _) in zip(index["sources"], paths)
        if f["kind"] == "data"
    }
    for n, scene in enumerate(plan["scenes"], 1):
        refs = scene.get("refs", [])
        if not isinstance(refs, list) or any(r not in locations for r in refs):
            raise ValueError(f"Scene {n}: unknown paper segment or Python symbol")
        refs = list(refs)
        data = scene.pop("bind", None)
        if data is not None:
            if (
                scene["kind"] not in ("bars", "line")
                or "values" in scene
                or "labels" in scene
            ):
                raise ValueError("Use a bound chart without prefilled values or labels")
            sid, field, label = data["id"], data["value"], data["label"]
            if sid not in tables or not scene.get("unit"):
                raise ValueError("Missing dataset or unit")
            meta, path = tables[sid]
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != meta["sha256"]:
                raise ValueError("Data changed during production")
            rows = csv.reader(
                io.StringIO(raw.decode(meta["encoding"]), newline=""), strict=True
            )
            keys = [s.strip() for s in next(rows)]
            yi, xi = keys.index(field), keys.index(label)
            names, vals = [], []
            for i, row in enumerate(rows, 1):
                y = float(row[yi])
                x = row[xi].strip()
                if not x or not math.isfinite(y):
                    raise ValueError(f"Check {sid}:r{i}")
                names.append(x)
                vals.append(y)
            if len(set(names)) != len(names):
                raise ValueError(
                    "Duplicate labels. Resolve replicates before charting."
                )
            scene.update(
                values=vals,
                labels=names if scene["kind"] == "bars" else [names[0], names[-1]],
            )
            refs.append(f"{sid}:r1-r{len(vals)}/{field} by {label}")
            for token, val in (
                ("{first}", vals[0]),
                ("{last}", vals[-1]),
                ("{delta}", vals[-1] - vals[0]),
            ):
                scene["caption"] = scene["caption"].replace(token, f"{val:.6g}")
        if not refs:
            raise ValueError(f"Scene {n}: supply refs or a data binding")
        scene["source"] = refs
    check(plan)
    return plan


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for kind in ("paper", "code", "data"):
        ap.add_argument("--" + kind, type=Path, action="append", default=[])
    ap.add_argument("--plan", required=True, type=Path)
    ap.add_argument(
        "--index", type=Path, help="Fail if sources no longer match this index"
    )
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--encoding", default="utf-8-sig")
    ap.add_argument("--full-text", action="store_true")
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--font")
    ap.add_argument("--audio", type=Path)
    a = ap.parse_args()
    index = build_index(a)
    if a.index and json.loads(a.index.read_text(encoding="utf-8")) != index:
        raise ValueError("Sources have changed. Review the plan again.")
    unique = {}
    for item in inputs(a):
        unique.setdefault((item[0], item[1].resolve()), item)
    plan = bind(
        json.loads(a.plan.read_text(encoding="utf-8-sig")), index, list(unique.values())
    )
    for warning in index["warnings"]:
        print(warning)
    folder = a.out.resolve()
    folder.mkdir(exist_ok=False, parents=True)
    root = a.plan.resolve().parent
    for i, s in enumerate(plan["scenes"]):
        if s["kind"] == "clip":
            src = (root / s["file"]).resolve(strict=True)
            if not src.is_relative_to(root) or src.suffix.lower() != ".mp4":
                raise ValueError("Keep clips under the plan directory")
            s["file"] = f"scene-{i + 1:02}.mp4"
            shutil.copyfile(src, folder / s["file"])
    for key, obj in [("story", plan), ("sources", index)]:
        (folder / (key + ".json")).write_text(
            json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
    build(
        folder / "story.json",
        folder / "video",
        1920 if a.final else 960,
        30 if a.final else 12,
        a.font,
        a.audio,
    )
    print(folder / "video" / "film.mp4")


if __name__ == "__main__":
    main()
