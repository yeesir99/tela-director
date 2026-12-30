from __future__ import annotations

from app.director_dialogue import (
    THRESHOLD,
    compare_lines,
    coverage,
    feed_only_lines,
    normalize,
)


def test_a_dialogue_cannot_be_assembled_from_two_feed_tags() -> None:
    rows = compare_lines(["abcd"], ["ab", "cd"])
    assert rows[0]["coverage"] == 0.0
    assert rows[0]["status"] == "MISSING"


def test_short_dialogue_can_match_inside_a_longer_feed_utterance() -> None:
    rows = compare_lines(["好。"], ["好的，我明白了。"])
    assert rows[0]["status"] == "PASS"


def test_repeated_phrases_are_counted_by_occurrence_and_order() -> None:
    planned = normalize("你到底想要" * 4)
    actual = normalize("你到底想要")
    assert coverage(planned, actual) < THRESHOLD


def test_a_feed_tag_cannot_be_reused_for_duplicate_script_lines() -> None:
    rows = compare_lines(
        ["你早就知道了。", "你早就知道了。"],
        ["你早就知道了。"],
    )
    assert [row["status"] for row in rows] == ["PASS", "MISSING"]


def test_feed_tags_must_follow_script_dialogue_order() -> None:
    rows = compare_lines(["abcd", "wxyz"], ["wxyz", "abcd"])
    assert sum(row["status"] == "PASS" for row in rows) == 1
    assert sum(row["status"] == "MISSING" for row in rows) == 1


def test_repeated_feed_tag_is_reported_as_extra() -> None:
    line = "你到底想要这个答案。"
    assert feed_only_lines([line], [line, line]) == [line]


def test_empty_feed_returns_all_planned_lines_as_missing() -> None:
    rows = compare_lines(["第一句。", "第二句。"], [])
    assert [row["status"] for row in rows] == ["MISSING", "MISSING"]
