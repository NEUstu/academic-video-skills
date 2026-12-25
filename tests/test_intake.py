"""Exercise the public CLI with isolated, synthetic materials."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


INTAKE = Path(__file__).resolve().parents[1] / "skills/academic-video/scripts/intake.py"


class IntakeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.receipt = self.root / "out/sources.json"

    def cli(self, *args, ok=True):
        result = subprocess.run(
            [sys.executable, "-X", "utf8", str(INTAKE), *args],
            cwd=self.root,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Traceback", result.stderr)
        return result

    def read(self):
        return json.loads(self.receipt.read_text(encoding="utf-8"))

    def test_sources_are_traceable_without_running_model_or_exposing_raw_rows(self):
        (self.root / "摘要.md").write_text("方法\n\n计算\n投影", encoding="utf-8-sig")
        code = self.root / "models"
        code.mkdir()
        (code / "test.py").write_text(
            "open('unexpected', 'w').close()\nclass Model:\n"
            "    @staticmethod\n    def fit():\n        pass\n",
            encoding="utf-8",
        )
        (code / ".private").mkdir()
        (code / ".private/a.py").write_text("invalid code", encoding="utf-8")
        (self.root / "结果.csv").write_text(
            '组,得分,附加值\n"private\nrow",1.25,NA\n乙,-2.0,inf\n丙,1.25,4\n',
            encoding="utf-8-sig",
        )
        args = ("--paper", "摘要.md", "--code", "models", "--data", "结果.csv")
        self.cli(*args, "--out", "out")
        self.assertFalse((self.root / "unexpected").exists())
        receipt = self.read()
        paper, model, data = receipt["sources"]
        self.assertNotIn("private", str(receipt))
        self.assertNotIn(str(self.root), str(receipt))
        excerpt = paper["segments"][1]
        self.assertEqual(
            (excerpt["ref"], excerpt["start"], excerpt["end"]), ("P1:s2", 3, 4)
        )
        self.assertEqual(excerpt["text"], "计算\n投影")
        method = model["symbols"][1]
        self.assertEqual((method["name"], method["ref"]), ("Model.fit", "C1:L3-L5"))
        self.assertEqual(data["records"], 3)
        field = data["columns"][1]
        self.assertEqual((field["min"], field["min_record"]), (-2, 2))
        self.assertEqual((field["max"], field["max_record"]), (1.25, 1))
        aux = data["columns"][2]
        self.assertEqual((aux["missing"], aux["nonfinite"], aux["numeric"]), (1, 1, 1))
        self.assertIn("D1/附加值", receipt["warnings"][0])
        self.cli(*args, "--verify", self.receipt)
        # Even a change not reflected in the numeric summary must be detected.
        with (code / "test.py").open("a", encoding="utf-8") as stream:
            stream.write("# new\n")
        self.cli(*args, "--verify", self.receipt, ok=False)
        self.cli(*args, "--out", "out", ok=False)
        self.assertEqual(receipt, self.read())

    def test_text_encoding_clipping_and_repeated_inputs(self):
        text = "结果" * 300
        (self.root / "a.tex").write_bytes(text.encode("gb18030"))
        (self.root / "b.md").write_bytes(b"second")
        args = (
            "--paper",
            "a.tex",
            "--paper",
            "./a.tex",
            "--paper",
            "b.md",
            "--encoding",
            "gb18030",
        )
        self.cli(*args, "--out", "out")
        first, second = self.read()["sources"]
        self.assertTrue(first["segments"][0]["truncated"])
        self.assertEqual(len(first["segments"][0]["text"]), 500)
        self.assertEqual(second["id"], "P2")
        self.cli(*args, "--full-text", "--out", "long")
        full = json.loads((self.root / "long/sources.json").read_text(encoding="utf-8"))
        self.assertEqual(full["sources"][0]["segments"][0]["text"], text)

    def test_malformed_inputs_do_not_produce_a_receipt(self):
        self.cli("--out", "out", ok=False)
        (self.root / "bad.py").write_text("def broken()", encoding="utf-8")
        self.cli("--code", "bad.py", "--out", "out", ok=False)
        for data in ["", "a,b\n", "a,a\n1,2", "a,b\n1", 'a,b\n"open,2']:
            with self.subTest(data=data):
                (self.root / "bad.csv").write_text(data, encoding="utf-8")
                self.cli("--data", "bad.csv", "--out", "out", ok=False)
                self.assertFalse(self.receipt.exists())

    @unittest.skipUnless(importlib.util.find_spec("pypdf"), "pypdf is optional")
    def test_pdf_keeps_empty_pages_for_visual_verification(self):
        from pypdf import PdfWriter

        writer = PdfWriter()
        for _ in range(2):
            writer.add_blank_page(width=400, height=400)
        with (self.root / "scan.pdf").open("wb") as stream:
            writer.write(stream)
        self.cli("--paper", "scan.pdf", "--out", "out")
        receipt = self.read()
        pages = receipt["sources"][0]["segments"]
        self.assertEqual([page["ref"] for page in pages], ["P1:p1", "P1:p2"])
        self.assertEqual(len(receipt["warnings"]), 2)


if __name__ == "__main__":
    unittest.main()
