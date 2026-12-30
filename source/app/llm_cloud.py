"""OpenAI-compatible chat provider for the cloud prompt assistant."""

from __future__ import annotations

import json
import time
from typing import Any, Callable

from .config import SettingsStore
from .llm_common import ChatResult, LlmError, read_chat_stream
from .secrets import SecretStore


def normalize_endpoint(base_url: str) -> str:
    """Accept a bare host, ``/v1`` or a full ``/chat/completions`` URL."""
    url = (base_url or "").strip().rstrip("/")
    if not url:
        return ""
    if url.lower().endswith("/chat/completions"):
        return url
    if url.lower().endswith("/v1"):
        return url + "/chat/completions"
    return url + "/v1/chat/completions"


class _RetryWithoutReasoning(Exception):
    """400/422 caused by the optional ``reasoning_effort`` field."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class CloudProvider:
    name = "cloud"

    def __init__(
        self,
        settings: SettingsStore,
        secrets: SecretStore,
        *,
        client_factory: Callable[[], Any] | None = None,
    ) -> None:
        self.settings = settings
        self.secrets = secrets
        self._client_factory = client_factory

    @property
    def config(self) -> dict[str, Any]:
        return self.settings.section("promptAssistant").get("cloud") or {}

    def base_url(self) -> str:
        return str(self.config.get("baseUrl") or "").strip()

    def model(self) -> str:
        return str(self.config.get("model") or "").strip()

    def configured(self) -> bool:
        return bool(self.base_url() and self.model())

    def endpoint(self) -> str:
        return normalize_endpoint(self.base_url())

    def key_set(self) -> bool:
        return self.secrets.key_set()

    def public(self) -> dict[str, Any]:
        return {
            "baseUrl": self.base_url(),
            "model": self.model(),
            "keySet": self.key_set(),
            "envKey": bool(self.secrets.env_key()),
            "endpoint": self.endpoint(),
        }

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        timeout: float | None = None,
        cancel: Any | None = None,
        model: str | None = None,
        on_delta: Callable[[dict[str, str]], None] | None = None,
        reasoning_effort: str | None = None,
        enable_thinking: bool | None = None,
        include_thinking_flags: bool = True,
    ) -> ChatResult:
        if not self.configured():
            raise LlmError(
                "LLM_NOT_CONFIGURED",
                "尚未配置云端模型",
                "请在设置 → 提示词助手填写 Base URL 与模型名",
            )
        endpoint = self.endpoint()
        if not endpoint.lower().startswith(("http://", "https://")):
            raise LlmError("LLM_NOT_CONFIGURED", "Base URL 必须以 http:// 或 https:// 开头")
        key = self.secrets.llm_api_key()
        if not key:
            raise LlmError("LLM_AUTH_FAILED", "缺少 API Key", "请在设置中填写，或设置 TELA_LLM_API_KEY")

        # Stream whenever the caller may cancel, including the non-visible
        # stages: non-streaming bodies arrive only when generation is done, so
        # cancellation could not be observed until then.
        streaming = on_delta is not None or cancel is not None
        if cancel is not None and cancel.is_set():
            raise LlmError("LLM_CANCELLED", "已取消生成")
        payload = {
            "model": str(model or self.model()),
            "messages": messages,
            "temperature": float(
                temperature if temperature is not None else self.config.get("temperature", 0.6)
            ),
            "max_tokens": int(
                max_tokens if max_tokens is not None else self.config.get("maxTokens", 4096)
            ),
            "stream": streaming,
        }
        if reasoning_effort:
            payload["reasoning_effort"] = str(reasoning_effort)
        if enable_thinking is not None and include_thinking_flags:
            # Different OpenAI-compatible hosts expose the Qwen/GLM switch
            # differently: top-level ``enable_thinking`` (DashScope) or a chat
            # template kwarg (vLLM / llama.cpp).  Send both; hosts that reject
            # unknown fields trigger the fallback below.
            payload["enable_thinking"] = bool(enable_thinking)
            payload["chat_template_kwargs"] = {"enable_thinking": bool(enable_thinking)}
        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "text/event-stream" if streaming else "application/json",
        }
        start = time.perf_counter()
        streamed: dict[str, Any] | None = None
        chunks: list[bytes] = []
        try:
            with self._client(timeout) as client:
                with client.stream("POST", endpoint, json=payload, headers=headers) as response:
                    if response.status_code in (401, 403):
                        raise LlmError(
                            "LLM_AUTH_FAILED",
                            "云端 API 拒绝了 Key",
                            _body_excerpt(response),
                        )
                    if response.status_code == 429:
                        raise LlmError(
                            "LLM_RATE_LIMITED",
                            "云端 API 触发限流，请稍后重试",
                            _body_excerpt(response),
                        )
                    if response.status_code >= 500:
                        raise LlmError(
                            "LLM_UPSTREAM",
                            f"云端服务错误（HTTP {response.status_code}）",
                            _body_excerpt(response),
                        )
                    if response.status_code in (400, 422) and (
                        reasoning_effort
                        or (include_thinking_flags and enable_thinking is not None)
                    ):
                        raise _RetryWithoutReasoning(_body_excerpt(response))
                    if response.status_code != 200:
                        raise LlmError(
                            "LLM_BAD_RESPONSE",
                            f"云端请求失败（HTTP {response.status_code}）",
                            _body_excerpt(response),
                        )
                    if streaming:
                        streamed = read_chat_stream(response.iter_lines(), on_delta=on_delta, cancel=cancel)
                    else:
                        for chunk in response.iter_bytes():
                            if cancel is not None and cancel.is_set():
                                raise LlmError("LLM_CANCELLED", "已取消生成")
                            chunks.append(chunk)
        except _RetryWithoutReasoning as exc:
            # Some OpenAI-compatible endpoints reject optional thinking fields;
            # drop the template flags first, then ``reasoning_effort``, so the
            # request keeps working whenever the provider rejects unknown keys.
            if include_thinking_flags and enable_thinking is not None:
                return self.chat(
                    messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    timeout=timeout,
                    cancel=cancel,
                    model=model,
                    on_delta=on_delta,
                    reasoning_effort=reasoning_effort,
                    enable_thinking=enable_thinking,
                    include_thinking_flags=False,
                )
            if reasoning_effort:
                return self.chat(
                    messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    timeout=timeout,
                    cancel=cancel,
                    model=model,
                    on_delta=on_delta,
                    reasoning_effort=None,
                    enable_thinking=None,
                    include_thinking_flags=False,
                )
            raise LlmError("LLM_BAD_RESPONSE", "云端请求被端点拒绝（HTTP 400）", exc.detail) from exc
        except LlmError:
            raise
        except Exception as exc:  # noqa: BLE001 - httpx raises several classes
            if _is_timeout(exc):
                raise LlmError("LLM_TIMEOUT", "云端请求超时", str(exc)) from exc
            raise LlmError("LLM_OFFLINE", "无法连接云端模型服务", str(exc)) from exc

        elapsed = int((time.perf_counter() - start) * 1000)
        if streamed is not None:
            content = str(streamed.get("content") or "").strip()
            if not content:
                raise LlmError("LLM_BAD_RESPONSE", "云端返回了空内容")
            usage_raw = streamed.get("usage") or {}
            return ChatResult(
                content=content,
                model=str(streamed.get("model") or self.model()),
                finish_reason=str(streamed.get("finish_reason") or ""),
                elapsed_ms=elapsed,
                usage={
                    "promptTokens": int(usage_raw.get("prompt_tokens") or 0),
                    "completionTokens": int(usage_raw.get("completion_tokens") or 0),
                },
                provider="cloud",
            )
        try:
            data = json.loads(b"".join(chunks).decode("utf-8", "replace"))
        except ValueError as exc:
            raise LlmError("LLM_BAD_RESPONSE", "云端返回的不是 JSON", str(exc)) from exc
        try:
            choice = (data.get("choices") or [])[0]
            content = choice["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LlmError("LLM_BAD_RESPONSE", "云端返回缺少 choices[0].message.content", str(exc)) from exc
        if not isinstance(content, str) or not content.strip():
            raise LlmError("LLM_BAD_RESPONSE", "云端返回了空内容")
        usage_raw = data.get("usage") or {}
        usage = {
            "promptTokens": int(usage_raw.get("prompt_tokens") or 0),
            "completionTokens": int(usage_raw.get("completion_tokens") or 0),
        }
        return ChatResult(
            content=content.strip(),
            model=str(data.get("model") or self.model()),
            finish_reason=str(choice.get("finish_reason") or ""),
            elapsed_ms=elapsed,
            usage=usage,
            provider="cloud",
        )

    def _client(self, timeout: float | None) -> Any:
        if self._client_factory:
            return self._client_factory()
        import httpx

        proxy = str(self.settings.section("download").get("proxy") or "").strip() or None
        return httpx.Client(
            timeout=max(10.0, float(timeout if timeout is not None else self.config.get("timeoutS", 180))),
            follow_redirects=True,
            proxy=proxy,
        )


def _body_excerpt(response: Any) -> str:
    try:
        return str(response.text or "")[:500]
    except Exception:  # noqa: BLE001
        return ""


def _is_timeout(exc: Exception) -> bool:
    name = type(exc).__name__.lower()
    return "timeout" in name or "timedout" in name
