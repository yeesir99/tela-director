from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.config import SettingsStore
from app.events import EventBus
from app.llm_common import ChatResult, LlmError
from app.prompts import PromptService


class FakeCloud:
    def __init__(self, answers: list[str]) -> None:
        self.answers = list(answers)
        self.calls: list[dict[str, Any]] = []

    def configured(self) -> bool:
        return True

    def public(self) -> dict:
        return {"baseUrl": "https://example/v1", "model": "m", "keySet": True, "envKey": False}

    def chat(self, messages, **kwargs) -> ChatResult:
        self.calls.append({"messages": messages, **kwargs})
        content = self.answers.pop(0) if self.answers else "{}"
        return ChatResult(content, "m", "stop", 1, {})


class _Secrets:
    def llm_api_key(self) -> str:
        return "sk-test"


def _service(tmp_path: Path, answers: list[str], *, provider: str = "cloud") -> tuple[PromptService, FakeCloud]:
    settings = SettingsStore(tmp_path / "config" / "settings.json")
    settings.update(
        {
            "promptAssistant": {
                "provider": provider,
                "cloud": {"baseUrl": "https://example/v1", "model": "m", "maxTokens": 4096, "timeoutS": 180},
            }
        }
    )
    cloud = FakeCloud(answers)
    service = PromptService(settings, _Secrets(), EventBus(), cloud=cloud, local=None, cache_dir=tmp_path / "cache")
    return service, cloud


def _outline() -> str:
    return json.dumps(
        {
            "logline": "一句话",
            "episodes": [
                {"index": 1, "function": "钩子", "opening3s": "开场", "hooks": [], "paywall": "", "endState": "", "synopsis": ""}
            ],
            "spaceProposal": {"furniture": [], "positions": [], "directions": [], "doors": []},
        },
        ensure_ascii=False,
    )


def test_director_stage_outline_round_trip(tmp_path: Path) -> None:
    service, cloud = _service(tmp_path, [_outline()])
    result = service.generate_director_stage(
        {"stage": "outline", "project": {"title": "凶宅", "inputs": {"idea": "一句话"}, "g0": {"aspect": "9:16"}}}
    )
    assert result["stage"] == "outline"
    assert result["requestId"].startswith("dr-")
    assert result["data"]["logline"] == "一句话"
    assert result["defects"] == []
    assert cloud.calls[0]["max_tokens"] == 8192
    assert cloud.calls[0]["temperature"] == 0.5
    assert cloud.calls[0]["timeout"] == 300.0


def test_director_stage_repairs_bad_json(tmp_path: Path) -> None:
    service, cloud = _service(tmp_path, ["not json", _outline()])
    result = service.generate_director_stage(
        {"stage": "outline", "project": {"title": "凶宅", "g0": {"aspect": "9:16"}}}
    )
    assert result["data"]["logline"] == "一句话"
    assert len(cloud.calls) == 2
    assert "JSON" in cloud.calls[1]["messages"][-1]["content"]


def test_director_stage_rejects_busy_lock(tmp_path: Path) -> None:
    service, _ = _service(tmp_path, [])
    service._lock.acquire()
    try:
        with pytest.raises(LlmError) as caught:
            service.generate_director_stage({"stage": "outline", "project": {}})
        assert caught.value.code == "LLM_BUSY"
    finally:
        service._lock.release()


def test_director_stage_rejects_unknown_stage(tmp_path: Path) -> None:
    service, _ = _service(tmp_path, [])
    with pytest.raises(LlmError) as caught:
        service.generate_director_stage({"stage": "nope", "project": {}})
    assert caught.value.code == "DIRECTOR_STAGE_INVALID"


class _FailAfterFirstCloud(FakeCloud):
    def chat(self, messages, **kwargs) -> ChatResult:
        self.calls.append({"messages": messages, **kwargs})
        if len(self.calls) == 1:
            return ChatResult(
                "subject_definitions: <Subject 1> is the man in <Picture 1>.\n"
                "summary: reference generation — He stands.\n"
                "retention_analysis: <Subject 1> (image): fully_preserved.\n"
                "detailed_description: [Shot 1] He stands still, the camera holds still.\n"
                "non_diegetic_music: N/A",
                "m",
                "stop",
                1,
                {},
            )
        raise LlmError("LLM_BAD_RESPONSE", "本地模型没有返回最终答案", "finish_reason=length")


def test_compile_keeps_best_draft_when_repair_returns_nothing(tmp_path: Path) -> None:
    service, _ = _service(tmp_path, [])
    cloud = _FailAfterFirstCloud([])
    service.cloud = cloud
    project = {
        "title": "Test",
        "g0": {"aspect": "9:16", "styleBase": "BASE_ANIME", "seam": "hard-cut"},
        "space": {"furniture": [], "positions": [], "directions": [], "doors": []},
        "assets": {
            "items": [
                {
                    "id": "a1",
                    "slot": 1,
                    "role": "character",
                    "name": "Hero",
                    "definition": "The man in Picture 1: short hair.",
                    "textOnly": False,
                }
            ]
        },
        "shots": [
            {
                "index": 1,
                "title": "Shot",
                "durationS": 8.0,
                "subjectIds": ["a1"],
                "anchorIds": [],
                "cuts": [
                    {
                        "n": 1,
                        "at": 0,
                        "action": "He stands still.",
                        "framing": "medium",
                        "angle": "side",
                        "camera": "static",
                        "dialogue": [],
                    }
                ],
                "ambient": "wind",
                "music": "N/A",
                "seam": "hard-cut",
            }
        ],
    }
    result = service.generate_director_stage(
        {"stage": "compile", "project": project, "shot": project["shots"][0]}
    )
    assert result["stage"] == "compile"
    assert len(cloud.calls) == 2
    assert "subject_definitions:" in result["data"]["prompt"]["text"]


def test_compile_t2va_uses_three_field_target_and_passes_lint(tmp_path: Path) -> None:
    answer = (
        "integrated_multimodal_description:\n"
        "clean uncaptioned raw cinema footage, text-free visual frame. Cinematic realism, shallow "
        "depth of field, fine film grain, low-key warm light, 35mm.\n"
        "[Shot 1] Medium shot, 45-degree side angle, static; a man in his early thirties with short "
        "black hair sits behind a wooden desk with his forearms resting on the tabletop, facing "
        "screen-left toward a heavy curtain. Warm window light comes from screen-right and dust "
        "drifts in the air. He sits upright and stays in place; the wooden desk stays in place, and "
        "the movement stops and the picture holds still.\n\n"
        "overall_soundscape:\n"
        "Quiet room tone, a clock ticks softly.\n\n"
        "non_diegetic_music:\n"
        "N/A"
    )
    service, cloud = _service(tmp_path, [answer])
    project = {
        "title": "Test",
        "g0": {
            "mode": "T2VA",
            "modelTier": "H3",
            "aspect": "9:16",
            "styleBase": "BASE_LIVE",
            "styleCard": "",
            "assetMode": "M1",
            "language": "zh",
        },
        "space": {
            "furniture": ["木桌"],
            "positions": [{"who": "顾深", "where": "桌后"}],
            "directions": ["左", "右", "中"],
            "doors": [],
        },
        "assets": {
            "items": [
                {
                    "id": "a1",
                    "slot": None,
                    "role": "character",
                    "name": "顾深",
                    "definition": "A man in his early thirties with short black hair.",
                    "textOnly": True,
                }
            ]
        },
        "shots": [
            {
                "index": 1,
                "title": "段1",
                "durationS": 8.0,
                "subjectIds": ["a1"],
                "anchorIds": [],
                "cuts": [
                    {
                        "n": 1,
                        "at": 0,
                        "action": "He sits behind a wooden desk.",
                        "framing": "medium",
                        "angle": "side-45",
                        "camera": "static",
                        "dialogue": [],
                    }
                ],
                "ambient": "quiet",
                "music": "N/A",
                "seam": "hard-cut",
            }
        ],
    }
    result = service.generate_director_stage(
        {"stage": "compile", "project": project, "shot": project["shots"][0]}
    )
    assert result["stage"] == "compile"
    assert len(cloud.calls) == 1
    system_text = cloud.calls[0]["messages"][0]["content"]
    assert "MODE T2VA" in system_text and "THREE sections" in system_text
    assert "CLEAN UNCAPTIONED" not in system_text.upper() or "clean uncaptioned" in system_text
    prompt = result["data"]["prompt"]
    assert "integrated_multimodal_description" in prompt["text"]
    assert "subject_definitions" not in prompt["text"]
    assert result["defects"] == []


def test_busy_property_reflects_active_request(tmp_path: Path) -> None:
    service, _ = _service(tmp_path, [])
    assert service.busy is False
    service._active_id = "dr-x"
    assert service.busy is True
    service._active_id = ""
    assert service.busy is False
