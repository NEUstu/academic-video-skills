"""Render a reproducible quarter-circle experiment and the corresponding story."""

import argparse
import csv
import json
import math
from pathlib import Path
import random

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont


SIZE = (960, 540)
FPS = 30
SIDE = 418
X, Y = 55, 61
BG, TEXT, DIM = "#0B1626", "#F0F7FF", "#B0C5DD"
IN, OUT, GRID = "#50E1CE", "#FFAF67", "#23415D"


def experiment(seed):
    rng = random.Random(seed)
    hits = 0
    for n in range(1, 4097):
        x, y = rng.random(), rng.random()
        inside = x * x + y * y <= 1
        hits += int(inside)
        yield n, x, y, inside, hits, 4 * hits / n


def make_clip(rows, seed, destination, seconds):
    fonts = {s: ImageFont.load_default(size=s) for s in (21, 24, 31, 64)}
    canvas = Image.new("RGB", SIZE, BG)
    drawing = ImageDraw.Draw(canvas)
    for i in range(9):
        pos = round(SIDE * i / 8)
        drawing.line((X + pos, Y, X + pos, Y + SIDE), GRID, 1)
        drawing.line((X, Y + pos, X + SIDE, Y + pos), GRID, 1)
    drawing.rectangle((X, Y, X + SIDE, Y + SIDE), outline=DIM, width=2)
    drawing.text((530, 62), "MONTE CARLO", TEXT, fonts[31])
    drawing.text((530, 115), f"SIMULATION   /   SEED {seed}", DIM, fonts[21])
    drawing.line((530, 164, 900, 164), GRID, 2)
    drawing.text((530, 185), "4 x HITS / SAMPLES", IN, fonts[24])
    drawing.text((530, 365), "INSIDE", IN, fonts[21])
    drawing.text((530, 419), "OUTSIDE", OUT, fonts[21])
    drawing.text((535, 311), "N", DIM, fonts[21])
    encoder = imageio_ffmpeg.write_frames(
        str(destination),
        SIZE,
        fps=FPS,
        codec="libx264",
        pix_fmt_out="yuv420p",
        macro_block_size=1,
        output_params=["-movflags", "+faststart"],
    )
    encoder.send(None)
    count = 0
    try:
        for f in range(seconds * FPS):
            # Grow monotonically from 16 points. Hold the final estimate for reading.
            t = min(1, f / ((seconds - 2.25) * FPS))
            n = round(16 * 2 ** (8 * t))
            for _, x, y, hit, _, _ in rows[count:n]:
                cx, cy = round(X + x * SIDE), round(Y + (1 - y) * SIDE)
                drawing.ellipse(
                    (cx - 2, cy - 2, cx + 2, cy + 2), fill=IN if hit else OUT
                )
            count = n
            _, _, _, _, hits, estimate = rows[n - 1]
            frame = canvas.copy()
            overlay = ImageDraw.Draw(frame)
            overlay.arc(
                (X - SIDE, Y, X + SIDE, Y + 2 * SIDE), 270, 360, fill=TEXT, width=3
            )
            overlay.text((530, 225), f"{estimate:.4f}", TEXT, fonts[64])
            for y_pos, number in [(311, n), (365, hits), (419, n - hits)]:
                overlay.text((900, y_pos), str(number), TEXT, fonts[24], anchor="ra")
            encoder.send(frame.tobytes())
    finally:
        encoder.close()
    # Check final decoded frame count before linking this file in the story.
    n_frames, _ = imageio_ffmpeg.count_frames_and_secs(str(destination))
    if n_frames != seconds * FPS:
        raise RuntimeError(f"Encoded {n_frames} frames, expected {seconds * FPS}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="New output folder")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if not 0 <= args.seed <= 999999:
        parser.error("Choose a seed from 0 to 999999")
    story_path = Path(__file__).resolve().parents[1] / "assets" / "story.json"
    story = json.loads(story_path.read_text(encoding="utf-8"))
    args.out.mkdir(parents=True, exist_ok=False)
    rows = list(experiment(args.seed))
    with (args.out / "samples.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(["n", "x", "y", "inside", "hits", "pi_estimate"])
        writer.writerows(rows)
    scene = story["scenes"][3]
    make_clip(rows, args.seed, args.out / "points.mp4", scene["duration"] + 1)
    scene["kind"] = "clip"
    scene["file"] = "points.mp4"
    scene.pop("labels", None)
    scene["eyebrow"] = f"04 / SEED {args.seed}"
    scene["caption"] = "取 256、1024、4096 点时各记一次。"
    _, _, _, _, hits, estimate = rows[-1]
    result = story["scenes"][4]
    result["caption"] = f"模拟命中 {hits} 次，估计值约为 {estimate:.4f}。"
    result["labels"] = [f"{rows[n - 1][-1]:.4f}" for n in (256, 1024, 4096)]
    (args.out / "story.json").write_text(
        json.dumps(story, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"seed={args.seed}  hits={hits}/4096  estimate={estimate:.4f}  "
        f"absolute_error={abs(estimate - math.pi):.6f}"
    )


if __name__ == "__main__":
    main()
