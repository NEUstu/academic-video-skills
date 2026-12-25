"""Frame-addressed storyboard renderer for Academic Video Skills. Requires Pillow and imageio-ffmpeg."""

import argparse
import hashlib
import json
import math
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
import shutil
import subprocess
import tempfile

from PIL import Image, ImageColor, ImageDraw, ImageFont
from imageio_ffmpeg import get_ffmpeg_exe

# background, ink, secondary, focus, contrast
THEMES = {
    "academic": ("#0B1626", "#F3F6FC", "#9CB1C5", "#58D7C4", "#FFBD70"),
    "tech": ("#0B1626", "#F0F6FF", "#A7B5D7", "#80ACFF", "#74EBD6"),
    "paper": ("#F4EADA", "#332E29", "#806859", "#AB4328", "#366E67"),
    "showcase": ("#F2F5F8", "#122C45", "#4D667F", "#126654", "#2358B2"),
}
KINDS = {"orbit", "network", "bars", "line", "steps", "clip", "projection"}
FONTS = [
    "C:/Windows/Fonts/msyh.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def check(story):
    if story.get("theme") not in THEMES or not story.get("title"):
        raise ValueError("Expected title and a supported theme")
    if not isinstance(story.get("scenes"), list) or not story["scenes"]:
        raise ValueError("No scenes")
    for i, s in enumerate(story["scenes"], 1):
        kind, vals, labels = s.get("kind"), s.get("values", []), s.get("labels", [])
        if kind not in KINDS or not all(
            isinstance(s.get(x), str) and s[x].strip() for x in ("title", "caption")
        ):
            raise ValueError(f"Scene {i}: missing kind/title/caption")
        if not number(s.get("duration")) or not 0.5 <= s["duration"] <= 600:
            raise ValueError(f"Scene {i}: duration must be in 0.5..600 seconds")
        if kind in ("bars", "steps") and not 2 <= len(labels) <= 4:
            raise ValueError(f"Scene {i}: expected 2 to 4 labels")
        if kind in ("bars", "line"):
            if len(vals) < 2 or not all(number(x) for x in vals):
                raise ValueError(f"Scene {i}: expected finite data")
            if kind == "bars" and len(vals) != len(labels):
                raise ValueError(f"Scene {i}: bar labels/data mismatch")
            limits = s.get("range")
            if limits is not None:
                if (
                    not isinstance(limits, list)
                    or len(limits) != 2
                    or not all(number(v) for v in limits)
                    or limits[0] >= limits[1]
                    or limits[0] > min(0, min(vals))
                    or limits[1] < max(0, max(vals))
                ):
                    raise ValueError(
                        f"Scene {i}: range must include zero and all values"
                    )
        if kind == "projection":
            if not s.get("pairs") or any(
                len(row) != 4 or not all(number(v) and abs(v) <= 1 for v in row)
                for row in s["pairs"]
            ):
                raise ValueError(
                    "Expected normalized [x,y,projected_x,projected_y] rows"
                )
        if kind == "clip" and not s.get("file"):
            raise ValueError(f"Scene {i}: missing clip path")


def blend(a, b, amount):
    return tuple(
        round(x + (y - x) * amount)
        for x, y in zip(ImageColor.getrgb(a), ImageColor.getrgb(b))
    )


def ease(u):
    t = max(0, min(1, u))
    return t * t * (3 - 2 * t)


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as fp:
        for block in iter(lambda: fp.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


@lru_cache(maxsize=128)
def font(path, size):
    return ImageFont.truetype(path, size)


def font_path(requested, script):
    if requested:
        return str(Path(requested).resolve(strict=True))
    for p in FONTS:
        if Path(p).exists() and ("DejaVu" not in p or script.isascii()):
            return p
    raise ValueError(
        "Set --font to a local typeface with coverage for the script, e.g. Noto Sans CJK"
    )


class Stage:
    """Draw in 960 x 540 logical units. Reserve a 16:9 window for external clips."""

    def __init__(self, story, width, typeface):
        self.story = story
        self.scale = width / 960
        self.font = typeface
        self.bg, self.ink, self.muted, self.a, self.b = THEMES[story["theme"]]
        self.light = blend(self.bg, self.muted, 0.26)
        self.base = Image.new("RGB", (width, width * 9 // 16), self.bg)
        self.d = ImageDraw.Draw(self.base)
        if story["theme"] == "paper":
            for x in range(30, 952, 10):
                for y in range(73, 450, 10):
                    self.dot(x, y, 0.6, blend(self.bg, self.muted, 0.12))
        self.line([(48, 57), (912, 57)], self.light, 1)
        self.dot(54, 34, 5, self.a)
        self.text((70, 33), story["title"], 16, self.ink, 520, "lm")

    def point(self, x, y):
        return round(x * self.scale), round(y * self.scale)

    def line(self, coords, color, weight=1):
        self.d.line(
            [self.point(*p) for p in coords],
            fill=color,
            width=max(1, round(weight * self.scale)),
            joint="curve",
        )

    def dot(self, x, y, r, color, ring=0):
        bounds = self.point(x - r, y - r) + self.point(x + r, y + r)
        if ring:
            self.d.ellipse(
                bounds, outline=color, width=max(1, round(ring * self.scale))
            )
        else:
            self.d.ellipse(bounds, fill=color)

    def text(self, point, content, size, color, maxw, anchor="mm", weight=0):
        content = str(content).strip()
        if not content:
            return
        if "\n" in content or "\r" in content:
            raise ValueError("One line per field: " + content)
        for fs in range(size, min(size, max(12, int(0.65 * size))) - 1, -1):
            face = font(self.font, round(fs * self.scale))
            if self.d.textlength(content, font=face) <= maxw * self.scale:
                self.d.text(
                    self.point(*point),
                    content,
                    fill=color,
                    anchor=anchor,
                    font=face,
                    stroke_width=round(weight * self.scale),
                    stroke_fill=color,
                )
                return
        raise ValueError("Shorten text to fit: " + content)

    def frame(self, idx, t, clip=None):
        s = self.story["scenes"][idx]
        image = self.base.copy()
        self.d = ImageDraw.Draw(image)
        self.text(
            (908, 33),
            f"{idx + 1:02}   /   {len(self.story['scenes']):02}",
            15,
            self.muted,
            130,
            "rm",
        )
        self.text((48, 96), s["title"], 36, self.ink, 620, "lm", 0.65)
        self.text((908, 98), s.get("eyebrow", ""), 15, self.a, 226, "rm")
        k = s["kind"]
        if k == "clip":
            image.paste(clip, self.point(208, 132))
        elif k in ("line", "bars"):
            self.plot(s, t)
        elif k == "projection":
            self.projection(s, t)
        elif k == "steps":
            self.steps(s, t)
        elif k == "network":
            self.network(t, s.get("labels", []))
        else:
            self.orbit(t, s.get("labels", []))
        self.text(
            (480, 475 if s.get("subtitle") else 483), s["caption"], 24, self.ink, 855
        )
        if s.get("subtitle"):
            self.text((480, 506), s["subtitle"], 15, self.muted, 855)
        progress = (idx + t) / len(self.story["scenes"])
        self.line([(0, 538), (960, 538)], self.light, 4)
        self.line([(0, 538), (960 * progress, 538)], self.a, 4)
        fade = ease(min(t * 16, (1 - t) * 18))
        if fade < 1:
            return Image.blend(self.base, image, fade)
        return image

    def plot(self, s, t):
        vals, names = s["values"], s.get("labels", [])
        lo, hi = s.get("range", (min(0, min(vals)), max(0, max(vals))))
        if lo == hi:
            hi += 1

        def y(v):
            return 383 - (v - lo) * 205 / (hi - lo)

        for i in range(5):
            v = lo + (hi - lo) * i / 4
            self.line([(152, y(v)), (875, y(v))], self.light)
            self.text((135, y(v)), f"{v:.4g}", 14, self.muted, 90, "rm")
        self.line([(152, y(0)), (875, y(0))], self.muted)
        self.text((154, 140), s.get("unit", ""), 15, self.muted, 500, "lm")
        u = ease((t - 0.04) / 0.70)
        if s["kind"] == "bars":
            w = 700 / len(vals)
            for i, v in enumerate(vals):
                x = 164 + (i + 0.5) * w
                h = y(u * v)
                c = self.b if i == s.get("highlight", -1) else self.a
                if h != y(0):
                    self.line([(x, y(0)), (x, h)], c, min(84, w * 0.5))
                self.text((x, 428), names[i], 17, self.ink, w - 10)
                if u > 0.98:
                    self.text((x, h + (16 if v < 0 else -16)), f"{v:.6g}", 16, c, w - 8)
        else:
            n = len(vals)
            end = u * (n - 1)
            j = min(int(end), n - 2)

            def xy(a, b):
                return (152 + 723 * a / (n - 1), y(b))

            head = xy(end, vals[j] + (vals[j + 1] - vals[j]) * (end - j))
            self.line([xy(i, vals[i]) for i in range(j + 1)] + [head], self.a, 3)
            self.dot(*head, 5, self.b)
            for i in range(min(2, len(names))):
                self.text(
                    (152 + 723 * i, 418), names[i], 15, self.muted, 300, ("lm", "rm")[i]
                )

    def projection(self, s, t):
        pts = s["pairs"]
        u = ease((t - 0.22) / 0.54)

        def p(x, y):
            return (480 + 325 * x, 288 - 132 * y)

        for i in range(-4, 5):
            self.line([p(-1, i / 4), p(1, i / 4)], self.light)
            self.line([p(i / 4, -1), p(i / 4, 1)], self.light)
        x, y = max((r[2:] for r in pts), key=lambda r: r[0] ** 2 + r[1] ** 2)
        self.line([p(-x, -y), p(x, y)], self.b, 2)
        for x, y, a, b in pts:
            src, dst = p(x, y), p(a, b)
            self.line([src, dst], blend(self.bg, self.a, 0.23))
            self.dot(*src, 2, self.muted)
            self.dot(*p(x + u * (a - x), y + u * (b - y)), 3.5, self.a)
        self.text((853, 156), "PC 1", 16, self.b, 80)

    def steps(self, s, t):
        names = s["labels"]
        spacing = 656 / (len(names) - 1)
        for i, name in enumerate(names):
            x = 152 + i * spacing
            u = ease((t - 0.54 * i / (len(names) - 1)) * 5)
            if i:
                old = x - spacing
                end = x - 54
                self.line([(old + 54, 275), (end, 275)], self.light, 2)
                self.line(
                    [(old + 54, 275), (old + 54 + (end - old - 54) * u, 275)], self.a, 2
                )
            c = blend(self.muted, self.a, u)
            self.dot(x, 275, 39 + 6 * u, c, 2)
            self.text((x, 274), f"{i + 1:02}", 27, c, 75)
            self.text((x, 364 - 10 * u), name, 20, self.ink, 193)

    def network(self, t, names):
        prev = []
        for col, count in enumerate([4, 7, 5, 3]):
            x = 172 + col * 205
            pts = [(x, 270 + (i - (count - 1) / 2) * 36) for i in range(count)]
            phase = t * 4.6 - col + 0.3
            for i, (a, b) in enumerate(prev):
                for j, (c, d) in enumerate(pts):
                    self.line([(a, b), (c, d)], self.light)
                    u = phase - ((i + j) % 3) * 0.085
                    if 0 <= u <= 1:
                        self.dot(a + (c - a) * u, b + (d - b) * u, 2.8, self.b)
            for a, b in pts:
                self.dot(a, b, 9, self.a if phase > 0 else self.muted)
                self.dot(a, b, 5, self.bg)
            if col < len(names):
                self.text((x, 416), names[col], 16, self.ink, 175)
            prev = pts

    def orbit(self, t, names):
        for i in range(5):
            r = 65 + 16 * i
            angle = i * 1.66 + t * (1.3 + i * 0.55)

            def pt(a):
                return (480 + 1.86 * r * math.cos(a), 285 + r * math.sin(a))

            self.line([pt(j * math.pi / 90) for j in range(181)], self.light, 1)
            self.line([pt(angle - j / 65) for j in range(48)], self.a, 2)
            self.dot(*pt(angle), 5 + i * 0.8, self.b if i % 2 else self.a)
        self.text((480, 284), names[0] if names else "", 26, self.ink, 189)


def clip_path(s, root):
    path = (root / s["file"]).resolve(strict=True)
    if not path.is_relative_to(root) or path.suffix.lower() != ".mp4":
        raise ValueError("Place each MP4 under the storyboard directory")
    return path


@contextmanager
def reader(s, root, scale, fps, ff):
    if s["kind"] != "clip":
        yield lambda: None
        return
    path = clip_path(s, root)
    w, h = round(544 * scale), round(306 * scale)
    vf = f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2"
    p = subprocess.Popen(
        [
            ff,
            "-v",
            "error",
            "-nostdin",
            "-i",
            str(path),
            "-an",
            "-vf",
            vf,
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "-",
        ],
        stdout=subprocess.PIPE,
    )

    def get():
        data = p.stdout.read(w * h * 3)
        if len(data) != w * h * 3:
            raise ValueError(
                f"Short or unreadable clip: {path.name}. Shorten the scene."
            )
        return Image.frombytes("RGB", (w, h), data)

    try:
        yield get
    finally:
        if p.poll() is None:
            p.terminate()
        p.stdout.close()
        p.wait()


def timestamp(n, fps):
    total, ms = divmod(round(n * 1000 / fps), 1000)
    mins, sec = divmod(total, 60)
    hours, mins = divmod(mins, 60)
    return f"{hours:02}:{mins:02}:{sec:02},{ms:03}"


def build(path, out, width, fps, typeface=None, audio=None):
    data = path.read_text(encoding="utf-8-sig")
    story = json.loads(data)
    check(story)
    ff = get_ffmpeg_exe()
    root = path.resolve().parent
    fontfile = font_path(typeface, data)
    stage = Stage(story, width, fontfile)
    height = width * 9 // 16
    frames = [round(s["duration"] * fps) for s in story["scenes"]]
    cmd = [
        ff,
        "-nostdin",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-s",
        f"{width}x{height}",
        "-pix_fmt",
        "rgb24",
        "-r",
        str(fps),
        "-i",
        "pipe:0",
    ]
    if audio:
        cmd.extend(
            [
                "-i",
                str(Path(audio).resolve(strict=True)),
                "-filter_complex",
                f"[1:a]apad,atrim=duration={sum(frames) / fps}[aud]",
                "-map",
                "0:v",
                "-map",
                "[aud]",
                "-c:a",
                "aac",
            ]
        )
    cmd.extend(
        [
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            "libx264",
            "-crf",
            "18",
            "-preset",
            "veryfast",
            "-movflags",
            "+faststart",
        ]
    )
    out = Path(out)
    out.parent.mkdir(exist_ok=True, parents=True)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError("Use a new or empty output folder")
    cues, start, shots = [], 0, []
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        tmp = Path(tmp)
        film = tmp / "film.mp4"
        with subprocess.Popen(cmd + [str(film)], stdin=subprocess.PIPE) as enc:
            for i, (s, n) in enumerate(zip(story["scenes"], frames)):
                cue = s["caption"] + ("\n" + s["subtitle"] if s.get("subtitle") else "")
                cues.append(
                    f"{i + 1}\n{timestamp(start, fps)} --> {timestamp(start + n, fps)}\n{cue}\n\n"
                )
                shot = dict(
                    start_frame=start, frames=n, kind=s["kind"], source=s.get("source")
                )
                if s["kind"] == "clip":
                    shot["clip_sha256"] = digest(clip_path(s, root))
                shots.append(shot)
                with reader(s, root, stage.scale, fps, ff) as get:
                    for j in range(n):
                        img = stage.frame(i, (j + 0.5) / n, get())
                        if j == int(n * 0.81):
                            img.save(tmp / f"shot-{i + 1:02}.png")
                            if i == 0:
                                img.save(tmp / "poster.png")
                        enc.stdin.write(img.tobytes())
                start += n
            enc.stdin.close()
            if enc.wait():
                raise RuntimeError("FFmpeg encoding failed")
        result = subprocess.run(
            [
                ff,
                "-v",
                "error",
                "-xerror",
                "-nostdin",
                "-i",
                str(film),
                "-progress",
                "pipe:1",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            check=True,
            text=True,
        )
        count = int(
            [
                x.split("=")[1]
                for x in result.stdout.splitlines()
                if x.startswith("frame=")
            ][-1]
        )
        if count != start:
            raise ValueError(f"Decoded {count} frames, expected {start}")
        report = dict(
            width=width,
            height=height,
            fps=fps,
            frames=count,
            seconds=count / fps,
            decoded=True,
            font=Path(fontfile).name,
            shots=shots,
            story_sha256=digest(path),
            film_sha256=digest(film),
            audio_sha256=digest(audio) if audio else None,
        )
        (tmp / "report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (tmp / "captions.srt").write_text("".join(cues), encoding="utf-8")
        out.mkdir(exist_ok=True)
        for p in tmp.iterdir():
            with p.open("rb") as src, (out / p.name).open("xb") as dst:
                shutil.copyfileobj(src, dst)
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("story", type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--font", help="Path to the typeface (.ttc, .ttf, .otf)")
    ap.add_argument("--audio", help="Local, user-supplied or authorized audio mix")
    ap.add_argument("--preview", action="store_true", help="960x540 at 12 fps")
    args = ap.parse_args()
    report = build(
        args.story,
        args.out,
        960 if args.preview else 1920,
        12 if args.preview else 30,
        args.font,
        args.audio,
    )
    print(report["frames"], "frames decoded:", args.out / "film.mp4")
