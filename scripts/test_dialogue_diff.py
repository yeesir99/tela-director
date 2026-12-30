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


    def test_dialogue_tags_do_not_join_across_boundaries(self):
        rows = dd.compare_lines(["abcd"], ["ab", "cd"], 0.85, 0.5)
        self.assertEqual(rows[0]["coverage"], 0.0)
        self.assertEqual(rows[0]["status"], "MISSING")

    def test_short_dialogue_can_match_inside_a_longer_feed_utterance(self):
        rows = dd.compare_lines(["好。"], ["好的，我明白了。"], 0.85, 0.5)
        self.assertEqual(rows[0]["status"], "PASS")

    def test_repeated_ngrams_require_repeated_occurrences(self):
        planned = dd.normalize("你到底想要" * 4)
        actual = dd.normalize("你到底想要")
        self.assertLess(dd.coverage(planned, actual), 0.85)

    def test_one_feed_tag_cannot_satisfy_duplicate_planned_lines(self):
        rows = dd.compare_lines(
            ["你早就知道了。", "你早就知道了。"],
            ["你早就知道了。"],
            0.85,
            0.5,
        )
        self.assertEqual([row["status"] for row in rows], ["PASS", "MISSING"])

    def test_dialogue_order_is_preserved(self):
        rows = dd.compare_lines(["abcd", "wxyz"], ["wxyz", "abcd"], 0.85, 0.5)
        self.assertEqual(sum(row["status"] == "PASS" for row in rows), 1)

    def test_duplicate_feed_tag_is_reported_as_extra(self):
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            script = root / "script.md"
            feed = root / "feed.md"
            script.write_text('苏念：“你到底想要这个答案。”\\n', encoding="utf-8")
            feed.write_text(
                '<d>[Chinese] 你到底想要这个答案。</d>\\n'
                '<d>[Chinese] 你到底想要这个答案。</d>\\n',
                encoding="utf-8",
            )
            result = dd.run(script, feed, 0.85, 0.5)
            self.assertEqual(result["summary"]["pass"], 1)
            self.assertEqual(result["feed_only"], ["你到底想要这个答案。"])

    def test_examples_pass(self):
        root = Path(__file__).resolve().parent.parent
        r = dd.run(root / "examples" / "script_sample.md", root / "examples" / "feed_sample.md", 0.85, 0.5)
        self.assertTrue(r["ok"])
        self.assertEqual(r["summary"]["total"], 2)


if __name__ == "__main__":
    unittest.main()
