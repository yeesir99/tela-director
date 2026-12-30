#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dialogue_diff.py 的最小自测（unittest，无第三方依赖）。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dialogue_diff as dd  # noqa: E402


class TestDialogueDiff(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(dd.normalize("你到底想怎么样。 "), "你到底想怎么样")

    def test_extract_script_lines(self):
        text = '台词：苏念（平静）："你到底想怎么样。"\n台词：无\n苏念：“好。”\n普通的一行\n'
        self.assertEqual(dd.extract_script_lines(text), ["你到底想怎么样。", "好。"])

    def test_extract_feed_lines(self):
        text = "<d>[Chinese] 你好。</d>\n<d>[English] Hello.</d>"
        self.assertEqual(dd.extract_feed_lines(text), ["你好。", "Hello."])

    def test_coverage(self):
        self.assertEqual(dd.coverage(dd.normalize("你好世界"), dd.normalize("你好世界啊")), 1.0)
        self.assertLess(dd.coverage(dd.normalize("完全不同"), dd.normalize("你好世界")), 0.5)

    def test_examples_pass(self):
        root = Path(__file__).resolve().parent.parent
        r = dd.run(root / "examples" / "script_sample.md", root / "examples" / "feed_sample.md", 0.85, 0.5)
        self.assertTrue(r["ok"])
        self.assertEqual(r["summary"]["total"], 2)


if __name__ == "__main__":
    unittest.main()
