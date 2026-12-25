"""Render reviewed MathTex fragments to a silent, frame-counted movie."""

import argparse
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile

DEFAULT = Path(__file__).resolve().parents[1] / "assets" / "math.json"
COMMANDS = set(
    """
frac dfrac tfrac sqrt overline underline bar vec dot ddot hat widehat tilde mathcal
mathsf mathbf mathbb mathrm mathit boldsymbol operatorname underset overset limits
sum int iint prod max min lim log exp ln sin cos tan infty partial nabla cdot cdots
ldots times div pm mp cap cup perp parallel sim approx equiv neq le leq ge geq to
in notin subset subseteq forall exists ell emptyset left right big Big langle rangle
lVert rVert Vert vert mid quad qquad rightarrow Rightarrow implies
alpha beta gamma delta epsilon varepsilon zeta eta theta iota kappa lambda mu nu xi
pi rho sigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi
Sigma Upsilon Phi Psi Omega top bot
""".split()
) | set("|,;!{} ")
TOKEN = re.compile(r"\\([a-zA-Z]+|[|,;!{} ])|[a-zA-Z0-9+*/=().{}\[\]<>:,_^' \-]")


def load_steps(path):
    """Accept a small math-only subset. Reviewed source is still required."""
    payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    steps = payload.get("steps") if isinstance(payload, dict) else None
    if not isinstance(steps, list) or not 2 <= len(steps) <= 16:
        raise ValueError("Expected 2–16 steps, one array of MathTex parts per step.")
    for step in steps:
        if not isinstance(step, list) or not 1 <= len(step) <= 24:
            raise ValueError("Each step must contain 1–24 fragments.")
        for part in step:
            if (
                not isinstance(part, str)
                or not part.strip()
                or len(part) > 240
                or "^^" in part
            ):
                raise ValueError("Expected a short non-empty math fragment.")
            pos = level = 0
            while pos < len(part):
                token = TOKEN.match(part, pos)
                if not token or (token[1] and token[1] not in COMMANDS):
                    raise ValueError(
                        "Unsupported math syntax near " + repr(part[pos : pos + 16])
                    )
                level += (token[0] == "{") - (token[0] == "}")
                if not 0 <= level <= 12:
                    raise ValueError("Invalid group depth.")
                pos = token.end()
            if level:
                raise ValueError("Make every fragment independently balanced.")
    return steps


@contextmanager
def work_directory(directory):
    previous = Path.cwd()
    try:
        os.chdir(directory)
        yield
    finally:
        os.chdir(previous)


def render(steps, dest, height, fps, frames):
    import manim as m
    import av

    class Derivation(m.Scene):
        def construct(self):
            teal, gold = "#58D7C4", "#FFBD70"
            formulas = []
            for step in steps:
                eq = m.MathTex(*step, color="#F3F6FC", font_size=86)
                eq.scale(min(1.15, 12.4 / eq.width, 3.7 / eq.height))
                eq[0].set_color(teal)
                eq[-1].set_color(gold)
                formulas.append(eq)
            count = len(formulas)
            # Create a compact progress scale above the expression.
            dots = m.VGroup(*(m.Dot(radius=0.072, color="#385068") for _ in steps))
            dots.arrange(m.RIGHT, buff=0.32).shift(m.UP * 2.35)
            self.add(dots)
            for i, eq in enumerate(formulas):
                span = (i + 1) * frames // count - i * frames // count
                moving = max(1, round(span * 0.42))
                anim = (
                    m.Write(eq)
                    if not i
                    else m.TransformMatchingTex(formulas[i - 1], eq)
                )
                # Manim samples a half-open time interval. Avoid an extra sample
                # when the quotient duration / (1 / fps) rounds just above n.
                motion = max(1, moving - 1e-7) / fps
                hold = max(1, span - moving - 1e-7) / fps
                self.play(anim, dots[i].animate.set_color(teal), run_time=motion)
                self.wait(hold, frozen_frame=False)

    # Relative ASCII paths keep TeX Live usable even in a non-ASCII workspace.
    with tempfile.TemporaryDirectory() as work, work_directory(work):
        options = dict(
            media_dir="media",
            pixel_width=height // 9 * 16,
            pixel_height=height,
            frame_rate=fps,
            background_color="#0B1626",
            format="mp4",
            renderer="cairo",
            write_to_movie=True,
            preview=False,
            disable_caching=True,
            progress_bar="none",
            verbosity="WARNING",
        )
        with m.tempconfig(options):
            scene = Derivation()
            scene.render()
            generated = Path(scene.renderer.file_writer.movie_file_path)
        with av.open(str(generated)) as movie:
            actual = sum(1 for _ in movie.decode(video=0))
        if actual != frames:
            raise RuntimeError(f"Manim rendered {actual} frames, expected {frames}.")
        with generated.open("rb") as source, dest.open("xb") as target:
            shutil.copyfileobj(source, target)
        print(json.dumps({"file": str(dest), "frames": actual, "fps": fps}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--seconds", type=float, default=6)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument(
        "--check", action="store_true", help="Validate JSON without running LaTeX."
    )
    a = parser.parse_args()
    steps = load_steps(a.input)
    if a.check:
        print(
            f"Validated syntax of {len(steps)} steps. Check mathematical claims separately."
        )
        return
    if not a.out:
        parser.error("Specify --out DIRECTORY.")
    if not (
        1 <= a.fps <= 120
        and 2 <= a.seconds <= 600
        and 180 <= a.height <= 2160
        and not a.height % 18
    ):
        parser.error(
            "Use 1–120 fps, 2–600 seconds and height 180–2160 divisible by 18."
        )
    frames = math.ceil(a.seconds * a.fps)
    if frames < 3 * len(steps):
        parser.error("Provide at least three frames per step.")
    dest = a.out.resolve() / "math.mp4"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        parser.error(f"Choose a fresh directory. File exists: {dest}")
    render(steps, dest, a.height, a.fps, frames)


if __name__ == "__main__":
    main()
