#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dialogue_diff.py — H3 投喂稿台词完整性对照（4-gram 覆盖率）

思路来自 manju-laoli-skill 的 scripts/script_feed_diff.py，改为读取 H3 六段式投喂稿的
<d>…</d> 对白（MiniMax H3 的台词标记）。

用法:
    python dialogue_diff.py --script <上游稿.md> --feed <H3投喂稿.md>
    python dialogue_diff.py --script ... --feed ... --json
    python dialogue_diff.py --script ... --feed ... --threshold 0.85

上游稿台词提取:
    - 带引号的行: 角色：“台词” / 角色："台词" / 台词：角色（语气）："台词"
    - 以「台词：」开头的行: 取冒号后的引号内容；没引号就取整段（"无" 会被跳过）
投喂稿台词提取:
    - <d>…</d> 内的文字（去掉开头的 [Chinese] 等语言标签）
判定:
    - 4-gram 覆盖率 >= threshold          -> PASS
    - >= missing_threshold 且 < threshold -> PARTIAL
    - < missing_threshold                -> MISSING
退出码:
    0  全部 PASS
    1  有 PARTIAL 或 MISSING
    2  输入问题（文件读不到等）

纯标准库，Python 3.9+。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

VERSION = "0.1.0"

_QUOTE_RE = re.compile(r"[“\"]([^“”\"]+)[”\"]")
_FEED_D_RE = re.compile(r"<d>(.*?)</d>", re.IGNORECASE | re.DOTALL)
_LANG_TAG_RE = re.compile(r"^\s*\[[^\]]{1,24}\]\s*")
_NONE_VALUES = {"无", "無", "none", "n/a", "na", "-", "—", ""}


def normalize(text: str) -> str:
    """NFKC -> 只留字母/数字（含 CJK）-> 小写。标点、空白、符号全部去掉。"""
    text = unicodedata.normalize("NFKC", text)
    return "".join(ch.lower() for ch in text if ch.isalnum())


def ngrams(text: str, n: int = 4) -> list[str]:
    if not text:
        return []
    if len(text) < n:
        return [text]
    return [text[i : i + n] for i in range(len(text) - n + 1)]


def coverage(line_norm: str, actual_norm: str) -> float:
    """按顺序计算 line 在单条实际台词中的 4-gram 覆盖率。"""
    if not line_norm:
        return 1.0
    # Preserve substring matching for very short utterances while still
    # counting repeated characters and respecting their order.
    if len(line_norm) < 4:
        expected = list(line_norm)
        observed = list(actual_norm)
    else:
        expected = ngrams(line_norm, 4)
        observed = ngrams(actual_norm, 4)
    if not observed:
        return 0.0
    previous = [0] * (len(observed) + 1)
    for expected_gram in expected:
        current = [0]
        for index, observed_gram in enumerate(observed, start=1):
            if expected_gram == observed_gram:
                current.append(previous[index - 1] + 1)
            else:
                current.append(max(previous[index], current[-1]))
        previous = current
    return previous[-1] / len(expected)


def _align_lines(planned: list[str], actual: list[str], missing_threshold: float) -> tuple[list[float], set[int]]:
    """按顺序一对一匹配台词；一个 <d> 不能重复匹配多条上游台词。"""
    planned_norm = [normalize(item) for item in planned]
    actual_norm = [normalize(item) for item in actual]
    pair_scores = [[coverage(want, got) for got in actual_norm] for want in planned_norm]
    n, m = len(planned_norm), len(actual_norm)
    scores = [[0.0] * (m + 1) for _ in range(n + 1)]
    counts = [[0] * (m + 1) for _ in range(n + 1)]
    choices = [[0] * (m + 1) for _ in range(n + 1)]

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            best = (scores[i - 1][j], counts[i - 1][j])
            choice = 1
            skip_actual = (scores[i][j - 1], counts[i][j - 1])
            if skip_actual > best:
                best, choice = skip_actual, 2
            pair_score = pair_scores[i - 1][j - 1]
            if pair_score >= missing_threshold:
                match = (scores[i - 1][j - 1] + pair_score, counts[i - 1][j - 1] + 1)
                if match > best:
                    best, choice = match, 3
            scores[i][j], counts[i][j] = best
            choices[i][j] = choice

    planned_coverage = [0.0] * n
    used_actual: set[int] = set()
    i, j = n, m
    while i > 0 or j > 0:
        choice = choices[i][j]
        if i > 0 and j > 0 and choice == 3:
            planned_coverage[i - 1] = pair_scores[i - 1][j - 1]
            used_actual.add(j - 1)
            i -= 1
            j -= 1
        elif j > 0 and (i == 0 or choice == 2):
            j -= 1
        elif i > 0:
            i -= 1
        else:
            break
    return planned_coverage, used_actual


def compare_lines(
    planned: list[str], actual: list[str], threshold: float, missing_threshold: float
) -> list[dict]:
    aligned, _used_actual = _align_lines(planned, actual, missing_threshold)
    rows = []
    for index, text in enumerate(planned, start=1):
        cov = aligned[index - 1]
        status = "PASS" if cov >= threshold else "PARTIAL" if cov >= missing_threshold else "MISSING"
        rows.append({
            "index": index,
            "text": text,
            "normalized": normalize(text),
            "coverage": round(cov, 4),
            "status": status,
        })
    return rows


def extract_script_lines(text: str) -> list[str]:
    """从上游分镜稿 / 剧本里抽台词（去引号，保留原文）。"""
    out: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        candidates: list[str] = []

        if "台词" in line:
            body = line.split("台词", 1)[1].lstrip("：: 　\t")
            quotes = _QUOTE_RE.findall(body)
            if quotes:
                candidates.extend(quotes)
            elif body and body.strip().lower() not in _NONE_VALUES:
                # 没有引号的 台词：角色：内容 —— 取最后一个冒号后的文本
                tail = re.split(r"[：:]", body)[-1].strip()
                if tail and tail.lower() not in _NONE_VALUES:
                    candidates.append(tail)
        else:
            candidates.extend(_QUOTE_RE.findall(line))

        for c in candidates:
            c = c.strip()
            if c and c.lower() not in _NONE_VALUES:
                out.append(c)
    return out


def extract_feed_lines(text: str) -> list[str]:
    """从 H3 投喂稿里抽 <d>…</d> 台词（去掉 [Language] 标签）。"""
    out: list[str] = []
    for m in _FEED_D_RE.finditer(text):
        inner = _LANG_TAG_RE.sub("", m.group(1).strip()).strip()
        if inner:
            out.append(inner)
    return out


def run(script_path: Path, feed_path: Path, threshold: float, missing_threshold: float) -> dict:
    script_text = script_path.read_text(encoding="utf-8-sig")
    feed_text = feed_path.read_text(encoding="utf-8-sig")

    script_lines = extract_script_lines(script_text)
    feed_lines = extract_feed_lines(feed_text)

    rows = compare_lines(script_lines, feed_lines, threshold, missing_threshold)
    _aligned, used_actual = _align_lines(script_lines, feed_lines, missing_threshold)
    feed_only = [text for index, text in enumerate(feed_lines) if index not in used_actual]

    summary = {
        "total": len(rows),
        "pass": sum(1 for r in rows if r["status"] == "PASS"),
        "partial": sum(1 for r in rows if r["status"] == "PARTIAL"),
        "missing": sum(1 for r in rows if r["status"] == "MISSING"),
    }
    ok = summary["partial"] == 0 and summary["missing"] == 0
    return {
        "tool": "dialogue_diff",
        "version": VERSION,
        "script": str(script_path),
        "feed": str(feed_path),
        "threshold": threshold,
        "missing_threshold": missing_threshold,
        "feed_dialogue_count": len(feed_lines),
        "summary": summary,
        "ok": ok,
        "lines": rows,
        "feed_only": feed_only,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="H3 投喂稿台词完整性对照（4-gram 覆盖率）")
    ap.add_argument("--script", required=True, help="上游分镜稿 / 剧本 .md")
    ap.add_argument("--feed", required=True, help="H3 投喂稿 .md（含 <d>…</d>）")
    ap.add_argument("--threshold", type=float, default=0.85, help="PASS 阈值（默认 0.85）")
    ap.add_argument("--missing-threshold", type=float, default=0.5, help="MISSING 阈值（默认 0.5）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--version", action="version", version=VERSION)
    args = ap.parse_args(argv)

    sp, fp = Path(args.script), Path(args.feed)
    try:
        result = run(sp, fp, args.threshold, args.missing_threshold)
    except OSError as e:
        print(f"输入错误: {e}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        s = result["summary"]
        print(f"dialogue_diff {VERSION}")
        print(f"  上游稿: {sp}")
        print(f"  投喂稿: {fp}")
        print(f"  上游台词 {s['total']} 句 | 投喂稿 <d> {result['feed_dialogue_count']} 句")
        print("")
        for r in result["lines"]:
            print(f"[{r['status']:<2}] {r['coverage']:.2f}  {r['text']}")
        if result["feed_only"]:
            print("")
            print("投喂稿里多出来的 <d> 台词（上游稿未找到对应）：")
            for t in result["feed_only"]:
                print(f"  - {t}")
        print("")
        print(f"结果: PASS {s['pass']} / PARTIAL {s['partial']} / MISSING {s['missing']}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
