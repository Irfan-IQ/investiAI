"""Gemini protocol and per-request credential tests; no external calls."""

from __future__ import annotations

import pytest

from app.config import Settings
from app.schemas.research import CreateRunRequest, ShockRequest
from app.services.agents.llm import GeminiClient, LLMError, build_llm_client


@pytest.mark.asyncio
async def test_gemini_uses_header_and_structured_json(monkeypatch: pytest.MonkeyPatch) -> None:
    captured = {}

    async def fake_post(url, *, payload, headers, timeout):
        captured.update(url=url, payload=payload, headers=headers, timeout=timeout)
        return {"candidates": [{"content": {"parts": [{"text": '{"outlook":"cautious"}'}]}}]}

    monkeypatch.setattr("app.services.agents.llm._post_json", fake_post)
    client = GeminiClient(Settings(_env_file=None), api_key="temporary-test-key")
    assert await client.complete_json("System instructions", "Verified evidence only") == {"outlook": "cautious"}
    assert captured["headers"]["x-goog-api-key"] == "temporary-test-key"
    assert "temporary-test-key" not in captured["url"]
    assert captured["payload"]["generationConfig"]["responseMimeType"] == "application/json"
    assert captured["payload"]["systemInstruction"]["parts"][0]["text"] == "System instructions"


@pytest.mark.asyncio
async def test_gemini_rejects_missing_candidate(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_post(*args, **kwargs):
        return {"candidates": []}

    monkeypatch.setattr("app.services.agents.llm._post_json", fake_post)
    with pytest.raises(LLMError, match="no usable candidate"):
        await GeminiClient(Settings(_env_file=None), api_key="temporary-test-key").complete_json("sys", "user")


def test_server_config_selects_gemini_and_request_secret_is_excluded() -> None:
    settings = Settings(_env_file=None, llm_provider="gemini", gemini_api_key="server-test-key")
    assert isinstance(build_llm_client(settings), GeminiClient)
    for request in (
        CreateRunRequest(ticker="TCS.NS", gemini_api_key="temporary-test-key"),
        ShockRequest(text="example", gemini_api_key="temporary-test-key"),
    ):
        assert "temporary-test-key" not in request.model_dump_json()


@pytest.mark.asyncio
async def test_gemini_falls_back_across_three_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    attempted_keys: list[str] = []

    async def fake_post(url, *, payload, headers, timeout):
        key = headers["x-goog-api-key"]
        attempted_keys.append(key)
        if key in {"key-1", "key-2"}:
            raise LLMError("rate limited")
        return {"candidates": [{"content": {"parts": [{"text": '{"outlook":"constructive"}'}]}}]}

    monkeypatch.setattr("app.services.agents.llm._post_json", fake_post)
    settings = Settings(
        _env_file=None,
        llm_provider="gemini",
        gemini_api_key="key-1",
        gemini_api_key_2="key-2",
        gemini_api_key_3="key-3",
    )
    client = build_llm_client(settings)
    assert isinstance(client, GeminiClient)
    result = await client.complete_json("sys", "user")
    assert result == {"outlook": "constructive"}
    assert attempted_keys == ["key-1", "key-2", "key-3"]
