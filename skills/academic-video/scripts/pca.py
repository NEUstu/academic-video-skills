"""Build a complete PCA explainer from a seeded simulation or three numeric CSV fields."""

import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
from imageio_ffmpeg import get_ffmpeg_exe

from render import build, digest

HERE = Path(__file__).resolve().parent


def dump(path, obj):
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def simulate(seed):
    rng = np.random.default_rng(seed)
    t, noise, z = rng.normal(size=(3, 112))
    return np.stack([t, 0.84 * t + 0.52 * noise, 0.5 * t + 0.47 * z], axis=1)


def load_xyz(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.reader(f, strict=True)
        header = next(rows, [])
        if len(set(fields)) != 3 or any(header.count(k) != 1 for k in fields):
            raise ValueError("Select three distinct, unambiguous column names")
        pos = [header.index(k) for k in fields]
        sample = []
        for i, row in enumerate(rows, start=1):
            if len(row) != len(header):
                raise ValueError(f"Malformed CSV row {i}")
            sample.append([float(row[k]) for k in pos])
            if len(sample) > 50000:
                raise ValueError(
                    "Over 50000 points. Document a sampling plan before rendering."
                )
    return np.asarray(sample)


def analyse(x):
    if x.ndim != 2 or x.shape[1] != 3 or len(x) < 3 or not np.isfinite(x).all():
        raise ValueError("Expected at least three finite 3D rows")
    centered = x - x.mean(axis=0)
    if not np.isfinite(centered).all() or not np.any(centered):
        raise ValueError("Zero variance or overflow")
    _, s, vt = np.linalg.svd(centered, full_matrices=False)
    if np.isclose(s[0], s[1], rtol=1e-8, atol=0):
        raise ValueError(
            "Top singular values tied. A single preferred axis would mislead."
        )
    w = vt[0].copy()
    if w[np.argmax(abs(w))] < 0:
        w *= -1
    ratio = (s / s[0]) ** 2
    ratio /= ratio.sum()
    proj = np.outer(centered @ w, w)
    if not np.allclose((centered - proj) @ w, 0, atol=1e-10 * np.max(abs(centered))):
        raise ArithmeticError("Non-orthogonal residual")
    return centered, w, ratio, proj


def pairs2d(x, proj):
    # Display pre/post in the same orthographic view and aspect.
    direction = proj[np.argmax(np.linalg.norm(proj, axis=1))]
    e1 = direction / np.linalg.norm(direction)
    u = np.eye(3)[np.argmin(abs(e1))]
    e2 = u - e1 * (e1 @ u)
    e2 /= np.linalg.norm(e2)
    mat = np.column_stack([e1, e2])
    ab = np.column_stack([x @ mat, proj @ mat])
    scale = max(np.max(abs(ab[:, ::2])) / 300, np.max(abs(ab[:, 1::2])) / 123)
    return (ab / scale / np.array([325, 132, 325, 132])).round(7).tolist()


def make_story(x, ratio, pairs, sim, enhanced):
    category = "模拟数据" if sim else "输入数据重算"
    value = f"{ratio[0] * 100:.2f}"
    src = "analysis.json"
    scenes = [
        dict(
            title="三个数，能否只留一个？",
            caption=f"每个点有三个坐标。这里共有 {len(x)} 个点。",
            kind="steps",
            labels=["第一列", "第二列", "第三列"],
            duration=4,
            eyebrow="01    INPUT",
        ),
        dict(
            title="让点云围绕原点",
            caption="每列减去本列均值，保持原来的尺度。",
            kind="steps",
            labels=["逐列求均值", "减去均值", "检查中心"],
            duration=4,
            eyebrow="02    CENTER",
        ),
        dict(
            title="沿哪个方向看得最开？",
            caption="在所有单位方向中，选投影方差最大的方向。",
            kind="steps",
            labels=["单位向量", "投影方差", "取最大值"],
            duration=6,
            eyebrow="03    VARIANCE",
        ),
        dict(
            title="把每个点投到同一条轴上",
            caption="金色是第一主轴，投影位置给出一维得分。",
            kind="projection",
            pairs=pairs,
            duration=6,
            eyebrow="04    PROJECTION",
        ),
        dict(
            title="一条轴留下了多少变化？",
            caption=f"第一主成分保留了 {value}% 的样本总方差。",
            kind="bars",
            values=[round(float(v * 100), 4) for v in ratio],
            labels=["PC 1", "PC 2", "PC 3"],
            unit="解释方差比（%）",
            highlight=0,
            duration=5,
            eyebrow="05    RESULT",
        ),
        dict(
            title="方差大就足够了吗？",
            caption="若要用于预测，还要在留出集上检验。",
            kind="steps",
            labels=["仅用训练集拟合", "投影留出集", "对比预测误差"],
            duration=5,
            eyebrow="06    LIMITS",
        ),
    ]
    if enhanced:
        for i, name in [(2, "math"), (3, "cloud")]:
            scenes[i].update(kind="clip", file=name + ".mp4")
            scenes[i].pop("pairs", None)
            scenes[i].pop("labels", None)
    for s in scenes:
        s["source"] = src if s["eyebrow"][:2] in ("01", "04", "05") else "method"
    return dict(title="主成分分析   /   " + category, theme="academic", scenes=scenes)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--data", type=Path)
    ap.add_argument("--columns", nargs=3)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument(
        "--enhanced", action="store_true", help="Render with Manim and Three.js"
    )
    ap.add_argument("--three-dir", type=Path, default=HERE / "three")
    ap.add_argument("--final", action="store_true", help="Full HD, 30 fps")
    ap.add_argument("--font")
    a = ap.parse_args()
    if bool(a.data) != bool(a.columns):
        ap.error("--data and --columns must be used together")
    folder = a.out.resolve()
    folder.mkdir(exist_ok=False, parents=True)
    x = load_xyz(a.data, a.columns) if a.data else simulate(a.seed)
    centered, axis, ratio, proj = analyse(x)
    dump(
        folder / "analysis.json",
        dict(
            n=len(x),
            columns=a.columns or ["x", "y", "z"],
            input_sha256=digest(a.data) if a.data else None,
            seed=None if a.data else a.seed,
            origin="input CSV" if a.data else "simulation",
            numpy=np.__version__,
            center=x.mean(axis=0).tolist(),
            standardized=False,
            axis=axis.tolist(),
            explained_variance_ratio=ratio.tolist(),
            script_sha256=digest(Path(__file__)),
        ),
    )
    dump(folder / "cloud.json", dict(points=centered.tolist(), axis=axis.tolist()))
    if a.enhanced:
        specs = [
            "--out",
            str(folder),
            "--seconds",
            "6",
            "--fps",
            "30" if a.final else "12",
            "--height",
            "720" if a.final else "540",
        ]
        subprocess.run(
            [sys.executable, str(HERE / "manim_scene.py"), *specs], check=True
        )
        subprocess.run(
            [
                "node",
                str(a.three_dir / "render.mjs"),
                "--input",
                str(folder / "cloud.json"),
                *specs,
            ],
            env=dict(os.environ, FFMPEG=get_ffmpeg_exe()),
            check=True,
        )
    if not a.enhanced and len(x) > 1000:
        print("Over 1000 points. Consider --enhanced for rendering performance.")
    story = make_story(x, ratio, pairs2d(centered, proj), not a.data, a.enhanced)
    dump(folder / "story.json", story)
    build(
        folder / "story.json",
        folder / "video",
        1920 if a.final else 960,
        30 if a.final else 12,
        a.font,
    )
    print(folder / "video" / "film.mp4")


if __name__ == "__main__":
    main()
