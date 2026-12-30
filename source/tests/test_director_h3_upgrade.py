"""Coverage for the six H3 upgrades: h3_lint gate, all 22 forest references,
G0 locks (5 modes / 3 model tiers / M1-M2 / space anchor), 24 style cards,
group assets and dialogue parity."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest

from app import director_lint, director_prompt, directorservice, directorspec, mvmedia, paths
from app.director import (
    DIRECTOR_MODES,
    DURATION_TIERS_BY_MODEL,
    DirectorError,
    DirectorStore,
    normalize_assets,
    normalize_g0,
)
from app.director_dialogue import extract_feed_lines, extract_script_lines, script_dialogue_lines
from app.director_styles import STYLE_CARDS, render_reference_markdown, style_card_choices, style_sentence
from app.directorservice import DirectorService

STYLE_GUARD = "clean uncaptioned raw cinema footage, text-free visual frame. "
DEFAULT_STYLE = (
    STYLE_GUARD
    + "Cinematic realism, shallow depth of field, fine film grain, low-key warm light, 35mm."
)
BODY_NO_DIALOGUE = (
    "[Shot 1] Medium shot, 45-degree side angle, static; a man in his early thirties with short "
    "black hair sits behind a wooden desk with his forearms resting on the tabletop, facing "
    "screen-left toward a heavy curtain. Warm window light comes from screen-right and dust drifts "
    "in the air. He sits upright and stays in place; the wooden desk stays in place, and the "
    "movement stops and the picture holds still."
)
BODY_DIALOGUE = (
    "[Shot 1] Medium shot, 45-degree side angle, static; a man in his early thirties with short "
    "black hair sits behind a wooden desk with his forearms resting on the tabletop, facing "
    "screen-left toward a heavy curtain. He turns his head and says in a low voice: "
    "<d>[Chinese] 你早就知道了。</d> He stays in place; the wooden desk stays in place, and the "
    "movement stops and the picture holds still."
)


def _ref2va_text(*, style: str = DEFAULT_STYLE, body: str = BODY_NO_DIALOGUE, defs: str = "") -> str:
    definitions = defs or "<Subject 1> is the man in <Picture 1>: short black hair, grey jacket."
    return (
        "subject_definitions:\n"
        f"{definitions}\n\n"
        "summary:\n"
        "reference generation — He sits behind a desk.\n\n"
        "retention_analysis:\n"
        "<Subject 1> (image): fully_preserved.\n\n"
        "detailed_description:\n"
        f"{style}\n{body}\n\n"
        "overall_soundscape:\n"
        "Quiet room tone, a clock ticks softly.\n\n"
        "non_diegetic_music:\n"
        "N/A"
    )


def _three_field_text(*, style: str = DEFAULT_STYLE, body: str = BODY_NO_DIALOGUE) -> str:
    return (
        "integrated_multimodal_description:\n"
        f"{style}\n{body}\n\n"
        "overall_soundscape:\n"
        "Quiet room tone, a clock ticks softly.\n\n"
        "non_diegetic_music:\n"
        "N/A"
    )


def _asset(
    asset_id: str = "a1",
    *,
    slot: int | None = 1,
    role: str = "character",
    name: str = "顾深",
    definition: str = "The man in Picture 1: short black hair, grey jacket.",
    prompt: str = "Three panels",
    text_only: bool = False,
    image_path: str = "",
    anchor: str = "",
) -> dict[str, Any]:
    return {
        "id": asset_id,
        "slot": None if text_only else slot,
        "role": role,
        "name": name,
        "seed": 7,
        "prompt": "" if text_only else prompt,
        "definition": definition,
        "textOnly": text_only,
        "anchor": anchor,
        "status": "text-only" if text_only else ("rendered" if image_path else "pending"),
        "image": {"raw": "", "path": image_path, "width": 0, "height": 0, "scale": 2},
    }


def _project(
    *,
    mode: str = "Ref2VA",
    style_card: str = "",
    language: str = "zh",
    model_tier: str = "H3",
    duration: float = 8.0,
    assets: list[dict[str, Any]] | None = None,
    prompt_text: str = "",
    cuts: list[dict[str, Any]] | None = None,
    anchor_ids: list[str] | None = None,
    script: dict[str, Any] | None = None,
) -> dict[str, Any]:
    items = assets if assets is not None else [_asset()]
    if not prompt_text:
        prompt_text = _ref2va_text() if mode == "Ref2VA" else _three_field_text()
    g0 = {
        "mode": mode,
        "modelTier": model_tier,
        "aspect": "9:16",
        "durationTier": int(duration),
        "styleBase": "BASE_LIVE",
        "styleCard": style_card,
        "assetMode": "M2" if mode == "Ref2VA" else "M1",
        "seam": "hard-cut",
        "language": language,
    }
    shot = {
        "index": 1,
        "title": "段1",
        "durationS": duration,
        "subjectIds": [items[0]["id"]] if items else [],
        "anchorIds": anchor_ids or [],
        "cuts": cuts
        if cuts is not None
        else [
            {
                "n": 1,
                "at": 0.0,
                "framing": "medium",
                "angle": "side-45",
                "camera": "static",
                "action": "He sits.",
                "dialogue": [],
            }
        ],
        "ambient": "",
        "music": "N/A",
        "seam": "hard-cut",
        "status": "pending",
        "prompt": {"text": prompt_text, "defects": [], "warnings": [], "charCount": len(prompt_text), "stale": False},
        "attempts": 0,
        "jobId": "",
        "rawPath": "",
        "videoPath": "",
        "keepFrames": 0,
        "generationFrames": 0,
        "error": "",
    }
    project: dict[str, Any] = {
        "schema": 1,
        "id": "dr-test",
        "title": "凶宅",
        "entry": "idea",
        "g0": g0,
        "space": {
            "furniture": ["书桌", "木门"],
            "positions": [{"who": "顾深", "where": "书桌后"}],
            "directions": ["左", "右", "中"],
            "doors": [{"name": "木门", "state": "closed"}],
        },
        "inputs": {"idea": "一句话", "script": ""},
        "outline": None,
        "script": script,
        "scriptCheck": {"status": "idle", "at": "", "by": "", "issues": []},
        "assets": {"items": items, "budget": 9, "warnings": []},
        "shots": [shot],
        "render": {
            "checkpoint": "",
            "quantDit": "int8",
            "aspect": "9:16",
            "megapixels": 0.5,
            "lora": "",
            "sampler": "euler",
            "steps": 8,
            "selfLift": {"enabled": True, "stage1Steps": 5, "scale": 2.0},
            "locked": False,
        },
        "llm": {"thinking": "off"},
        "final": {"status": "", "path": "", "concatPath": ""},
        "feed": {"status": "", "dir": "", "files": []},
        "stages": {stage: "idle" for stage in ("g0", "outline", "script", "assets", "shots", "compile", "render")},
    }
    return project


# ---------------------------------------------------------------------------
# G0 locks / assets / style cards / references
# ---------------------------------------------------------------------------


def test_normalize_g0_modes_tiers_style_cards_and_asset_modes() -> None:
    base = normalize_g0({"styleBase": "BASE_LIVE"})
    assert base["mode"] == "Ref2VA"
    assert base["modelTier"] == "H3"
    assert base["styleCard"] == ""
    assert base["assetMode"] == "M2"
    assert base["durationTier"] == 8

    for mode in DIRECTOR_MODES:
        assert normalize_g0({"mode": mode, "styleBase": "BASE_LIVE"})["mode"] == mode
    assert normalize_g0({"mode": "T2VA", "modelTier": "H3-Highspeed", "durationTier": 30, "styleBase": "BASE_LIVE"})[
        "durationTier"
    ] == 30
    assert normalize_g0({"modelTier": "H3-Lite", "durationTier": 10, "styleBase": "BASE_LIVE"})["durationTier"] == 10
    assert normalize_g0({"styleBase": "BASE_LIVE", "styleCard": "24", "assetMode": "M1"})["styleCard"] == "24"
    assert DURATION_TIERS_BY_MODEL["H3"] == (4, 5, 8, 10, 12, 15)
    assert 20 in DURATION_TIERS_BY_MODEL["H3-Highspeed"]

    for bad in (
        {"mode": "X", "styleBase": "BASE_LIVE"},
        {"modelTier": "H4", "styleBase": "BASE_LIVE"},
        {"durationTier": 20, "styleBase": "BASE_LIVE"},
        {"modelTier": "H3-Lite", "durationTier": 30, "styleBase": "BASE_LIVE"},
        {"styleCard": "25", "styleBase": "BASE_LIVE"},
        {"assetMode": "M0", "styleBase": "BASE_LIVE"},
        {"styleBase": ""},
    ):
        with pytest.raises(DirectorError) as caught:
            normalize_g0(bad)
        assert caught.value.code == "DIRECTOR_G0_INVALID"


def test_normalize_assets_accepts_group_role_with_16_9_default() -> None:
    normalized = normalize_assets(
        [{"role": "group", "name": "宋府家丁", "prompt": "Three panels", "definition": "Four servants in grey linen."}],
        aspect="9:16",
    )
    item = normalized["items"][0]
    assert item["role"] == "group"
    assert item["aspect"] == "16:9"
    assert item["megapixels"] == 2.0
    assert item["slot"] == 1
    assert item["textOnly"] is False


def test_assets_stage_accepts_groups_bucket_and_shots_follow_model_tier() -> None:
    project = _project(mode="Ref2VA", model_tier="H3-Highspeed")
    normalized, defects = director_prompt._normalize_assets_stage(
        {
            "groups": [
                {
                    "name": "宋府家丁",
                    "definition": "Four household servants in grey linen uniforms.",
                    "prompt": "Three panels",
                    "seed": 1,
                }
            ]
        },
        project,
    )
    assert defects == []
    group = normalized["items"][0]
    assert group["role"] == "group" and group["aspect"] == "16:9" and group["slot"] == 1
    project["assets"] = normalized

    raw_shot = {
        "shots": [
            {
                "index": 1,
                "title": "长段",
                "durationS": 30.0,
                "subjectIds": ["a1"],
                "anchorIds": [],
                "cuts": [{"n": 1, "at": 0.0, "framing": "wide", "angle": "front", "camera": "static", "action": "He sits.", "dialogue": []}],
            }
        ]
    }
    _, long_defects, _ = director_prompt._normalize_shots_stage(raw_shot, project)
    assert long_defects == []
    project["g0"]["modelTier"] = "H3"
    _, short_defects, _ = director_prompt._normalize_shots_stage(raw_shot, project)
    assert any(item["code"] == "DIRECTOR_SHOT_DURATION" for item in short_defects)
    assert "4–15" in short_defects[0]["message"]


def test_style_cards_catalog_markdown_sync_and_h3_lint_clean() -> None:
    assert len(STYLE_CARDS) == 24
    assert [card["id"] for card in STYLE_CARDS] == [f"{index:02d}" for index in range(1, 25)]
    choices = style_card_choices()
    assert len(choices) == 24 and set(choices[0]) == {"id", "name", "track", "fit", "h3"}
    for card in STYLE_CARDS:
        sentence = card["h3"]
        assert len(sentence.split()) >= 18
        lowered = sentence.lower()
        for banned in (" no ", " not ", " never ", " without ", " camera ", " lens ", " fps"):
            assert banned not in lowered, (card["id"], banned)
    assert style_sentence("03") == STYLE_CARDS[2]["h3"]
    assert style_sentence("99") == ""

    bundled = paths.director_skill_dir().parent / "director-contract" / "references" / "style-cards-h3.md"
    assert render_reference_markdown().strip() == bundled.read_text(encoding="utf-8").strip()

    for card in STYLE_CARDS:
        text = _ref2va_text(style=STYLE_GUARD + card["h3"])
        result = director_lint.lint_prompt(text, 8.0, ["<Picture 1>"], target="Ref2VA", aspect="9:16")
        assert result["fails"] == [], (card["id"], result["fails"])


def test_skill_text_attaches_all_forest_references_and_contract_references() -> None:
    forest_refs = paths.director_skill_dir() / "references"
    all_forest = {path.name for path in forest_refs.glob("*.md")}
    referenced = set()
    for stage, names in director_prompt._REFERENCE_FILES.items():
        text = director_prompt.skill_text(stage, {"refsPerStage": 0, "charBudget": 12000})
        for name in names:
            assert f"### {name}" in text, (stage, name)
            if name not in director_prompt.CONTRACT_REFERENCE_FILES:
                referenced.add(name)
    assert referenced == all_forest == set() | {
        "acting-facs.md",
        "acting-listen.md",
        "acting-recipes.md",
        "asset-layer.md",
        "atmosphere-and-light.md",
        "camera-four-axis-h3.md",
        "camera-movement.md",
        "checklist.md",
        "delivery.md",
        "diagnose.md",
        "dialogue-density.md",
        "examples.md",
        "gates.md",
        "h3-constraints-qc.md",
        "h3-director-mindset.md",
        "h3-format.md",
        "h3-lexicon-cleanup.md",
        "h3-shot-grammar.md",
        "narrative-engine.md",
        "pipeline.md",
        "script-layer.md",
        "spatial-anchor-and-hold.md",
    }
    assert len(all_forest) == 22
    compile_text = director_prompt.skill_text("compile", {"refsPerStage": 0, "charBudget": 12000})
    assert "### style-cards-h3.md" in compile_text
    assert "### character-diversity-matrix-h3.md" in compile_text

    limited = director_prompt.skill_text("shots", {"refsPerStage": 2, "charBudget": 12000})
    assert "### h3-shot-grammar.md" in limited and "### camera-movement.md" in limited
    assert "### acting-listen.md" not in limited


# ---------------------------------------------------------------------------
# compile_plan / frame anchors / feed package
# ---------------------------------------------------------------------------


def test_frame_anchor_assets_prefers_explicit_anchor_and_rejects_same_frame_for_fl2va() -> None:
    first = {"id": "f1", "role": "frame", "anchor": "first", "name": "首帧"}
    last = {"id": "f2", "role": "frame", "anchor": "last", "name": "尾帧"}
    anchors = director_prompt.frame_anchor_assets("FL2VA", [first, last], {"anchorIds": ["f2", "f1"]})
    assert anchors["first"]["id"] == "f1" and anchors["last"]["id"] == "f2"

    same = director_prompt.frame_anchor_assets("FL2VA", [first], {"anchorIds": ["f1"]})
    assert same["first"]["id"] == "f1" and same["last"] is None


def test_compile_plan_modes_style_lock_and_brief() -> None:
    card = STYLE_CARDS[2]
    project = _project(mode="Ref2VA", style_card=card["id"])
    plan = director_prompt.compile_plan({"project": project, "shot": project["shots"][0]})
    assert plan["target"] == "Ref2VA" and plan["mode"] == "Ref2VA"
    assert plan["spec"]["mode"] == "ref2va-multi"
    assert [label["label"] for label in plan["labels"]] == ["<Picture 1>"]
    system_text = plan["messages"][0]["content"]
    assert "output SIX sections" in system_text
    assert STYLE_GUARD + card["h3"] in system_text
    brief = plan["messages"][1]["content"]
    assert f"style_card: {card['id']} {card['name']}" in brief
    assert f"style_sentence_en: {card['h3']}" in brief

    t2va = _project(
        mode="T2VA",
        assets=[_asset("a1", text_only=True, definition="A man in a grey jacket.")],
    )
    t_plan = director_prompt.compile_plan({"project": t2va, "shot": t2va["shots"][0]})
    assert t_plan["target"] == "T2VA" and t_plan["spec"] == {"mode": "t2v"}
    assert t_plan["labels"] == []
    assert "THREE sections" in t_plan["messages"][0]["content"]
    assert "output SIX sections" not in t_plan["messages"][0]["content"]
    assert "A man in a grey jacket." in t_plan["messages"][1]["content"]

    first = _asset("f1", slot=1, role="frame", name="首帧", anchor="first", image_path="first.png", definition="A man sits at a desk.")
    last = _asset("f2", slot=2, role="frame", name="尾帧", anchor="last", image_path="last.png", definition="A man stands by the door.")
    for mode, assets, anchor_ids, expected in (
        ("I2VA", [first], ["f1"], ("first.png", "")),
        ("L2VA", [last], ["f2"], ("", "last.png")),
        ("FL2VA", [first, last], ["f1", "f2"], ("first.png", "last.png")),
    ):
        mode_project = _project(mode=mode, assets=assets, anchor_ids=anchor_ids)
        mode_plan = director_prompt.compile_plan({"project": mode_project, "shot": mode_project["shots"][0]})
        assert mode_plan["target"] == mode
        assert mode_plan["spec"]["mode"] == ("fl2va-keyframes" if mode == "FL2VA" else "i2v")
        assert mode_plan["spec"].get("firstFrame", "") == expected[0]
        assert mode_plan["spec"].get("lastFrame", "") == expected[1]
        assert [label["label"] for label in mode_plan["labels"]] == (
            ["<Picture 1>", "<Picture 2>"] if mode == "FL2VA" else ["<Picture 1>"]
        )
        assert "THREE sections" in mode_plan["messages"][0]["content"]

    for mode, assets in (("I2VA", [_asset()]), ("L2VA", [_asset()]), ("FL2VA", [first])):
        bad = _project(mode=mode, assets=assets)
        with pytest.raises(DirectorError) as caught:
            director_prompt.compile_plan({"project": bad, "shot": bad["shots"][0]})
        assert caught.value.code == "DIRECTOR_FRAME_ANCHOR_MISSING"


def test_format_feed_package_is_mode_aware(tmp_path: Path) -> None:
    t2va = _project(mode="T2VA", assets=[_asset("a1", text_only=True)])
    files = dict(director_prompt.format_feed_package(t2va))
    assert list(files) == ["段01_8s_段1.txt", "图槽表.md", "清单.json"]
    assert "T2VA" in files["图槽表.md"] and "不挂参考图" in files["图槽表.md"]
    manifest = json.loads(files["清单.json"])
    assert manifest[0]["mode"] == "T2VA" and manifest[0]["images"] == []

    first = _asset(
        "f1",
        slot=1,
        role="frame",
        name="首帧",
        anchor="first",
        image_path=str(tmp_path / "first.png"),
        definition="A man sits at a desk.",
    )
    last = _asset(
        "f2",
        slot=2,
        role="frame",
        name="尾帧",
        anchor="last",
        image_path=str(tmp_path / "last.png"),
        definition="A man stands by the door.",
    )
    fl2va = _project(mode="FL2VA", assets=[first, last], anchor_ids=["f1", "f2"])
    fl_files = dict(director_prompt.format_feed_package(fl2va))
    assert fl_files["清单.json"]
    fl_manifest = json.loads(fl_files["清单.json"])
    assert fl_manifest[0]["mode"] == "FL2VA"
    assert fl_manifest[0]["images"] == ["first.png", "last.png"]
    table = fl_files["图槽表.md"]
    assert "FL2VA" in table
    assert "Picture 1 · first" in table and "Picture 2 · last" in table
    assert "first.png" in table and "last.png" in table


# ---------------------------------------------------------------------------
# directorspec modes / frames
# ---------------------------------------------------------------------------


def test_render_frames_and_build_shot_spec_all_modes(tmp_path: Path) -> None:
    assert directorspec.render_frames(8.0) == 192
    high = directorspec.render_frames(30.0, model_tier="H3-Highspeed")
    assert high >= 30 * 24
    assert (high - 5) % 17 == 0
    with pytest.raises(DirectorError) as caught:
        directorspec.render_frames(30.0, model_tier="H3")
    assert caught.value.code == "DIRECTOR_SHOT_DURATION_INVALID"
    with pytest.raises(DirectorError) as caught:
        directorspec.render_frames(16.0, model_tier="H3-Lite")
    assert caught.value.code == "DIRECTOR_SHOT_DURATION_INVALID"

    t2va = _project(mode="T2VA")
    spec, _issues = directorspec.build_shot_spec(t2va, t2va["shots"][0], refs=[], out_dir=str(tmp_path))
    assert spec["mode"] == "t2v"
    assert spec["refs"] == [] and spec["firstFrame"] == "" and spec["lastFrame"] == ""
    assert spec["output"]["frames"] == 192

    cases = (
        ("I2VA", [{"path": "first.png", "name": "首帧", "kind": "first"}], "i2v", "first.png", ""),
        ("L2VA", [{"path": "last.png", "name": "尾帧", "kind": "last"}], "i2v", "", "last.png"),
        (
            "FL2VA",
            [{"path": "first.png", "name": "首帧", "kind": "first"}, {"path": "last.png", "name": "尾帧", "kind": "last"}],
            "fl2va-keyframes",
            "first.png",
            "last.png",
        ),
    )
    for mode, refs, expected_mode, first_frame, last_frame in cases:
        project = _project(mode=mode)
        spec, _issues = directorspec.build_shot_spec(project, project["shots"][0], refs=refs, out_dir=str(tmp_path))
        assert spec["mode"] == expected_mode
        assert spec["refs"] == []
        assert spec["firstFrame"] == first_frame
        assert spec["lastFrame"] == last_frame

    with pytest.raises(DirectorError) as caught:
        directorspec.build_shot_spec(_project(mode="I2VA"), _project(mode="I2VA")["shots"][0], refs=[], out_dir=str(tmp_path))
    assert caught.value.code == "DIRECTOR_FRAME_ANCHOR_MISSING"

    long_project = _project(mode="T2VA", model_tier="H3-Highspeed", duration=30.0)
    long_spec, _issues = directorspec.build_shot_spec(long_project, long_project["shots"][0], refs=[], out_dir=str(tmp_path))
    assert long_spec["output"]["frames"] == high


# ---------------------------------------------------------------------------
# director_lint: h3_lint wiring / dialogue gates / multi-segment
# ---------------------------------------------------------------------------


def test_lint_prompt_wires_h3_lint_and_keeps_legacy_checks(tmp_path: Path, monkeypatch) -> None:
    clean = director_lint.lint_prompt(_ref2va_text(), 8.0, ["<Picture 1>"], target="Ref2VA", aspect="9:16")
    assert clean["fails"] == []

    bad_word = _ref2va_text(body=BODY_NO_DIALOGUE.replace("He sits upright", "He never moves and sits upright"))
    hard = director_lint.lint_prompt(bad_word, 8.0, ["<Picture 1>"], target="Ref2VA", aspect="9:16")
    assert any(item["code"] == "H13" and item["level"] == "block" for item in hard["fails"])

    wrong_fields = director_lint.lint_prompt(_three_field_text(), 8.0, ["<Picture 1>"], target="Ref2VA", aspect="9:16")
    assert any(item["code"] == "D_LINT_FIELDS" for item in wrong_fields["fails"])

    three = director_lint.lint_prompt(_three_field_text(), 8.0, [], target="T2VA", aspect="9:16")
    assert three["fails"] == []
    extra_pic = director_lint.lint_prompt(_three_field_text(body=BODY_NO_DIALOGUE.replace("a man", "a man in <Picture 1>")), 8.0, [], target="T2VA", aspect="9:16")
    assert any(item["code"] == "D_LINT_LABEL" for item in extra_pic["fails"])

    missing = tmp_path / "missing_h3_lint.py"
    monkeypatch.setattr(director_lint, "_h3_lint_path", lambda settings: missing)
    unavailable = director_lint.lint_prompt(_ref2va_text(), 8.0, ["<Picture 1>"], target="Ref2VA", aspect="9:16")
    assert any(item["code"] == "H3_LINT_UNAVAILABLE" for item in unavailable["fails"])


def test_lint_dialogue_parity_shot_and_film_level() -> None:
    shot = {"index": 1, "cuts": [{"dialogue": [{"speaker": "a1", "text": "你早就知道了。"}]}]}
    ok_text = _ref2va_text(body=BODY_DIALOGUE)
    ok = director_lint.lint_prompt(ok_text, 8.0, ["<Picture 1>"], target="Ref2VA", aspect="9:16", shot=shot)
    assert not any(item["code"] == "D_DIALOGUE_MISSING" for item in ok["fails"])
    missing = director_lint.lint_prompt(_ref2va_text(), 8.0, ["<Picture 1>"], target="Ref2VA", aspect="9:16", shot=shot)
    assert any(item["code"] == "D_DIALOGUE_MISSING" for item in missing["fails"])

    script = {"episodes": [{"scenes": [{"text": "场景：书房\n顾深：你早就知道了。"}]}]}
    project = _project(prompt_text=ok_text, cuts=[{"dialogue": [{"speaker": "a1", "text": "你早就知道了。"}]}], script=script)
    assert script_dialogue_lines(project) == ["你早就知道了。"]
    assert extract_script_lines("场景：书房\n顾深：你早就知道了。", speakers=["顾深"]) == ["你早就知道了。"]
    assert extract_feed_lines(ok_text) == ["你早就知道了。"]
    passed = director_lint.lint_project(project)
    assert not any(item["code"] == "D_DIALOGUE_SCRIPT" for item in passed["fails"])
    assert not any(item["code"] == "D_DIALOGUE_MISSING" for item in passed["fails"])

    project["shots"][0]["prompt"]["text"] = _ref2va_text()
    broken = director_lint.lint_project(project)
    assert any(item["code"] == "D_DIALOGUE_SCRIPT" for item in broken["fails"])
    assert any(item["code"] == "D_DIALOGUE_MISSING" for item in broken["fails"])

    extra_project = _project(prompt_text=_ref2va_text(body=BODY_DIALOGUE))
    extra = director_lint.lint_project(extra_project)
    assert any(item["code"] == "D_DIALOGUE_EXTRA" for item in extra["warns"])


def test_lint_project_multisegment_h34_slot_conflict_and_t2va_no_slot_error() -> None:
    room_defs = "<Subject 1> is the room in <Picture 1>: empty study with one wooden desk."
    first = _project(mode="Ref2VA")
    second = _project(mode="Ref2VA", prompt_text=_ref2va_text(defs=room_defs))
    second["shots"][0]["index"] = 2
    first["shots"].append(second["shots"][0])
    result = director_lint.lint_project(first)
    assert any(item["code"] == "H34" and item["level"] == "block" for item in result["fails"])

    t2va = _project(mode="T2VA", assets=[_asset("a1", text_only=True)])
    t2va_result = director_lint.lint_project(t2va)
    assert not any(item["code"] == "D_LINT_SLOT" for item in t2va_result["fails"])

    ref_no_slots = _project(mode="Ref2VA", assets=[_asset("a1", text_only=True)])
    no_slots = director_lint.lint_project(ref_no_slots)
    assert any(item["code"] == "D_LINT_SLOT" for item in no_slots["fails"])


# ---------------------------------------------------------------------------
# DirectorService gates and mode-aware rendering
# ---------------------------------------------------------------------------


class FakeJobs:
    def __init__(self) -> None:
        self.status: dict[str, str] = {}
        self.artifacts: dict[str, list[dict]] = {}
        self.errors: dict[str, dict] = {}

    def get(self, job_id: str) -> dict:
        return {
            "id": job_id,
            "status": self.status.get(job_id, "running"),
            "error": self.errors.get(job_id),
            "artifacts": self.artifacts.get(job_id, []),
            "outputPath": "",
        }


class FakeRunner:
    def __init__(self, jobs: FakeJobs, tmp_path: Path) -> None:
        self.jobs = jobs
        self.tmp_path = tmp_path
        self.specs: list[dict] = []

    def submit(self, spec, *, title="", extra_args=None, failure_policy="continue"):
        job_id = f"job-{len(self.specs) + 1}"
        self.specs.append(spec)
        output = spec.get("output") or {}
        mode = str(spec.get("mode") or "")
        name = str(output.get("name") or job_id)
        dir_name = str(output.get("dir") or self.tmp_path)
        suffix = ".png" if mode in {"ideogram", "upscale"} else ".mp4"
        raw = Path(dir_name) / f"{name}{suffix}"
        raw.parent.mkdir(parents=True, exist_ok=True)
        raw.write_bytes(b"raw")
        self.jobs.artifacts[job_id] = [{"path": str(raw), "kind": "image" if suffix == ".png" else "video"}]
        self.jobs.status[job_id] = "succeeded"
        return {"id": job_id, "status": "queued", "artifacts": self.jobs.artifacts[job_id]}

    def cancel(self, job_id: str) -> None:
        self.jobs.status[job_id] = "cancelled"


def _service(tmp_path: Path) -> tuple[DirectorStore, DirectorService, FakeRunner]:
    store = DirectorStore(tmp_path / "director", output_dir_provider=lambda: tmp_path / "output")
    jobs = FakeJobs()
    runner = FakeRunner(jobs, tmp_path)
    service = DirectorService(
        store=store,
        runner=runner,
        jobs=jobs,
        ffmpeg_provider=lambda: "ffmpeg.exe",
        ffprobe_provider=lambda: "ffprobe.exe",
        catalog_provider=lambda: {},
        ideogram_ready=lambda: True,
        upscaler_provider=lambda: ("D:/m/relayvsr_x2.safetensors", "D:/m/relayvsr_vae_x2.safetensors"),
    )
    return store, service, runner


def _store_project(store: DirectorStore, project: dict[str, Any], tmp_path: Path, **changes: Any) -> dict[str, Any]:
    seeded = store.create(
        title=project["title"],
        entry="idea",
        idea="一句话",
        g0=dict(project["g0"]),
    )
    seeded.update(
        space=project["space"],
        assets=project["assets"],
        shots=project["shots"],
        script=project.get("script"),
        render=project["render"],
        stages=dict(project["stages"]),
    )
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(seeded.get(key), dict):
            seeded[key].update(value)
        else:
            seeded[key] = value
    store.save(seeded)
    return seeded


def _fake_media(monkeypatch) -> None:
    def trim_shot(_ffmpeg, _raw, _audio, output, *, keep_frames):
        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"mp4")
        return output

    def concat_shots(_ffmpeg, paths, output, **_kwargs):
        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"final")
        return output

    monkeypatch.setattr(mvmedia, "trim_shot", trim_shot)
    monkeypatch.setattr(mvmedia, "concat_shots", concat_shots)
    monkeypatch.setattr(directorservice, "POLL_INTERVAL_S", 0.01)


def _wait(store: DirectorStore, project_id: str, predicate, timeout: float = 5.0) -> dict[str, Any]:
    deadline = time.time() + timeout
    while time.time() < deadline:
        project = store.load(project_id)
        if predicate(project):
            return project
        time.sleep(0.01)
    raise AssertionError(f"director project did not settle: {store.load(project_id).get('stages')}")


def test_confirm_g0_requires_all_four_space_parts(tmp_path: Path) -> None:
    store, service, _runner = _service(tmp_path)
    project = _project()
    seeded = _store_project(store, project, tmp_path)
    confirmed = service.confirm_stage(seeded["id"], "g0")
    assert confirmed["stages"]["g0"] == "confirmed"

    for space_update in (
        {"furniture": []},
        {"positions": []},
        {"directions": ["左", "右"]},
        {"doors": [{"name": "木门", "state": ""}]},
    ):
        bad = _store_project(store, project, tmp_path, space={**project["space"], **space_update})
        with pytest.raises(DirectorError) as caught:
            service.confirm_stage(bad["id"], "g0")
        assert caught.value.code == "DIRECTOR_SPACE_INCOMPLETE"


def test_confirm_assets_mode_gates(tmp_path: Path) -> None:
    store, service, _runner = _service(tmp_path)
    ref = _project(mode="Ref2VA")
    ref["g0"]["assetMode"] = "M1"
    seeded = _store_project(store, ref, tmp_path)
    with pytest.raises(DirectorError) as caught:
        service.confirm_stage(seeded["id"], "assets")
    assert caught.value.code == "DIRECTOR_ASSET_MODE_INCOMPATIBLE"

    ref["g0"]["assetMode"] = "M2"
    seeded = _store_project(store, ref, tmp_path)
    assert service.confirm_stage(seeded["id"], "assets")["stages"]["assets"] == "confirmed"

    i2va = _project(mode="I2VA", assets=[_asset("a1", text_only=True)])
    seeded = _store_project(store, i2va, tmp_path)
    with pytest.raises(DirectorError) as caught:
        service.confirm_stage(seeded["id"], "assets")
    assert caught.value.code == "DIRECTOR_FRAME_ANCHOR_MISSING"

    frame_first = _asset(
        "f1", slot=1, role="frame", name="首帧", anchor="first", image_path="first.png", definition="A man sits."
    )
    i2va["assets"]["items"].append(frame_first)
    seeded = _store_project(store, i2va, tmp_path)
    assert service.confirm_stage(seeded["id"], "assets")["stages"]["assets"] == "confirmed"

    fl2va = _project(mode="FL2VA", assets=[_asset("a1", text_only=True), frame_first])
    seeded = _store_project(store, fl2va, tmp_path)
    with pytest.raises(DirectorError) as caught:
        service.confirm_stage(seeded["id"], "assets")
    assert caught.value.code == "DIRECTOR_FRAME_ANCHOR_MISSING"


def test_assets_run_auto_upgrades_m1_to_m2_after_render(tmp_path: Path) -> None:
    store, service, _runner = _service(tmp_path)
    project = _project(mode="T2VA", assets=[_asset("a1", text_only=False, prompt="Asset prompt")])
    project["g0"]["assetMode"] = "M1"
    seeded = _store_project(store, project, tmp_path)
    calls: list[str] = []

    def fake_generate(project_id: str, _project: dict, asset: dict) -> tuple[str, str]:
        calls.append(str(asset.get("id")))
        asset["status"] = "rendered"
        asset["image"]["path"] = str(tmp_path / "rendered.png")
        service._patch_asset(project_id, str(asset.get("id")), asset)
        return "succeeded", ""

    service._generate_asset = fake_generate  # type: ignore[method-assign]
    service.start_assets(seeded["id"])
    settled = _wait(store, seeded["id"], lambda p: p["stages"]["assets"] in {"done", "failed"})
    assert settled["stages"]["assets"] == "done"
    assert calls == ["a1"]
    assert settled["g0"]["assetMode"] == "M2"


def test_confirm_compile_gate_blocks_h3_and_dialogue_failures(tmp_path: Path) -> None:
    store, service, _runner = _service(tmp_path)
    shot_cut = {"n": 1, "at": 0.0, "framing": "medium", "angle": "side-45", "camera": "static", "action": "He sits.", "dialogue": [{"speaker": "a1", "text": "你早就知道了。"}]}
    project = _project(
        mode="Ref2VA",
        prompt_text=_ref2va_text(body=BODY_NO_DIALOGUE.replace("He sits upright", "He never moves and sits upright")),
        cuts=[shot_cut],
    )
    seeded = _store_project(store, project, tmp_path)
    with pytest.raises(DirectorError) as caught:
        service.confirm_stage(seeded["id"], "compile")
    assert caught.value.code == "DIRECTOR_LINT_FAILED"
    assert "[H13]" in caught.value.message

    project["shots"][0]["prompt"]["text"] = _ref2va_text()
    seeded = _store_project(store, project, tmp_path)
    with pytest.raises(DirectorError) as caught:
        service.confirm_stage(seeded["id"], "compile")
    assert caught.value.code == "DIRECTOR_LINT_FAILED"
    assert "D_DIALOGUE_MISSING" in caught.value.message

    project["shots"][0]["prompt"]["text"] = _ref2va_text(body=BODY_DIALOGUE)
    seeded = _store_project(store, project, tmp_path)
    assert service.confirm_stage(seeded["id"], "compile")["stages"]["compile"] == "confirmed"


def test_export_feed_blocks_invalid_t2va_and_writes_empty_images_when_valid(tmp_path: Path) -> None:
    store, service, _runner = _service(tmp_path)
    project = _project(mode="T2VA", assets=[_asset("a1", text_only=True)])
    project["stages"]["compile"] = "confirmed"
    project["shots"][0]["prompt"]["text"] = "integrated_multimodal_description:\nBad draft."
    seeded = _store_project(store, project, tmp_path)
    with pytest.raises(DirectorError) as caught:
        service.export_feed(seeded["id"])
    assert caught.value.code == "DIRECTOR_LINT_FAILED"

    project["shots"][0]["prompt"]["text"] = _three_field_text()
    seeded = _store_project(store, project, tmp_path)
    result = service.export_feed(seeded["id"])
    assert [item["name"] for item in result["files"]] == ["段01_8s_段1.txt", "图槽表.md", "清单.json"]
    manifest_path = Path(result["dir"]) / "清单.json"
    assert json.loads(manifest_path.read_text(encoding="utf-8"))[0]["images"] == []


def test_start_render_t2va_has_no_refs(tmp_path: Path, monkeypatch) -> None:
    _fake_media(monkeypatch)
    store, service, runner = _service(tmp_path)
    project = _project(mode="T2VA", assets=[_asset("a1", text_only=True)])
    project["stages"]["g0"] = "confirmed"
    project["stages"]["compile"] = "confirmed"
    seeded = _store_project(store, project, tmp_path)
    service.start_render(seeded["id"])
    settled = _wait(store, seeded["id"], lambda p: p["stages"]["render"] in {"done", "failed"})
    assert settled["stages"]["render"] == "done", settled.get("final")
    specs = [spec for spec in runner.specs if spec["mode"] == "t2v"]
    assert len(specs) == 1
    assert specs[0]["refs"] == []
    assert specs[0]["firstFrame"] == "" and specs[0]["lastFrame"] == ""


@pytest.mark.parametrize(
    "mode,expected_first,expected_last",
    [("I2VA", "first.png", ""), ("L2VA", "", "last.png"), ("FL2VA", "first.png", "last.png")],
)
def test_start_render_keyframe_modes_attach_anchor_frames(
    tmp_path: Path, monkeypatch, mode: str, expected_first: str, expected_last: str
) -> None:
    _fake_media(monkeypatch)
    case_dir = tmp_path / mode
    case_dir.mkdir(parents=True, exist_ok=True)
    store, service, runner = _service(case_dir)
    first_file = case_dir / "first.png"
    last_file = case_dir / "last.png"
    first_file.write_bytes(b"png")
    last_file.write_bytes(b"png")
    assets = []
    anchor_ids = []
    if mode in ("I2VA", "FL2VA"):
        assets.append(
            _asset("f1", slot=1, role="frame", name="首帧", anchor="first", image_path=str(first_file), definition="A man sits.")
        )
        anchor_ids.append("f1")
    if mode in ("L2VA", "FL2VA"):
        assets.append(
            _asset("f2", slot=2, role="frame", name="尾帧", anchor="last", image_path=str(last_file), definition="A man stands.")
        )
        anchor_ids.append("f2")
    project = _project(mode=mode, assets=assets, anchor_ids=anchor_ids)
    project["stages"]["g0"] = "confirmed"
    project["stages"]["compile"] = "confirmed"
    seeded = _store_project(store, project, case_dir)
    service.start_render(seeded["id"])
    settled = _wait(store, seeded["id"], lambda p: p["stages"]["render"] in {"done", "failed"})
    assert settled["stages"]["render"] == "done", settled.get("final")
    spec = next(spec for spec in runner.specs if spec["mode"] == ("fl2va-keyframes" if mode == "FL2VA" else "i2v"))
    assert spec["refs"] == []
    if expected_first:
        assert Path(spec["firstFrame"]).name == expected_first
    else:
        assert spec["firstFrame"] == ""
    if expected_last:
        assert Path(spec["lastFrame"]).name == expected_last
    else:
        assert spec["lastFrame"] == ""