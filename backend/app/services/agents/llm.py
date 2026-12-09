"""Provider-agnostic LLM adapter returning validated JSON.

Agents get no tools, no shell and no network. They receive text and return JSON that is
schema-validated by the caller. If no API key is configured the factory returns None and
the pipeline runs in explicitly labelled fixture mode instead of pretending to be live.
"""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any

import httpx

from app.config import Settings

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


class LLMError(RuntimeError):
    """The model call failed or returned unusable output."""


def _extract_json(text: str) -> dict[str, Any]:
    match = _JSON_BLOCK_RE.search(text)
    if not match:
        raise LLMError("model response contained no JSON object")
    try:
        parsed = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        raise LLMError(f"model returned malformed JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise LLMError("model returned JSON that is not an object")
    return parsed


class LLMClient(ABC):
    """Minimal interface: a system prompt plus one user message, JSON back."""

    name: str

    @abstractmethod
    async def complete_json(self, system: str, user: str) -> dict[str, Any]: ...


class AnthropicClient(LLMClient):
    def __init__(self, settings: Settings) -> None:
        if not settings.anthropic_api_key:
            raise LLMError("ANTHROPIC_API_KEY is not configured")
        self._key = settings.anthropic_api_key
        self._model = settings.anthropic_model
        self._timeout = settings.llm_timeout_seconds
        self._max_tokens = settings.llm_max_output_tokens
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
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            try:
                response = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    json=payload,
                    headers=headers,
                )
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise LLMError(f"Anthropic request failed: {exc}") from exc
        body = response.json()
        blocks = [b.get("text", "") for b in body.get("content", []) if b.get("type") == "text"]
        return _extract_json("\n".join(blocks))


class OpenAIClient(LLMClient):
    def __init__(self, settings: Settings) -> None:
        if not settings.openai_api_key:
            raise LLMError("OPENAI_API_KEY is not configured")
        self._key = settings.openai_api_key
        self._model = settings.openai_model
        self._timeout = settings.llm_timeout_seconds
        self._max_tokens = settings.llm_max_output_tokens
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
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            try:
                response = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    json=payload,
                    headers=headers,
                )
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise LLMError(f"OpenAI request failed: {exc}") from exc
        body = response.json()
        choices = body.get("choices") or []
        if not choices:
            raise LLMError("OpenAI returned no choices")
        return _extract_json(choices[0].get("message", {}).get("content") or "")


def build_llm_client(settings: Settings) -> LLMClient | None:
    """Return a client, or None when no credential is configured."""
    if not settings.llm_configured:
        return None
    if settings.llm_provider == "anthropic":
        return AnthropicClient(settings)
    if settings.llm_provider == "openai":
        return OpenAIClient(settings)
    return None
