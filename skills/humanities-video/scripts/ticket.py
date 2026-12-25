"""Illustrate the packaged cinema story with four deterministic ticket shots."""

import argparse
from functools import lru_cache
import json
import math
from pathlib import Path
import random

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont


SIZE, FPS = (960, 540), 30
BG, PAPER, INK = "#F4EADA", "#FFEFCE", "#382E26"
RED, TEAL, TAN = "#AB4328", "#366E67", "#D3AD80"


@lru_cache(None)
def face(size):
    return ImageFont.load_default(size=size)


def smooth(x):
    x = max(0, min(x, 1))
    return x * x * (3 - 2 * x)


def ticket():
    paper = Image.new("RGB", (720, 320), PAPER)
    d = ImageDraw.Draw(paper)
    rng = random.Random(7)
    for _ in range(13500):
        d.point(
            (rng.randrange(720), rng.randrange(320)),
            rng.choice(["#F2DBB8", "#F9DEAF", "#FFF9DF"]),
        )
    d.rectangle((2, 2, 717, 317), outline=RED, width=5)
    d.rectangle((17, 17, 703, 303), outline=RED, width=2)
    for i in range(15):
        x = 46 + i * 28
        for y in (39, 267):
            d.rounded_rectangle((x, y, x + 12, y + 11), 2, fill=RED)
    d.text((47, 69), "CINEMA", INK, face(98))
    d.line((47, 180, 451, 180), RED, 3)
    d.text((48, 204), "ADMIT ONE", RED, face(34))
    d.text((449, 204), "G  17", INK, face(34), anchor="ra")
    for y in range(28, 295, 16):
        d.line((493, y, 493, y + 8), RED, 2)
    d.text((599, 45), "TIME", TEAL, face(28), anchor="ma")
    d.text((599, 250), "60 MIN", TEAL, face(28), anchor="ma")
    mask = Image.new("L", paper.size, 255)
    edge = ImageDraw.Draw(mask)
    for x in (0, 493, 719):
        for y in (0, 319):
            edge.ellipse((x - 24, y - 24, x + 24, y + 24), fill=0)
    for x in (0, 719):
        edge.ellipse((x - 22, 138, x + 22, 182), fill=0)
    paper.putalpha(mask)
    return paper


def frame(card, scene, t):
    image = Image.new("RGB", SIZE, BG)
    draw = ImageDraw.Draw(image)
    t = smooth(t / 0.88)
    split = round(98 * t) if scene == 5 else 0
    x = 120 - split - (round(210 * (1 - t)) if scene == 0 else 0)
    y = 110
    if split:
        # The dark vertical band grows from the perforation into an open doorway.
        draw.rectangle((546, 152, 680, 430), fill=TEAL)
        draw.rectangle((560, 166, 666, 430), fill="#FFE0A1")
        draw.polygon([(560, 166), (640, 192), (640, 406), (560, 430)], fill=INK)
        draw.ellipse((617, 298, 626, 307), fill=PAPER)
        draw.polygon([(560, 430), (666, 430), (740, 500), (384, 500)], fill="#EDD3A6")
    left, right = card.crop((0, 0, 493, 320)), card.crop((493, 0, 720, 320))
    for part, px in [(left, x), (right, x + 493 + 2 * split)]:
        image.paste(TAN, (px + 4, y + 8), part.getchannel("A"))
        image.paste(part, (px, y), part)
    cx, cy = x + 599 + 2 * split, y + 160
    advance = t if scene == 2 else (0 if scene == 0 else 1)
    draw.ellipse((cx - 72, cy - 72, cx + 72, cy + 72), outline=TEAL, width=4)
    for tick in range(12):
        a = tick * math.pi / 6
        draw.line(
            [(cx + r * math.sin(a), cy - r * math.cos(a)) for r in (56, 66)], TEAL, 3
        )
    draw.arc((cx - 77, cy - 77, cx + 77, cy + 77), -90, -90 + 360 * advance, RED, 5)
    for a, r in ((2 * math.pi * advance, 54), (math.pi * (4 + advance) / 6, 38)):
        draw.line((cx, cy, cx + r * math.sin(a), cy - r * math.cos(a)), INK, 5)
    draw.ellipse((cx - 6, cy - 6, cx + 6, cy + 6), fill=RED)
    if scene == 4:
        # A cinema screen opens over the large half of the ticket.
        w = round(214 * t)
        draw.rectangle((368 - w, 138, 368 + w, 402), fill=INK)
        if w > 100:
            draw.rectangle((372 - w, 146, 364 + w, 350), fill=TEAL)
            draw.ellipse((317, 196, 419, 298), fill=PAPER)
            draw.ellipse((291, 175, 393, 277), fill=TEAL)
            for i in range(9):
                sx = 368 + (i - 4) * 46
                draw.rounded_rectangle((sx - 18, 364, sx + 18, 404), 9, fill=RED)
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    out = parser.parse_args().out
    template = Path(__file__).resolve().parents[1] / "assets" / "story.json"
    story = json.loads(template.read_text(encoding="utf-8"))
    out.mkdir(parents=True, exist_ok=False)
    card = ticket()
    for index in (0, 2, 4, 5):
        scene = story["scenes"][index]
        target = out / f"ticket-{index + 1}.mp4"
        frames = scene["duration"] * FPS
        video = imageio_ffmpeg.write_frames(
            str(target),
            SIZE,
            fps=FPS,
            codec="libx264",
            macro_block_size=1,
            pix_fmt_out="yuv420p",
        )
        video.send(None)
        try:
            for n in range(frames + FPS):
                video.send(frame(card, index, n / frames).tobytes())
        finally:
            video.close()
        if imageio_ffmpeg.count_frames_and_secs(str(target))[0] != frames + FPS:
            raise RuntimeError(f"Incomplete clip: {target.name}")
        scene.pop("labels", None)
        scene.update(kind="clip", file=target.name)
    (out / "story.json").write_text(
        json.dumps(story, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
