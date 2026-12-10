"""Provider-agnostic LLM adapter returning validated JSON.

Agents get no tools, no shell and no network. They receive text and return JSON that is
schema-validated by the caller. If no API key is configured the factory returns None and
the pipeline runs in explicitly labelled fixture mode instead of pretending to be live.
"""

from __future__ import annotations

import asyncio
import json
from abc import ABC, abstractmethod
from typing import Any

import httpx

from app.config import Settings

MAX_PROMPT_CHARS = 32_000
MAX_RESPONSE_CHARS = 32_000


class LLMError(RuntimeError):
    """The model call failed or returned unusable output."""


def _extract_json(text: str) -> dict[str, Any]:
    if len(text) > MAX_RESPONSE_CHARS:
        raise LLMError("model response exceeded size limit")
    start = text.find("{")
    if start < 0:
        raise LLMError("model response contained no JSON object")
    try:
        parsed, _ = json.JSONDecoder().raw_decode(text[start:])
    except json.JSONDecodeError as exc:
        raise LLMError(f"model returned malformed JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise LLMError("model returned JSON that is not an object")
    return parsed


async def _post_json(
    url: str, *, payload: dict[str, Any], headers: dict[str, str], timeout: float
) -> dict[str, Any]:
    if len(str(payload.get("system", ""))) + sum(
        len(str(message)) for message in payload.get("messages", [])
    ) > MAX_PROMPT_CHARS:
        raise LLMError("model prompt exceeded size limit")
    async with httpx.AsyncClient(timeout=timeout) as client:
        for attempt in range(2):
            try:
                response = await client.post(url, json=payload, headers=headers)
                response.raise_for_status()
                body = response.json()
                if not isinstance(body, dict):
                    raise LLMError("model provider returned an invalid response shape")
                return body
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt:
                    raise LLMError("model provider unavailable") from exc
            except httpx.HTTPStatusError as exc:
                if attempt or exc.response.status_code not in {429, 500, 502, 503, 504}:
                    raise LLMError("model provider returned an error") from exc
            except ValueError as exc:
                raise LLMError("model provider returned invalid JSON") from exc
            await asyncio.sleep(0.2)
    raise LLMError("model provider unavailable")


class LLMClient(ABC):
    """Minimal interface: a system prompt plus one user message, JSON back."""

    name: str

    @abstractmethod
    async def complete_json(self, system: str, user: str) -> dict[str, Any]: ...


class AnthropicClient(LLMClient):
    def __init__(self, settings: Settings) -> None:
        if not settings.anthropic_api_key:
            raise LLMError("ANTHROPIC_API_KEY is not configured")
        self._key = settings.anthropic_api_key.get_secret_value()
        self._model = settings.anthropic_model
        self._timeout = settings.llm_timeout_seconds
        self._max_tokens = min(settings.llm_max_output_tokens, 4096)
        self.name = f"anthropic:{settings.anthropic_model}"

    async def complete_json(self, system: str, user: str) -> dict[str, Any]:
        payload = {
            "model": self._model,
            "max_tokens": self._max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        headers = {
            "x-api-key": self._key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        body = await _post_json(
            "https://api.anthropic.com/v1/messages",
            payload=payload, headers=headers, timeout=self._timeout,
        )
        blocks = [b.get("text", "") for b in body.get("content", []) if b.get("type") == "text"]
        return _extract_json("\n".join(blocks))


class OpenAIClient(LLMClient):
    def __init__(self, settings: Settings) -> None:
        if not settings.openai_api_key:
            raise LLMError("OPENAI_API_KEY is not configured")
        self._key = settings.openai_api_key.get_secret_value()
        self._model = settings.openai_model
        self._timeout = settings.llm_timeout_seconds
        self._max_tokens = min(settings.llm_max_output_tokens, 4096)
        self.name = f"openai:{settings.openai_model}"

    async def complete_json(self, system: str, user: str) -> dict[str, Any]:
        payload = {
            "model": self._model,
            "max_completion_tokens": self._max_tokens,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self._key}",
            "content-type": "application/json",
        }
        body = await _post_json(
            "https://api.openai.com/v1/chat/completions",
            payload=payload, headers=headers, timeout=self._timeout,
        )
        choices = body.get("choices") or []
        if not choices:
            raise LLMError("OpenAI returned no choices")
        return _extract_json(choices[0].get("message", {}).get("content") or "")


class GeminiClient(LLMClient):
    """Gemini generateContent adapter with multi-key fallback; credentials stay in the request header."""

    def __init__(self, settings: Settings, api_key: str | None = None) -> None:
        keys = [api_key.strip()] if api_key and api_key.strip() else settings.gemini_keys()
        if not keys:
            raise LLMError("GEMINI_API_KEY is not configured")
        self._keys = keys
        self._key = keys[0]
        self._model = settings.gemini_model
        self._timeout = settings.llm_timeout_seconds
        self._max_tokens = min(settings.llm_max_output_tokens, 4096)
        self.name = f"gemini:{self._model}"

    async def complete_json(self, system: str, user: str) -> dict[str, Any]:
        if len(system) + len(user) > MAX_PROMPT_CHARS:
            raise LLMError("model prompt exceeded size limit")
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "maxOutputTokens": self._max_tokens,
            },
        }
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self._model}:generateContent"
        last_error: LLMError | None = None
        for key in self._keys:
            try:
                body = await _post_json(
                    url,
                    payload=payload,
                    headers={"x-goog-api-key": key, "content-type": "application/json"},
                    timeout=self._timeout,
                )
                parts = body["candidates"][0]["content"]["parts"]
                answer = "\n".join(part["text"] for part in parts if isinstance(part.get("text"), str))
                return _extract_json(answer)
            except LLMError as exc:
                last_error = exc
            except (KeyError, IndexError, TypeError) as exc:
                raise LLMError("Gemini returned no usable candidate") from exc
        raise last_error or LLMError("Gemini request failed")


def build_llm_client(settings: Settings) -> LLMClient | None:
    """Return a client, or None when no credential is configured."""
    if not settings.llm_configured:
        return None
    if settings.llm_provider == "anthropic":
        return AnthropicClient(settings)
    if settings.llm_provider == "openai":
        return OpenAIClient(settings)
    if settings.llm_provider == "gemini":
        return GeminiClient(settings)
    return None
