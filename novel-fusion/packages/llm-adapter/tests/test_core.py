"""Tests for the L1 Provider Adapter core + provider implementations.

Covers:
- ``ChatRequest`` / ``ChatResponse`` / ``ChatError`` Pydantic models
- ``ModelClass.downgrade()`` ordering
- ``AnthropicProvider`` — auth check, error envelope, response shape (httpx mocked)
- ``OpenAICompatProvider`` — DeepSeek / Qwen factory wiring, response shape
- ``OllamaProvider`` — no auth, response shape, OLLAMA_HOST env var
- ``MiniMaxProvider`` — deterministic stub output
- ``StubProvider`` — same input = same output
- ``PromptCache`` — hit / miss / LRU eviction
- ``cost.estimate_cost`` — pricing table resolution
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from llm_adapter import (
    ChatError,
    ChatRequest,
    ChatResponse,
    ModelClass,
    PromptCache,
    StubProvider,
    chat_with_fallback,
    estimate_cost,
    estimate_cost_total,
)
from llm_adapter.providers import (
    AnthropicProvider,
    MiniMaxProvider,
    OllamaProvider,
    OpenAICompatProvider,
    deepseek_provider,
    qwen_provider,
)
from llm_adapter.providers.anthropic import AnthropicProvider as AP

# ---------------------------------------------------------------------------
# Core data models
# ---------------------------------------------------------------------------

def test_model_class_downgrade_order():
    assert ModelClass.PREMIUM.downgrade() == ModelClass.STANDARD
    assert ModelClass.STANDARD.downgrade() == ModelClass.CHEAP
    assert ModelClass.CHEAP.downgrade() == ModelClass.CHEAP


def test_chat_request_rejects_missing_messages():
    with pytest.raises(Exception):
        ChatRequest(model_class=ModelClass.STANDARD)  # type: ignore[call-arg]


def test_chat_response_rejects_negative_cost():
    with pytest.raises(Exception):
        ChatResponse(
            text="hi",
            tokens_in=1,
            tokens_out=1,
            latency_ms=1,
            model_used="m",
            model_class=ModelClass.CHEAP,
            cost_usd=-0.01,
        )


def test_chat_error_code_enum_is_closed():
    err = ChatError(code="auth_failed", message="x", provider="anthropic")
    assert err.code == "auth_failed"
    # An invalid code should be rejected by Pydantic.
    with pytest.raises(Exception):
        ChatError(code="not_a_real_code", message="x", provider="anthropic")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Anthropic provider (httpx monkey-patched)
# ---------------------------------------------------------------------------

def _make_httpx_response(status_code: int, body: dict | str) -> httpx.Response:
    if isinstance(body, dict):
        request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
        return httpx.Response(status_code=status_code, json=body, request=request)
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return httpx.Response(
        status_code=status_code, text=body, request=request
    )


@pytest.mark.asyncio
async def test_anthropic_provider_missing_key_returns_auth_error(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    provider = AnthropicProvider()
    req = ChatRequest(
        messages=[{"role": "user", "content": "hi"}],
        model_class=ModelClass.STANDARD,
    )
    result = await provider.chat(req)
    assert isinstance(result, ChatError)
    assert result.code == "auth_failed"
    assert result.provider == "anthropic"


@pytest.mark.asyncio
async def test_anthropic_provider_chat_returns_response_or_error(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    fake_body = {
        "content": [{"type": "text", "text": "Hello there!"}],
        "usage": {
            "input_tokens": 10,
            "output_tokens": 4,
            "cache_read_input_tokens": 0,
            "cache_creation_input_tokens": 7,
        },
    }
    fake_resp = _make_httpx_response(200, fake_body)
    fake_client = MagicMock()
    fake_client.post = AsyncMock(return_value=fake_resp)
    fake_client.aclose = AsyncMock()

    provider = AnthropicProvider(client=fake_client)  # type: ignore[arg-type]
    req = ChatRequest(
        messages=[{"role": "user", "content": "Hi"}],
        model_class=ModelClass.STANDARD,
    )
    result = await provider.chat(req)
    assert isinstance(result, ChatResponse)
    assert result.text == "Hello there!"
    assert result.tokens_in == 10
    assert result.tokens_out == 4
    assert result.cache_hit is True  # cache_creation_input_tokens > 0
    assert result.model_class == ModelClass.STANDARD
    assert result.cost_usd > 0


@pytest.mark.asyncio
async def test_anthropic_provider_http_error_returns_chat_error(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    fake_resp = _make_httpx_response(429, "rate limited")
    fake_client = MagicMock()
    fake_client.post = AsyncMock(return_value=fake_resp)
    fake_client.aclose = AsyncMock()
    provider = AnthropicProvider(client=fake_client)  # type: ignore[arg-type]
    req = ChatRequest(
        messages=[{"role": "user", "content": "Hi"}],
        model_class=ModelClass.CHEAP,
    )
    result = await provider.chat(req)
    assert isinstance(result, ChatError)
    assert result.code == "rate_limited"


# ---------------------------------------------------------------------------
# OpenAI-compat provider
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_openai_compat_supports_deepseek_qwen(monkeypatch):
    """Verify DeepSeek / Qwen factory wires the right model map and base URL."""
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    ds = deepseek_provider()
    assert ds.provider_id == "deepseek"
    assert ds.default_models[ModelClass.STANDARD] == "deepseek-chat"
    assert ds.default_models[ModelClass.PREMIUM] == "deepseek-reasoner"
    assert "deepseek.com" in ds._base_url  # type: ignore[attr-defined]

    qw = qwen_provider()
    assert qw.provider_id == "qwen"
    assert qw.default_models[ModelClass.STANDARD] == "qwen-plus"
    assert qw.default_models[ModelClass.PREMIUM] == "qwen-max"
    assert "dashscope" in qw._base_url  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_openai_compat_chat_returns_response(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    fake_body = {
        "choices": [{"message": {"role": "assistant", "content": "ok"}}],
        "usage": {"prompt_tokens": 8, "completion_tokens": 2},
    }
    req_obj = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    fake_resp = httpx.Response(200, json=fake_body, request=req_obj)
    fake_client = MagicMock()
    fake_client.post = AsyncMock(return_value=fake_resp)
    fake_client.aclose = AsyncMock()
    provider = OpenAICompatProvider(client=fake_client)  # type: ignore[arg-type]
    req = ChatRequest(
        messages=[{"role": "user", "content": "ping"}],
        model_class=ModelClass.CHEAP,
    )
    result = await provider.chat(req)
    assert isinstance(result, ChatResponse)
    assert result.text == "ok"
    assert result.tokens_in == 8
    assert result.tokens_out == 2


@pytest.mark.asyncio
async def test_openai_compat_missing_key_returns_auth_error(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    provider = OpenAICompatProvider(provider_id="azure_openai")
    req = ChatRequest(
        messages=[{"role": "user", "content": "ping"}],
        model_class=ModelClass.CHEAP,
    )
    result = await provider.chat(req)
    assert isinstance(result, ChatError)
    assert result.code == "auth_failed"


# ---------------------------------------------------------------------------
# Ollama provider — no auth
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_ollama_provider_no_auth(monkeypatch):
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    provider = OllamaProvider()
    # Ollama must accept calls with no env credentials configured.
    assert provider.provider_id == "ollama"
    fake_body = {
        "message": {"role": "assistant", "content": "pong"},
        "prompt_eval_count": 5,
        "eval_count": 3,
    }
    req_obj = httpx.Request("POST", "http://localhost:11434/api/chat")
    fake_resp = httpx.Response(200, json=fake_body, request=req_obj)
    fake_client = MagicMock()
    fake_client.post = AsyncMock(return_value=fake_resp)
    fake_client.aclose = AsyncMock()
    provider._client = fake_client  # type: ignore[attr-defined]
    req = ChatRequest(
        messages=[{"role": "user", "content": "ping"}],
        model_class=ModelClass.STANDARD,
    )
    result = await provider.chat(req)
    assert isinstance(result, ChatResponse)
    assert result.text == "pong"
    assert result.tokens_in == 5
    assert result.tokens_out == 3


@pytest.mark.asyncio
async def test_ollama_provider_unreachable_returns_chat_error():
    provider = OllamaProvider(base_url="http://127.0.0.1:1")  # nothing listening
    req = ChatRequest(
        messages=[{"role": "user", "content": "ping"}],
        model_class=ModelClass.CHEAP,
    )
    result = await provider.chat(req)
    assert isinstance(result, ChatError)
    assert result.code == "provider_unreachable"


# ---------------------------------------------------------------------------
# MiniMax-M3 deterministic stub
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_minimax_provider_deterministic():
    provider = MiniMaxProvider()
    req = ChatRequest(
        messages=[{"role": "user", "content": "hi"}],
        model_class=ModelClass.STANDARD,
    )
    r1 = await provider.chat(req)
    r2 = await provider.chat(req)
    assert isinstance(r1, ChatResponse) and isinstance(r2, ChatResponse)
    assert r1.text == r2.text  # deterministic
    assert "MiniMax-standard" in r1.text
    assert r1.model_class == ModelClass.STANDARD


# ---------------------------------------------------------------------------
# StubProvider
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_stub_provider_deterministic(tmp_path):
    cache_file = tmp_path / "stub.json"
    provider = StubProvider(cache_path=cache_file)
    req = ChatRequest(
        messages=[{"role": "user", "content": "hello"}],
        model_class=ModelClass.CHEAP,
    )
    a = await provider.chat(req)
    b = await provider.chat(req)
    assert isinstance(a, ChatResponse) and isinstance(b, ChatResponse)
    assert a.text == b.text
    assert a.tokens_in == b.tokens_in
    # The second call should record an additional hit on the cache.
    assert provider.call_count == 2
    # Cache file should now exist (best-effort persist).
    assert cache_file.is_file()


# ---------------------------------------------------------------------------
# PromptCache
# ---------------------------------------------------------------------------

def test_cache_hit_returns_same_key():
    cache = PromptCache(max_size=10)
    segment = "novel-fusion rules v1: never use AI-tell adjectives."
    key1 = cache.store(segment)
    # Second store of the same segment must return the same key.
    key2 = cache.store(segment)
    assert key1 == key2
    assert cache.lookup(segment) == key1


def test_cache_lru_eviction():
    cache = PromptCache(max_size=2)
    k1 = cache.store("a")
    k2 = cache.store("b")
    k3 = cache.store("c")  # evicts "a"
    assert cache.lookup("a") is None
    assert cache.lookup("b") == k2
    assert cache.lookup("c") == k3
    # Touch "b" — should now be most-recently used, so adding "d" evicts "c".
    cache.lookup("b")
    cache.store("d")
    assert cache.lookup("c") is None
    assert cache.lookup("b") == k2
    assert cache.lookup("d") is not None
    assert k1 != k2 != k3  # each distinct segment hashes to a distinct key


def test_cache_handles_none():
    cache = PromptCache()
    assert cache.lookup(None) is None  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        cache.store(None)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# cost.estimate_cost
# ---------------------------------------------------------------------------

def test_cost_estimation_matches_pricing_table():
    # Standard tier for anthropic: (0.003, 0.015) per 1k tokens
    in_cost = estimate_cost("anthropic", ModelClass.STANDARD, 1000, is_output=False)
    assert in_cost == pytest.approx(0.003, rel=1e-6)
    out_cost = estimate_cost("anthropic", ModelClass.STANDARD, 1000, is_output=True)
    assert out_cost == pytest.approx(0.015, rel=1e-6)
    total = estimate_cost_total("anthropic", ModelClass.STANDARD, 1000, 1000)
    assert total == pytest.approx(0.018, rel=1e-6)


def test_cost_ollama_is_free():
    assert estimate_cost("ollama", ModelClass.PREMIUM, 100_000) == 0.0


def test_cost_zero_tokens_returns_zero():
    assert estimate_cost("anthropic", ModelClass.CHEAP, 0) == 0.0
    assert estimate_cost("anthropic", ModelClass.CHEAP, -5) == 0.0


def test_get_pricing_table_includes_all_providers():
    table = None  # type: ignore[assignment]
    from llm_adapter.cost import get_pricing_table
    table = get_pricing_table()
    assert "anthropic" in table
    assert "azure_openai" in table
    assert "ollama" in table
    assert "minimax" in table
    assert "stub" in table
    assert "cheap" in table["anthropic"]
    assert "premium" in table["anthropic"]
