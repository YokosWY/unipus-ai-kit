"""纯逻辑单元测试（不依赖浏览器）。运行：python -m unittest discover -s tests"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from unipus_ai.iwrite.writer import Essay, EssayRequest, _parse_essay, generate_essay  # noqa: E402
from unipus_ai.prompts import choice_prompt, essay_prompt  # noqa: E402
from unipus_ai.u_campus.course import Leaf, Progress, load_manifest  # noqa: E402


class TestManifest(unittest.TestCase):
    def test_load_example(self):
        leaves = load_manifest(ROOT / "examples" / "manifest.example.tsv")
        self.assertEqual(len(leaves), 5)
        self.assertEqual(leaves[0].id, "leaf-001")
        self.assertIn("text-learn", leaves[0].types)


class TestProgress(unittest.TestCase):
    def test_mark_and_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "progress.json"
            progress = Progress(path)
            leaf = Leaf(id="x", unit="Unit 1", name="Task", types=["text-learn"])
            self.assertFalse(progress.is_done(leaf))
            progress.mark(leaf, "done", "ok")
            self.assertTrue(progress.is_done(leaf))
            rows = progress.summary()
            self.assertEqual(rows[0]["done"], 1)
            self.assertEqual(rows[0]["total"], 1)


class TestEssayParsing(unittest.TestCase):
    def test_parse_title_body(self):
        title, body = _parse_essay("TITLE: My Title\nBODY:\nFirst paragraph.\n\nSecond paragraph.")
        self.assertEqual(title, "My Title")
        self.assertIn("First paragraph.", body)

    def test_word_count(self):
        essay = Essay(title="T", body="one two three four five")
        self.assertEqual(essay.word_count, 5)

    def test_prompt_contains_topic(self):
        prompt = essay_prompt("My Topic", "150 words", 150, "advanced")
        self.assertIn("My Topic", prompt)
        self.assertIn("150", prompt)
        self.assertIn("TITLE:", prompt)

    def test_choice_prompt_json_shape(self):
        prompt = choice_prompt("Q", ["A1", "B1"], "context")
        self.assertIn('"answer"', prompt)


if __name__ == "__main__":
    unittest.main()
