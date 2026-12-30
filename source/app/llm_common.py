"""Shared types for the cloud and local LLM providers."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Iterable


class LlmError(Exception):
    """An LLM failure with a stable error code for the API envelope."""

    def __init__(self, code: str, message: str, detail: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail


THINKING_LEVELS = ("off", "low", "medium", "high")
# Per-request ``reasoning_budget_tokens`` understood by llama-server.  These
# stay well below the stage token cap so the answer itself still fits.
THINKING_BUDGET_TOKENS = {"low": 1024, "medium": 4096, "high": 8192}


def normalize_thinking_level(value: Any) -> str:
    """Map UI / legacy values to ``off | low | medium | high``.

    The previous director switch was a boolean (``True`` meant "deep think"),
    so it maps to ``medium``; unknown or missing values default to ``off``.
    """
    if isinstance(value, bool):
        return "medium" if value else "off"
    text = str(value or "").strip().lower()
    aliases = {
        "off": "off",
        "none": "off",
        "false": "off",
        "0": "off",
        "关闭": "off",
        "low": "low",
        "light": "low",
        "低": "low",
        "medium": "medium",
        "middle": "medium",
        "med": "medium",
        "中": "medium",
        "high": "high",
        "deep": "high",
        "高": "high",
    }
    return aliases.get(text, "off")


def read_chat_stream(
    lines: Iterable[str],
    *,
    on_delta: Any | None = None,
    cancel: Any | None = None,
) -> dict[str, Any]:
    """Consume an OpenAI-compatible SSE stream and return the assembled reply.

    Both the cloud client and ``llama-server`` emit ``data: {"choices":[{"delta":…}]}``
    events, so one parser covers both.  ``on_delta`` receives
    ``{"kind": "reasoning"|"content", "text": …}`` chunks as they arrive.
    A non-streaming JSON body is accepted as a fallback for servers that ignore
    ``stream: true``.
    """
    content: list[str] = []
    reasoning: list[str] = []
    finish_reason = ""
    usage: dict[str, Any] = {}
    model = ""
    raw: list[str] = []
    saw_data = False

    def take(chunk: Any) -> None:
        nonlocal finish_reason, usage, model
        if not isinstance(chunk, dict):
            return
        if isinstance(chunk.get("usage"), dict):
            usage = chunk["usage"]
        if chunk.get("model"):
            model = str(chunk["model"])
        for choice in chunk.get("choices") or []:
            if not isinstance(choice, dict):
                continue
            delta = choice.get("delta")
            message = choice.get("message")
            source = delta if isinstance(delta, dict) else (message if isinstance(message, dict) else {})
            think = source.get("reasoning_content")
            if not isinstance(think, str) or not think:
                think = source.get("reasoning")
            if isinstance(think, str) and think:
                reasoning.append(think)
                if on_delta is not None:
                    on_delta({"kind": "reasoning", "text": think})
            text = source.get("content")
            if isinstance(text, str) and text:
                content.append(text)
                if on_delta is not None:
                    on_delta({"kind": "content", "text": text})
            if choice.get("finish_reason"):
                finish_reason = str(choice["finish_reason"])

    for line in lines:
        if cancel is not None and cancel.is_set():
            raise LlmError("LLM_CANCELLED", "已取消生成")
        raw.append(line)
        stripped = line.strip()
        if not stripped.startswith("data:"):
            continue
        saw_data = True
        data = stripped[5:].strip()
        if data == "[DONE]":
            break
        try:
            take(json.loads(data))
        except ValueError:
            continue
    if not saw_data:
        try:
            take(json.loads("\n".join(raw)))
        except ValueError:
            pass
    return {
        "content": "".join(content),
        "reasoning": "".join(reasoning),
        "finish_reason": finish_reason,
        "usage": usage,
        "model": model,
    }


@dataclass
class ChatResult:
    content: str
    model: str
    finish_reason: str
    elapsed_ms: int
    usage: dict[str, int] = field(default_factory=dict)
    provider: str = "cloud"

    def as_meta(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "elapsedMs": self.elapsed_ms,
            "usage": self.usage,
            "finishReason": self.finish_reason,
        }
