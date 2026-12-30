from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.config import SettingsStore
from app.events import EventBus
from app.llm_common import ChatResult, LlmError, normalize_thinking_level, read_chat_stream
from app.prompts import PromptService


class StreamingCloud:
    def __init__(self, content: str, reasoning: str = "") -> None:
        self.content = content
        self.reasoning = reasoning
        self.calls: list[dict[str, Any]] = []

    def configured(self) -> bool:
        return True

    def chat(self, messages, **kwargs) -> ChatResult:
        self.calls.append({"messages": messages, **kwargs})
        on_delta = kwargs.get("on_delta")
        if on_delta is not None:
            if self.reasoning:
                on_delta({"kind": "reasoning", "text": self.reasoning})
            for start in range(0, len(self.content), 80):
                on_delta({"kind": "content", "text": self.content[start : start + 80]})
        return ChatResult(self.content, "m", "stop", 1, {})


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


def test_thinking_level_normalization() -> None:
    assert normalize_thinking_level("off") == "off"
    assert normalize_thinking_level("none") == "off"
    assert normalize_thinking_level(False) == "off"
    assert normalize_thinking_level(None) == "off"
    assert normalize_thinking_level(True) == "medium"
    assert normalize_thinking_level("low") == "low"
    assert normalize_thinking_level("中") == "medium"
    assert normalize_thinking_level("high") == "high"
    assert normalize_thinking_level("unknown") == "off"


def test_read_chat_stream_assembles_reasoning_content_and_fallback() -> None:
    events: list[dict[str, str]] = []
    lines = [
        'data: {"model":"m","choices":[{"delta":{"reasoning_content":"先想"}}]}',
        ": keep-alive",
        'data: {"choices":[{"delta":{"content":"{\\"logline\\":"}}]}',
        'data: {"choices":[{"delta":{"content":"\\"一句话\\"}"},"finish_reason":"stop"}],"usage":{"prompt_tokens":3,"completion_tokens":4}}',
        "data: [DONE]",
    ]
    parsed = read_chat_stream(lines, on_delta=events.append)
    assert parsed["reasoning"] == "先想"
    assert parsed["content"] == '{"logline":"一句话"}'
    assert parsed["finish_reason"] == "stop"
    assert parsed["model"] == "m"
    assert parsed["usage"]["completion_tokens"] == 4
    assert [item["kind"] for item in events] == ["reasoning", "content", "content"]

    # A server that ignores ``stream: true`` returns one JSON body.
    fallback = read_chat_stream(['{"choices":[{"message":{"content":"plain"}}]}'])
    assert fallback["content"] == "plain"


def test_outline_streams_phase_reasoning_content_and_done(tmp_path: Path) -> None:
    settings = SettingsStore(tmp_path / "config" / "settings.json")
    settings.update(
        {
            "promptAssistant": {
                "provider": "cloud",
                "cloud": {"baseUrl": "https://example/v1", "model": "m", "maxTokens": 4096, "timeoutS": 180},
            }
        }
    )
    bus = EventBus()
    cloud = StreamingCloud(_outline(), reasoning="先定钩子，再排集。")
    service = PromptService(settings, _Secrets(), bus, cloud=cloud, local=None, cache_dir=tmp_path / "cache")
    result = service.generate_director_stage(
        {"stage": "outline", "thinking": "high", "project": {"id": "dr-1", "title": "凶宅", "g0": {"aspect": "9:16"}}}
    )
    assert result["data"]["logline"] == "一句话"
    assert cloud.calls[0]["reasoning_effort"] == "high"
    events = [event.data for event in bus.history() if event.type == "director.stream"]
    kinds = [event["kind"] for event in events]
    assert kinds[:2] == ["start", "phase"]
    assert "reasoning" in kinds and "content" in kinds
    assert kinds[-1] == "done"
    reasoning = "".join(event.get("text", "") for event in events if event["kind"] == "reasoning")
    content = "".join(event.get("text", "") for event in events if event["kind"] == "content")
    assert reasoning == "先定钩子，再排集。"
    assert "logline" in content
    assert all(event["projectId"] == "dr-1" and event["stage"] == "outline" for event in events)
    assert events[0]["thinking"] == "high"
    assert events[-1]["message"] == "大纲生成完成"


def test_script_streams_phase_content_and_done(tmp_path: Path) -> None:
    settings = SettingsStore(tmp_path / "config" / "settings.json")
    settings.update(
        {
            "promptAssistant": {
                "provider": "cloud",
                "cloud": {"baseUrl": "https://example/v1", "model": "m", "maxTokens": 4096, "timeoutS": 180},
            }
        }
    )
    bus = EventBus()
    script = json.dumps(
        {
            "episodes": [
                {"index": 1, "scenes": [{"index": 1, "slug": "door", "conflict": "fear", "text": "A: Look."}]}
            ],
            "segments": [
                {"index": 1, "episode": 1, "scene": 1, "function": "hook", "durationS": 6, "hook": "A looks"}
            ],
        },
        ensure_ascii=False,
    )
    cloud = StreamingCloud(script, reasoning="think first")
    service = PromptService(settings, _Secrets(), bus, cloud=cloud, local=None, cache_dir=tmp_path / "cache")
    result = service.generate_director_stage(
        {
            "stage": "script",
            "thinking": "low",
            "project": {"id": "dr-2", "title": "House", "entry": "idea", "g0": {"aspect": "9:16"}},
        }
    )
    assert result["data"]["episodes"][0]["scenes"][0]["slug"] == "door"
    events = [event.data for event in bus.history() if event.type == "director.stream"]
    kinds = [event["kind"] for event in events]
    assert kinds[:2] == ["start", "phase"]
    assert "reasoning" in kinds and "content" in kinds
    assert kinds[-1] == "done"
    assert all(event["projectId"] == "dr-2" and event["stage"] == "script" for event in events)
    assert events[0]["thinking"] == "low"
    assert events[-1]["message"] == "剧本生成完成"
    content = "".join(event.get("text", "") for event in events if event["kind"] == "content")
    assert "episodes" in content


def test_script_rejects_segments_without_episodes(tmp_path: Path) -> None:
    settings = SettingsStore(tmp_path / "config" / "settings.json")
    settings.update(
        {
            "promptAssistant": {
                "provider": "cloud",
                "cloud": {"baseUrl": "https://example/v1", "model": "m", "maxTokens": 4096, "timeoutS": 180},
            }
        }
    )
    bus = EventBus()
    incomplete = json.dumps(
        {
            "episodes": [],
            "segments": [
                {"index": 1, "episode": 1, "scene": 1, "function": "hook", "durationS": 15, "hook": "x"}
            ],
        }
    )
    cloud = StreamingCloud(incomplete)
    service = PromptService(settings, _Secrets(), bus, cloud=cloud, local=None, cache_dir=tmp_path / "cache")
    with pytest.raises(LlmError) as caught:
        service.generate_director_stage(
            {
                "stage": "script",
                "project": {"id": "dr-3", "title": "House", "entry": "idea", "g0": {"aspect": "9:16"}},
            }
        )
    assert caught.value.code == "DIRECTOR_STAGE_FAILED"
    assert len(cloud.calls) == 3
    events = [event.data for event in bus.history() if event.type == "director.stream"]
    assert events[-1]["kind"] == "error"


class SequenceCloud(StreamingCloud):
    def __init__(self, responses: list[ChatResult]) -> None:
        super().__init__("")
        self.responses = responses

    def chat(self, messages, **kwargs) -> ChatResult:
        self.calls.append({"messages": [dict(item) for item in messages], **kwargs})
        return self.responses.pop(0)


def test_script_retries_compact_after_truncated_json(tmp_path: Path) -> None:
    settings = SettingsStore(tmp_path / "config" / "settings.json")
    settings.update(
        {
            "promptAssistant": {
                "provider": "cloud",
                "cloud": {"baseUrl": "https://example/v1", "model": "m", "maxTokens": 4096, "timeoutS": 180},
            }
        }
    )
    bus = EventBus()
    valid = json.dumps(
        {
            "episodes": [
                {"index": 1, "scenes": [{"index": 1, "slug": "door", "conflict": "fear", "text": "A: Look."}]}
            ],
            "segments": [
                {"index": 1, "episode": 1, "scene": 1, "function": "hook", "durationS": 15, "hook": "A looks"}
            ],
        }
    )
    cloud = SequenceCloud(
        [
            ChatResult('{"episodes": [', "m", "length", 1, {"promptTokens": 100, "completionTokens": 16384}),
            ChatResult(valid, "m", "stop", 2, {"promptTokens": 120, "completionTokens": 80}),
        ]
    )
    service = PromptService(settings, _Secrets(), bus, cloud=cloud, local=None, cache_dir=tmp_path / "cache")
    result = service.generate_director_stage(
        {
            "stage": "script",
            "project": {"id": "dr-4", "title": "House", "entry": "idea", "g0": {"aspect": "9:16"}},
        }
    )
    assert result["data"]["episodes"][0]["index"] == 1
    assert len(cloud.calls) == 2
    second_messages = cloud.calls[1]["messages"]
    # The truncated assistant answer is discarded, not appended to the repair history.
    assert [item["role"] for item in second_messages] == ["system", "user", "user"]
    assert "达到长度上限" in second_messages[-1]["content"]
    events = [event.data for event in bus.history() if event.type == "director.stream"]
    phases = [event["message"] for event in events if event["kind"] == "phase"]
    assert any("截断" in message for message in phases)
    assert events[-1]["kind"] == "done"


def test_assets_stage_streams_and_accepts_explicit_text_only(tmp_path: Path) -> None:
    settings = SettingsStore(tmp_path / "config" / "settings.json")
    settings.update(
        {
            "promptAssistant": {
                "provider": "cloud",
                "cloud": {"baseUrl": "https://example/v1", "model": "m", "maxTokens": 4096, "timeoutS": 180},
            }
        }
    )
    bus = EventBus()
    content = json.dumps(
        {
            "items": [
                {"role": "prop", "name": "Letter", "textOnly": True, "definition": "A wet letter."}
            ]
        }
    )
    cloud = StreamingCloud(content, reasoning="thinking")
    service = PromptService(settings, _Secrets(), bus, cloud=cloud, local=None, cache_dir=tmp_path / "cache")
    result = service.generate_director_stage(
        {
            "stage": "assets",
            "thinking": "high",
            "project": {"id": "dr-5", "title": "House", "entry": "idea", "g0": {"aspect": "9:16"}},
        }
    )
    assert result["data"]["items"][0]["textOnly"] is True
    events = [event.data for event in bus.history() if event.type == "director.stream"]
    assert events[0]["stage"] == "assets"
    assert events[0]["kind"] == "start"
    assert any(event["kind"] == "reasoning" for event in events)
    assert any(event["kind"] == "content" for event in events)
    assert events[-1]["kind"] == "done"
    assert cloud.calls[0]["reasoning_effort"] == "high"


class _Secrets:
    def llm_api_key(self) -> str:
        return "sk-test"
