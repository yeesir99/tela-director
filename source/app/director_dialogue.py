"""H3 台词完整性对照（4-gram 覆盖率）——TelaDesktop 内置版。

移植自 `tela-director/scripts/dialogue_diff.py`（阈值 0.85 / 0.5）：
- 上游：分镜段 `cuts[].dialogue[].text` 逐段对照；剧本 `scenes[].text` 里的
  带引号行或「角色：台词」行做全片汇总对照。
- 下游：H3 投喂稿里的 `<d>[Language] …</d>`（去语言标签）。
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable

THRESHOLD = 0.85
MISSING_THRESHOLD = 0.5

_QUOTE_RE = re.compile(r"[“\"]([^“”\"]+)[”\"]")
_FEED_D_RE = re.compile(r"<d>(.*?)</d>", re.IGNORECASE | re.DOTALL)
_LANG_TAG_RE = re.compile(r"^\s*\[[^\]]{1,24}\]\s*")
_LABELED_RE = re.compile(r"^\s*([^\s：:]{1,16})\s*[：:]\s*(.+)$")
_LEAD_DIRECTION_RE = re.compile(r"^(?:[（(][^）)]{1,24}[）)]\s*)+")
_NONE_VALUES = {"无", "無", "none", "n/a", "na", "-", "—", ""}
_SKIP_LABELS = {"场景", "时间", "地点", "画面", "镜头", "字幕", "备注", "环境", "音乐", "音效", "注", "说明"}


def normalize(text: str) -> str:
    """NFKC → 只留字母/数字（含 CJK）→ 小写。标点、空白、符号全部去掉。"""
    text = unicodedata.normalize("NFKC", str(text or ""))
    return "".join(ch.lower() for ch in text if ch.isalnum())


def ngrams(text: str, n: int = 4) -> list[str]:
    if not text:
        return []
    if len(text) < n:
        return [text]
    return [text[i : i + n] for i in range(len(text) - n + 1)]


def coverage(line_norm: str, actual_norm: str) -> float:
    """按顺序计算 line 在单条实际台词中的 4-gram 覆盖率。

    使用 LCS 而不是集合存在性匹配：重复片段必须按出现次数匹配，
    且不能通过重排片段获得满分。调用方不得把不同 <d> 标签拼成一条文本。
    """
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

    # Two-row LCS keeps memory linear in the observed utterance length.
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


def status_for(cov: float, threshold: float = THRESHOLD, missing_threshold: float = MISSING_THRESHOLD) -> str:
    if cov >= threshold:
        return "PASS"
    if cov >= missing_threshold:
        return "PARTIAL"
    return "MISSING"


def extract_feed_lines(text: str) -> list[str]:
    """从 H3 投喂稿里抽 <d>…</d> 台词（去掉 [Language] 标签）。"""
    out: list[str] = []
    for match in _FEED_D_RE.finditer(str(text or "")):
        inner = _LANG_TAG_RE.sub("", match.group(1).strip()).strip()
        if inner:
            out.append(inner)
    return out


def _speaker_matches(label: str, speakers: Iterable[str] | None) -> bool:
    if speakers is None:
        return True
    label = label.strip()
    for name in speakers:
        name = str(name or "").strip()
        if not name or name == label:
            if name == label:
                return True
            continue
        # 群演个体（差役甲 / 侍卫乙）归属到群像或同名角色资产。
        if len(name) >= 2 and (label.startswith(name) or name.startswith(label)):
            return True
    return False


def extract_script_lines(text: str, speakers: Iterable[str] | None = None) -> list[str]:
    """从剧本场次正文里抽台词（带引号行 / 「角色：台词」行 / 台词：行）。

    ``speakers`` 提供时，无引号的「角色：台词」只认角色名命中（或前缀匹配）的行，
    避免把「他低头：心想」这类动作说明误当台词。
    """
    speaker_list = list(speakers) if speakers is not None else None
    out: list[str] = []
    for raw in str(text or "").splitlines():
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
                tail = re.split(r"[：:]", body)[-1].strip()
                if tail and tail.lower() not in _NONE_VALUES:
                    candidates.append(tail)
        else:
            quotes = _QUOTE_RE.findall(line)
            if quotes:
                candidates.extend(quotes)
            else:
                labeled = _LABELED_RE.match(line)
                if labeled:
                    label, body = labeled.group(1).strip(), labeled.group(2).strip()
                    if label not in _SKIP_LABELS and _speaker_matches(label, speaker_list):
                        body = _LEAD_DIRECTION_RE.sub("", body).strip()
                        if body and body.lower() not in _NONE_VALUES:
                            candidates.append(body)
        for candidate in candidates:
            candidate = candidate.strip()
            if candidate and candidate.lower() not in _NONE_VALUES:
                out.append(candidate)
    return out


def _align_lines(
    planned: list[str], actual: list[str]
) -> tuple[list[float], set[int]]:
    """Align utterances one-to-one and in order; never reuse an actual <d> tag."""
    planned_norm = [normalize(item) for item in planned]
    actual_norm = [normalize(item) for item in actual]
    pair_scores = [
        [coverage(want, got) for got in actual_norm]
        for want in planned_norm
    ]
    n, m = len(planned_norm), len(actual_norm)
    scores = [[0.0] * (m + 1) for _ in range(n + 1)]
    counts = [[0] * (m + 1) for _ in range(n + 1)]
    # 1=skip planned, 2=skip actual, 3=match
    choices = [[0] * (m + 1) for _ in range(n + 1)]

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            best = (scores[i - 1][j], counts[i - 1][j])
            choice = 1

            skip_actual = (scores[i][j - 1], counts[i][j - 1])
            if skip_actual > best:
                best, choice = skip_actual, 2

            pair_score = pair_scores[i - 1][j - 1]
            if pair_score >= MISSING_THRESHOLD:
                match = (
                    scores[i - 1][j - 1] + pair_score,
                    counts[i - 1][j - 1] + 1,
                )
                if match > best:
                    best, choice = match, 3

            scores[i][j], counts[i][j] = best
            choices[i][j] = choice

    planned_coverage = [0.0] * n
    used_actual: set[int] = set()
    i, j = n, m
    while i > 0 or j > 0:
        choice = choices[i][j] if i >= 0 and j >= 0 else 0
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


def compare_lines(planned: list[str], actual: list[str]) -> list[dict[str, Any]]:
    """逐句对照；每个 <d> 只能对应一条上游台词，且顺序必须一致。"""
    aligned, _used_actual = _align_lines(planned, actual)
    rows: list[dict[str, Any]] = []
    for idx, text in enumerate(planned, start=1):
        norm = normalize(text)
        cov = aligned[idx - 1]
        rows.append(
            {
                "index": idx,
                "text": text,
                "normalized": norm,
                "coverage": round(cov, 4),
                "status": status_for(cov),
            }
        )
    return rows


def feed_only_lines(planned: list[str], actual: list[str]) -> list[str]:
    """返回没有一对一匹配到上游台词的下游 <d>。"""
    _aligned, used_actual = _align_lines(planned, actual)
    return [text for index, text in enumerate(actual) if index not in used_actual]


def shot_planned_lines(shot: dict[str, Any]) -> list[str]:
    """分镜段下游提示词应覆盖的台词（cuts[].dialogue[].text）。"""
    lines: list[str] = []
    for cut in shot.get("cuts") or []:
        if not isinstance(cut, dict):
            continue
        for line in cut.get("dialogue") or []:
            if not isinstance(line, dict):
                continue
            text = str(line.get("text") or "").strip()
            if text:
                lines.append(text)
    return lines


def script_scene_texts(project: dict[str, Any]) -> list[str]:
    script = project.get("script") if isinstance(project.get("script"), dict) else {}
    texts: list[str] = []
    for episode in script.get("episodes") or []:
        if not isinstance(episode, dict):
            continue
        for scene in episode.get("scenes") or []:
            if isinstance(scene, dict) and str(scene.get("text") or "").strip():
                texts.append(str(scene.get("text") or ""))
    return texts


def script_dialogue_lines(project: dict[str, Any]) -> list[str]:
    """全片剧本台词：优先角色资产名做 speaker 过滤。"""
    items = [item for item in ((project.get("assets") or {}).get("items") or []) if isinstance(item, dict)]
    speakers = [
        str(item.get("name") or "").strip()
        for item in items
        if str(item.get("role") or "") == "character" and str(item.get("name") or "").strip()
    ]
    lines: list[str] = []
    for text in script_scene_texts(project):
        lines.extend(extract_script_lines(text, speakers=speakers or None))
    return lines