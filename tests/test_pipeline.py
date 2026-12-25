# ruff: noqa: E402 -- load scripts directly from the self-contained skill
from pathlib import Path
import json
import sys
import tempfile
import unittest
from argparse import Namespace
import numpy as np

SKILLS = Path(__file__).resolve().parents[1] / "skills"
ACADEMIC = SKILLS / "academic-video"
sys.path.insert(0, str(ACADEMIC / "scripts"))
import pca
from manim_scene import load_steps
from intake import build_index, inputs
from produce import bind
from render import check, build, timestamp


class Pipeline(unittest.TestCase):
    def test_pca_geometry(self):
        sample = pca.simulate(42)
        x, w, ratio, pr = pca.analyse(sample)
        self.assertAlmostEqual(float(ratio.sum()), 1)
        self.assertAlmostEqual(float(w @ w), 1)
        self.assertAlmostEqual(float(np.var(x @ w) / np.var(x, axis=0).sum()), ratio[0])
        self.assertAlmostEqual(ratio[0], 0.792677227502113, places=6)
        np.testing.assert_allclose(pr @ w, x @ w, atol=1e-12)
        check(pca.make_story(sample, ratio, pca.pairs2d(x, pr), True, False))
        for bad in [np.ones((5, 3)), np.eye(3), np.array([[1, np.nan, 1]] * 3)]:
            with self.assertRaises(ValueError):
                pca.analyse(bad)

    def test_csv_fit(self):
        with tempfile.TemporaryDirectory() as d:
            csv = Path(d) / "lab.csv"
            csv.write_text("a,b,c\n1,3,5\n2,6,10\n3,9,15\n", encoding="utf-8-sig")
            x = pca.load_xyz(csv, ["c", "a", "b"])
            self.assertEqual(list(x[0]), [5, 1, 3])
            self.assertAlmostEqual(pca.analyse(x)[2][0], 1)
            with self.assertRaises(ValueError):
                pca.load_xyz(csv, ["a", "a", "c"])

    def test_binding(self):
        d = ACADEMIC / "assets/example"
        a = Namespace(
            data=[d / "results.csv"],
            code=[d / "model.py"],
            paper=[d / "note.md"],
            full_text=False,
            encoding="utf-8-sig",
        )
        index = build_index(a)

        def plan():
            return json.loads((d / "plan.json").read_text(encoding="utf-8"))

        scene = bind(plan(), index, list(inputs(a)))["scenes"][2]
        self.assertEqual(scene["values"], [1.5, 1])
        self.assertIn("1.5", scene["caption"])
        bad = plan()
        bad["scenes"][0]["refs"] = ["P1:p999"]
        with self.assertRaises(ValueError):
            bind(bad, index, list(inputs(a)))
        bad = plan()
        bad["scenes"][2]["values"] = [0, 0]
        with self.assertRaises(ValueError):
            bind(bad, index, list(inputs(a)))

    def test_preview_decodes(self):
        story = dict(
            title="Test",
            theme="tech",
            scenes=[
                dict(
                    title="Run",
                    caption="Compare",
                    duration=1,
                    kind="bars",
                    labels=["A", "B"],
                    values=[-0.25, 0.25],
                    range=[-1, 1],
                )
            ],
        )
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "story.json"
            out = Path(d) / "out"
            path.write_text(json.dumps(story), encoding="utf-8")
            report = build(path, out, 960, 12)
            self.assertEqual(report["frames"], 12)
            self.assertIn(
                "00:00:01,000", (out / "captions.srt").read_text(encoding="utf-8")
            )
            with self.assertRaises(FileExistsError):
                build(path, out, 960, 12)
        story["scenes"][0]["range"] = [0, 1]
        with self.assertRaises(ValueError):
            check(story)
        self.assertEqual(timestamp(108001, 30), "01:00:00,033")

    def test_math(self):
        self.assertEqual(len(load_steps(ACADEMIC / "assets/math.json")), 4)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "bad.json"
            path.write_text(
                json.dumps({"steps": [["x"], [r"\input{example}"]]}), encoding="utf-8"
            )
            with self.assertRaises(ValueError):
                load_steps(path)

    def test_independent_packages(self):
        folders = [d for d in SKILLS.iterdir() if (d / "SKILL.md").is_file()]
        self.assertEqual(len(folders), 4)
        for d in folders:
            for file in ("scripts/render.py", "references/render.md"):
                self.assertEqual(
                    (d / file).read_bytes(), (ACADEMIC / file).read_bytes()
                )
            if d != ACADEMIC:
                check(json.loads((d / "assets/story.json").read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
