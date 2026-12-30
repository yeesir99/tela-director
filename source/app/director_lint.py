"""Director-side H3 lint: legacy subset + full forest ``h3_lint.py`` + dialogue parity.

- Legacy blocking subset stays (field order, timestamps, duration, English body,
  defined labels, aspect, density, word budget, dialogue tags, freeze sentence,
  negative roots, slot consistency) so older projects/tests keep their codes.
- Full H1–H42 check is executed in-process by dynamically loading
  ``forest-laoli-h3/scripts/h3_lint.py`` (stdlib only; no subprocess so it also
  works inside a PyInstaller frozen build).  TelaDesktop's field headers are
  inline (``field: content``); they are normalized to standalone headers first.
- Dialogue parity (4-gram coverage 0.85 / 0.5) runs per shot (planned
  ``cuts[].dialogue`` vs ``<d>`` lines) and film-wide (script scenes vs all
  ``<d>`` lines) — missing/partial lines block, extra lines warn.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any
from types import ModuleType

from . import paths
from .director import DIRECTOR_MODES, MODEL_TIERS, lint_model_for, max_duration_for
from .director_dialogue import (
    MISSING_THRESHOLD,
    THRESHOLD,
    compare_lines,
    extract_feed_lines,
    feed_only_lines,
    normalize as normalize_dialogue,
    script_dialogue_lines,
    shot_planned_lines,
)

_FIELDS = (
    "subject_definitions",
    "summary",
    "retention_analysis",
    "detailed_description",
    "overall_soundscape",
    "non_diegetic_music",
)
_BASE_FIELDS = (
    "integrated_multimodal_description",
    "overall_soundscape",
    "non_diegetic_music",
)
_SHOT_RE = re.compile(r"\[Shot\s*(\d+)\]")
_TS_RE = re.compile(r"At\s+(\d{1,2}):(\d{2})\.(\d{3}),")
_TS_SEC_RE = re.compile(r"At\s+\d+(?:\.\d+)?s,")
_PICTURE_RE = re.compile(r"<Picture\s+(\d+)>")
_SUBJECT_RE = re.compile(r"<Subject\s+(\d+)>")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_DIALOGUE_RE = re.compile(r"<d>")
_DIALOGUE_PAIR_RE = re.compile(r"<d>(.*?)</d>", re.S)
_DIALOGUE_OPEN_RE = re.compile(r"<d>\s*\[[A-Za-z][A-Za-z -]*\]")
_QUOTED_RE = re.compile(r"<d>.*?</d>", re.S)
_NEGATIVE_ROOTS = (
    "no ",
    "not ",
    "never ",
    "without ",
    "don't",
    "doesn't",
    "isn't",
    "aren't",
    "nothing",
    "nobody",
    "nowhere",
    "avoid",
    "cannot",
    "can't",
    "won't",
)
_META_WORDS = (
    "the prompt",
    "this prompt",
    "the scene description",
    "this shot",
    "the camera instruction",
    "the viewer",
    "the audience",
)
_FREEZE_WORDS = ("still", "holds", "stays", "remains", "does not move", "freezes", "pause")
_ASPECTS = ("21:9", "16:9", "4:3", "1:1", "3:4", "9:16")
_H3_MODULE_CACHE: dict[str, ModuleType | Exception] = {}


def _sections(text: str, fields: tuple[str, ...] = _FIELDS) -> dict[str, str]:
    found: dict[str, str] = {}
    current = ""
    buffer: list[str] = []
    for line in str(text or "").splitlines():
        stripped = line.strip()
        head = ""
        rest = ""
        for field in fields:
            prefix = f"{field}:"
            if stripped.startswith(prefix):
                head = field
                rest = stripped[len(prefix) :].strip()
                break
        if head:
            if current:
                found[current] = "\n".join(buffer).strip()
            current = head
            buffer = [rest] if rest else []
        elif current:
            buffer.append(line)
    if current:
        found[current] = "\n".join(buffer).strip()
    return found


def _fields_for(target: str) -> tuple[str, ...]:
    return _FIELDS if target == "Ref2VA" else _BASE_FIELDS


def _body_field(target: str) -> str:
    return "detailed_description" if target == "Ref2VA" else "integrated_multimodal_description"


def _h3_normalized_text(text: str, target: str) -> str:
    """Rewrite TelaDesktop inline headers as standalone headers for h3_lint."""
    sections = _sections(text, _fields_for(target))
    if not sections:
        return str(text or "")
    return "\n\n".join(f"{key}:\n{value}".strip() for key, value in sections.items())


def _h3_lint_path(settings: dict[str, Any] | None) -> Path:
    section = settings or {}
    custom = str(section.get("skillDir") or "").strip()
    candidates: list[Path] = []
    if custom:
        candidates.append(Path(custom).expanduser() / "scripts" / "h3_lint.py")
    candidates.append(paths.director_skill_dir() / "scripts" / "h3_lint.py")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[-1]


def _load_h3_lint(settings: dict[str, Any] | None) -> tuple[ModuleType | None, str]:
    path = _h3_lint_path(settings)
    key = str(path)
    cached = _H3_MODULE_CACHE.get(key)
    if isinstance(cached, ModuleType):
        return cached, ""
    if isinstance(cached, Exception):
        return None, str(cached)
    if not path.is_file():
        err = FileNotFoundError(f"未找到 h3_lint.py：{path}")
        _H3_MODULE_CACHE[key] = err
        return None, str(err)
    try:
        spec = importlib.util.spec_from_file_location(f"_director_h3_lint_{abs(hash(key))}", path)
        if spec is None or spec.loader is None:
            raise ImportError(f"无法加载 {path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception as exc:  # noqa: BLE001 - surfaced as a blocking issue
        _H3_MODULE_CACHE[key] = exc
        return None, f"{type(exc).__name__}: {exc}"
    _H3_MODULE_CACHE[key] = module
    return module, ""


def _issue(level: str, code: str, message: str, shot_index: int = 0) -> dict[str, Any]:
    return {"level": level, "code": code, "message": message, "shotIndex": shot_index}


def _words(text: str) -> int:
    return len([word for word in re.split(r"\s+", text or "") if word])


def _h3_lint_issues(
    text: str,
    duration_s: float,
    *,
    target: str,
    aspect: str | None,
    model_tier: str,
    shot_index: int = 0,
    settings: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    module, error = _load_h3_lint(settings)
    if module is None:
        return [_issue("block", "H3_LINT_UNAVAILABLE", f"h3_lint 加载失败：{error}", shot_index)]
    prepared = _h3_normalized_text(text, target)
    try:
        report = module.check(
            prepared,
            duration_s,
            aspect=aspect or None,
            model=lint_model_for(model_tier),
        )
    except Exception as exc:  # noqa: BLE001
        return [_issue("block", "H3_LINT_ERROR", f"h3_lint 执行异常：{type(exc).__name__}: {exc}", shot_index)]
    issues: list[dict[str, Any]] = []
    for level, code, message in report.items:
        if level == "FAIL":
            issues.append(_issue("block", code, message, shot_index))
        elif level == "WARN":
            issues.append(_issue("warn", code, message, shot_index))
    return issues


def _dialogue_issues_for_shot(
    shot: dict[str, Any], body: str, shot_index: int
) -> list[dict[str, Any]]:
    planned = shot_planned_lines(shot)
    feed_lines = extract_feed_lines(body)
    issues: list[dict[str, Any]] = []
    if planned:
        haystack = "".join(normalize_dialogue(line) for line in feed_lines)
        for row in compare_lines(planned, feed_lines):
            cov = float(row["coverage"])
            if cov + 1e-9 < THRESHOLD:
                text = str(row["text"])
                issues.append(
                    _issue(
                        "block",
                        "D_DIALOGUE_MISSING",
                        f"第 {shot_index} 段台词缺失/不完整（覆盖率 {cov:.2f} < {THRESHOLD:.2f}，{row['status']}）：{text[:40]}",
                        shot_index,
                    )
                )
        for extra in feed_only_lines(planned, feed_lines):
            issues.append(
                _issue(
                    "warn",
                    "D_DIALOGUE_EXTRA",
                    f"第 {shot_index} 段投喂稿多出分镜台词：{extra[:40]}",
                    shot_index,
                )
            )
        del haystack
    elif feed_lines:
        for extra in feed_lines:
            issues.append(
                _issue(
                    "warn",
                    "D_DIALOGUE_EXTRA",
                    f"第 {shot_index} 段分镜没有台词，但投喂稿出现 <d>：{extra[:40]}",
                    shot_index,
                )
            )
    return issues


def lint_prompt(
    text: str,
    duration_s: float,
    labels: list[str] | None = None,
    *,
    target: str = "Ref2VA",
    aspect: str | None = None,
    model_tier: str = "H3",
    shot: dict[str, Any] | None = None,
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Lint one compiled prompt (six-field Ref2VA or three-field T2VA/keyframe)."""
    issues: list[dict[str, Any]] = []
    target = target if target in DIRECTOR_MODES else "Ref2VA"
    fields = _fields_for(target)
    sections = _sections(text, fields)
    if list(sections.keys()) != list(fields):
        if target == "Ref2VA":
            issues.append(_issue("block", "D_LINT_FIELDS", "六段式字段缺失或顺序不对"))
        else:
            issues.append(_issue("block", "D_LINT_FIELDS", "三字段缺失或顺序不对"))
    body = sections.get(_body_field(target), "")
    shot_numbers = [int(value) for value in _SHOT_RE.findall(body)]
    if shot_numbers[:1] != [1]:
        issues.append(_issue("block", "D_LINT_TIMESTAMP", "首镜必须是 [Shot 1]"))
    timestamps = [match for match in _TS_RE.finditer(body)]
    if timestamps:
        seconds = [int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3)) / 1000.0 for m in timestamps]
        if seconds != sorted(seconds) or any(value > float(duration_s or 0) for value in seconds):
            issues.append(_issue("block", "D_LINT_TIMESTAMP", "镜头时间戳必须递增且不超过段时长"))
    if _TS_SEC_RE.search(body):
        issues.append(_issue("block", "D_LINT_TIMESTAMP", "时间戳应写成 At MM:SS.mmm,"))
    first_marker = _SHOT_RE.search(body)
    if first_marker is not None:
        head = body[first_marker.end() : first_marker.end() + 40]
        if re.match(r"\s*At\s+\d{1,2}:\d{2}\.\d{3},", head):
            issues.append(_issue("block", "D_LINT_TIMESTAMP", "首镜不应带时间戳"))
    max_s = max_duration_for(model_tier)
    if not 4.0 <= float(duration_s or 0) <= float(max_s):
        issues.append(_issue("block", "D_LINT_DURATION", f"段时长 {duration_s}s 不在 4–{max_s} s"))
    english_body = _QUOTED_RE.sub(" ", body)
    cjk = len(_CJK_RE.findall(english_body))
    total = max(1, len(english_body))
    if cjk / total > 0.2:
        issues.append(_issue("block", "D_LINT_ENGLISH", "正文中文占比过高（台词应写在 <d> 内）"))
    defs_sec = sections.get("subject_definitions", "")
    defined = {int(value) for value in _SUBJECT_RE.findall(defs_sec)}
    if len(defined) > 9:
        issues.append(_issue("block", "D_LINT_LABEL", "Subject 定义数超过 9"))
    allowed_pictures = {
        int(label.split()[1].rstrip(">"))
        for label in (labels or [])
        if label.startswith("<Picture") and len(label.split()) > 1 and label.split()[1].rstrip(">").isdigit()
    }
    for value in {int(v) for v in _PICTURE_RE.findall(text)}:
        if labels is not None and value not in allowed_pictures:
            issues.append(_issue("block", "D_LINT_LABEL", f"引用了未提供的 <Picture {value}>"))
    for value in {int(v) for v in _SUBJECT_RE.findall(body)}:
        if value not in defined:
            issues.append(_issue("block", "D_LINT_LABEL", f"引用了未定义的 <Subject {value}>"))
    for match in _DIALOGUE_PAIR_RE.finditer(body):
        if not re.match(r"^\s*\[[A-Za-z]+\]", match.group(1) or ""):
            issues.append(_issue("block", "D_LINT_DIALOGUE", "<d> 台词缺少 [Language] 标记"))
            break
    if _DIALOGUE_RE.search(body) and len(re.findall(r"<d>", body)) != len(re.findall(r"</d>", body)):
        issues.append(_issue("block", "D_LINT_DIALOGUE", "<d> 台词标签未闭合"))
    if _DIALOGUE_RE.search(body) and not _DIALOGUE_OPEN_RE.search(body):
        issues.append(_issue("block", "D_LINT_DIALOGUE", "台词缺少 <d>[Language] … </d> 标签"))
    if not any(word in body.lower() for word in _FREEZE_WORDS):
        issues.append(_issue("warn", "D_LINT_FREEZE", "末镜缺少维持/定格句"))
    markers = [match.start() for match in _SHOT_RE.finditer(body)]
    if markers:
        chunks = [
            body[markers[index] : (markers[index + 1] if index + 1 < len(markers) else len(body))]
            for index in range(len(markers))
        ]
    else:
        chunks = [body]
    word_counts = [_words(chunk) for chunk in chunks]
    longest = max(word_counts) if word_counts else 0
    if longest > 160:
        issues.append(_issue("block", "D_LINT_WORDS", f"单镜正文严重超长（{longest} 词 > 160）"))
    elif longest > 100:
        issues.append(_issue("warn", "D_LINT_WORDS", f"单镜正文偏长（{longest} 词 > 100；建议 ≤80）"))
    elif longest > 70:
        issues.append(_issue("warn", "D_LINT_WORDS", f"单镜正文偏长（{longest} 词 > 70）"))
    lowered = body.lower()
    for root in _NEGATIVE_ROOTS:
        if root in lowered:
            issues.append(_issue("warn", "D_LINT_ROOT", f"正文出现否定词根：{root.strip()}"))
            break
    for word in _META_WORDS:
        if word in lowered:
            issues.append(_issue("warn", "D_LINT_ROOT", f"正文出现元描述词：{word}"))
            break
    issues.extend(
        _h3_lint_issues(
            text,
            float(duration_s or 0),
            target=target,
            aspect=aspect,
            model_tier=model_tier,
            settings=settings,
        )
    )
    if shot is not None:
        issues.extend(_dialogue_issues_for_shot(shot, body, int(shot.get("index") or 0)))
    fails = [item for item in issues if item["level"] == "block"]
    warns = [item for item in issues if item["level"] == "warn"]
    return {"issues": issues, "fails": fails, "warns": warns}


def _labels_for_shot(
    mode: str, items: list[dict[str, Any]], shot: dict[str, Any], index: int, issues: list[dict[str, Any]]
) -> list[str]:
    if mode == "T2VA":
        return []
    if mode == "Ref2VA":
        with_slot = sorted([item for item in items if item.get("slot")], key=lambda item: int(item["slot"]))
        return [f"<Picture {int(item['slot'])}>" for item in with_slot]
    from .director_prompt import frame_anchor_assets

    anchors = frame_anchor_assets(mode, items, shot)
    first, last = anchors.get("first"), anchors.get("last")
    if mode == "I2VA" and first is None:
        issues.append(_issue("block", "D_LINT_FRAME_ANCHOR", "I2VA 模式缺少首帧锚点（role=frame, anchor=first）", index))
        return []
    if mode == "L2VA" and last is None:
        issues.append(_issue("block", "D_LINT_FRAME_ANCHOR", "L2VA 模式缺少尾帧锚点（role=frame, anchor=last）", index))
        return []
    if mode == "FL2VA" and (first is None or last is None):
        issues.append(_issue("block", "D_LINT_FRAME_ANCHOR", "FL2VA 模式缺少首帧和/或尾帧锚点", index))
        return []
    if mode == "I2VA":
        return ["<Picture 1>"] if first else []
    if mode == "L2VA":
        return ["<Picture 1>"] if last else []
    labels: list[str] = []
    if first:
        labels.append("<Picture 1>")
    if last:
        labels.append("<Picture 2>")
    return labels


def lint_project(project: dict[str, Any], settings: dict[str, Any] | None = None) -> dict[str, Any]:
    """Lint every shot (mode-aware), film-wide slots, H34/H37/H38 and dialogue parity."""
    g0 = project.get("g0") if isinstance(project.get("g0"), dict) else {}
    mode = str(g0.get("mode") or "Ref2VA")
    model_tier = str(g0.get("modelTier") or "H3")
    items = [item for item in ((project.get("assets") or {}).get("items") or []) if isinstance(item, dict)]
    with_slot = sorted([item for item in items if item.get("slot")], key=lambda item: int(item["slot"]))
    aspect = str(g0.get("aspect") or "")
    issues: list[dict[str, Any]] = []
    if aspect not in _ASPECTS:
        issues.append(_issue("block", "D_LINT_ASPECT", f"全片画幅不合法：{aspect or '(空)'}"))
    if mode not in DIRECTOR_MODES:
        issues.append(_issue("block", "D_LINT_MODE", f"G0 模式不合法：{mode}"))
        mode = "Ref2VA"
    if model_tier not in MODEL_TIERS:
        issues.append(_issue("block", "D_LINT_MODEL", f"G0 模型档不合法：{model_tier}"))
        model_tier = "H3"
    if mode == "Ref2VA" and not with_slot:
        issues.append(_issue("block", "D_LINT_SLOT", "Ref2VA 模式没有可挂的图槽资产"))
    expected_slots = {f"{int(item['slot']):02d}" for item in with_slot}
    normalized_segments: list[tuple[str, str]] = []
    all_feed_lines: list[str] = []
    for shot in project.get("shots") or []:
        if not isinstance(shot, dict):
            continue
        index = int(shot.get("index") or 0)
        text = str((shot.get("prompt") or {}).get("text") or "")
        labels = _labels_for_shot(mode, items, shot, index, issues)
        result = lint_prompt(
            text,
            float(shot.get("durationS") or 0),
            labels,
            target=mode,
            aspect=aspect,
            model_tier=model_tier,
            shot=shot,
            settings=settings,
        )
        for item in result["issues"]:
            item["shotIndex"] = index
            issues.append(item)
        if mode == "Ref2VA":
            for value in re.findall(r"<Picture\s+(\d+)>", text):
                slot = f"{int(value):02d}"
                if slot not in expected_slots:
                    issues.append(_issue("block", "D_LINT_SLOT", f"<Picture {value}> 不在已挂图槽内", index))
        cuts = len([c for c in (shot.get("cuts") or []) if isinstance(c, dict)])
        if cuts and not 1 <= cuts <= 8:
            issues.append(_issue("warn", "D_LINT_DENSITY", f"段内镜数 {cuts} 超出 1–8", index))
        if text.strip():
            normalized_segments.append((f"段{index:02d}", _h3_normalized_text(text, mode)))
            all_feed_lines.extend(extract_feed_lines(text))

    # Multi-segment checks (H34 slot consistency / H37-38 episode dialogue shape).
    module, error = _load_h3_lint(settings)
    if module is None:
        issues.append(_issue("block", "H3_LINT_UNAVAILABLE", f"h3_lint 加载失败：{error}"))
    elif len(normalized_segments) >= 2:
        combined = "\n\n".join(seg for _label, seg in normalized_segments)
        try:
            segments = module.split_multi_segments(combined)
            if len(segments) > 1:
                slot_errors = module.check_cross_segment_slots(segments)
                if slot_errors:
                    for err in slot_errors:
                        issues.append(_issue("block", "H34", str(err)))
                h37, h38 = module.check_episode_dialogue_metrics(segments)
                for code, result in (("H37", h37), ("H38", h38)):
                    if result and result[0] == "warn":
                        issues.append(_issue("warn", code, str(result[1])))
        except Exception as exc:  # noqa: BLE001
            issues.append(_issue("block", "H3_LINT_ERROR", f"多段合稿机检异常：{type(exc).__name__}: {exc}"))

    # Film-wide dialogue parity: script scenes vs every compiled <d> line.
    script_lines = script_dialogue_lines(project)
    if script_lines:
        rows = compare_lines(script_lines, all_feed_lines)
        for row in rows:
            cov = float(row["coverage"])
            if cov + 1e-9 < THRESHOLD:
                issues.append(
                    _issue(
                        "block",
                        "D_DIALOGUE_SCRIPT",
                        f"剧本台词未完整进入投喂稿（覆盖率 {cov:.2f} < {THRESHOLD:.2f}，{row['status']}）：{str(row['text'])[:40]}",
                    )
                )
        extras = feed_only_lines(script_lines, all_feed_lines)
        if extras:
            sample = " / ".join(item[:24] for item in extras[:4])
            issues.append(
                _issue(
                    "warn",
                    "D_DIALOGUE_EXTRA",
                    f"投喂稿出现 {len(extras)} 句剧本外台词（上游覆盖率 < {MISSING_THRESHOLD:.2f}）：{sample}",
                )
            )
    fails = [item for item in issues if item["level"] == "block"]
    warns = [item for item in issues if item["level"] == "warn"]
    return {"issues": issues, "fails": fails, "warns": warns}