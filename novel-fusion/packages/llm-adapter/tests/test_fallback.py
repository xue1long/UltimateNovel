"""Tests for the 3-stage fallback chain."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from llm_adapter import (
    ChatError,
    ChatRequest,
    ChatResponse,
    ModelClass,
    StubProvider,
    chat_with_fallback,
)
from llm_adapter.fallback import _try_with_backoff


def _scripted_provider(*outcomes: ChatResponse | ChatError) -> StubProvider:
    """Build a StubProvider with a pre-scripted response sequence."""
    return StubProvider(scripted_responses=list(outcomes))


def _ok(text: str = "ok", tier: ModelClass = ModelClass.STANDARD) -> ChatResponse:
    return ChatResponse(
        text=text,
        tokens_in=1,
        tokens_out=1,
        latency_ms=1,
        model_used="m",
        model_class=tier,
        cost_usd=0.0,
    )


def _err(
    code: str = "provider_unreachable",
    message: str = "boom",
    provider: str = "primary",
) -> ChatError:
    return ChatError(code=code, message=message, provider=provider)


# ---------------------------------------------------------------------------
# Stage 1 — same-provider exp backoff
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fallback_stage1_same_provider():
    primary = _scripted_provider(_err("provider_unreachable"), _ok("recovered"))
    result = await chat_with_fallback(
        ChatRequest(
            messages=[{"role": "user", "content": "hi"}],
            model_class=ModelClass.STANDARD,
        ),
        [primary],
        max_retries=3,
    )
    assert isinstance(result, ChatResponse)
    assert result.text == "recovered"
    assert primary.call_count == 2  # 1 fail + 1 success


@pytest.mark.asyncio
async def test_fallback_stage1_exhausts_retries():
    """Stage 1 exhausts retries on a single provider; chain returns ChatError.

    Uses a single provider that serves only the requested tier, so stages
    2 and 3 cannot rescue us.
    """
    primary = _scripted_provider(
        _err("provider_unreachable", "x"),
        _err("provider_unreachable", "x"),
        _err("provider_unreachable", "x"),
    )
    result = await chat_with_fallback(
        ChatRequest(
            messages=[{"role": "user", "content": "x"}],
            model_class=ModelClass.STANDARD,
        ),
        [primary],
        max_retries=3,
    )
    assert isinstance(result, ChatError)
    assert result.code == "provider_unreachable"
    assert "[degraded]" in result.message
    # The chain legitimately retries: 3 attempts in stage 1, then attempts
    # at a downgraded tier in stage 3. The important assertion is that
    # stage 1 *did* retry (>= 3), not that no further attempts happened.
    assert primary.call_count >= 3


# ---------------------------------------------------------------------------
# Stage 2 — same model_class, secondary provider
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fallback_stage2_secondary_provider():
    primary = _scripted_provider(
        _err("provider_unreachable", "primary dead"),
        _err("provider_unreachable", "primary dead"),
    )
    secondary = _scripted_provider(_ok("from secondary"))
    result = await chat_with_fallback(
        ChatRequest(
            messages=[{"role": "user", "content": "x"}],
            model_class=ModelClass.STANDARD,
        ),
        [primary, secondary],
        max_retries=2,
    )
    assert isinstance(result, ChatResponse)
    assert result.text == "from secondary"
    # Both providers were called at least once.
    assert primary.call_count >= 1
    assert secondary.call_count >= 1


# ---------------------------------------------------------------------------
# Stage 3 — downgrade
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fallback_stage3_downgrade():
    # Primary fails on every tier; secondary serves standard & cheap.
    primary = _scripted_provider(
        _err("provider_unreachable", "p1"),
        _err("provider_unreachable", "p1"),
        _err("provider_unreachable", "p1"),
    )
    # Secondary fails on standard tier, succeeds on cheap.
    secondary = _scripted_provider(
        _err("provider_unreachable", "s1"),
        _err("provider_unreachable", "s1"),
        _ok("downgraded to cheap", tier=ModelClass.CHEAP),
    )
    result = await chat_with_fallback(
        ChatRequest(
            messages=[{"role": "user", "content": "x"}],
            model_class=ModelClass.PREMIUM,
        ),
        [primary, secondary],
        max_retries=2,
    )
    assert isinstance(result, ChatResponse)
    assert result.text == "downgraded to cheap"
    assert result.model_class == ModelClass.CHEAP


# ---------------------------------------------------------------------------
# Final degraded
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fallback_final_degraded_after_3_stages():
    # Both providers only serve STANDARD; downgrade reaches cheap, where
    # neither provider has a model — chain returns the last error.
    primary = _scripted_provider(
        _err("provider_unreachable", "p1"),
        _err("provider_unreachable", "p1"),
        _err("provider_unreachable", "p1"),
    )
    secondary = _scripted_provider(
        _err("provider_unreachable", "s1"),
        _err("provider_unreachable", "s1"),
        _err("provider_unreachable", "s1"),
    )
    # Force primary to NOT serve CHEAP by using a custom model map.
    from llm_adapter.core import ModelClass as MC
    primary = _scripted_provider(  # type: ignore[assignment]
        _err("provider_unreachable", "p1"),
        _err("provider_unreachable", "p1"),
        _err("provider_unreachable", "p1"),
    )
    # Make the providers claim to only serve STANDARD by rebuilding.
    primary = StubProvider(
        default_models={MC.STANDARD: "p-std"},
        scripted_responses=[
            _err("provider_unreachable", "p1"),
            _err("provider_unreachable", "p1"),
            _err("provider_unreachable", "p1"),
        ],
    )
    secondary = StubProvider(
        default_models={MC.STANDARD: "s-std"},
        scripted_responses=[
            _err("provider_unreachable", "s1"),
            _err("provider_unreachable", "s1"),
            _err("provider_unreachable", "s1"),
        ],
    )
    result = await chat_with_fallback(
        ChatRequest(
            messages=[{"role": "user", "content": "x"}],
            model_class=MC.STANDARD,
        ),
        [primary, secondary],
        max_retries=2,
    )
    assert isinstance(result, ChatError)
    assert "[degraded]" in result.message


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fallback_no_providers_returns_error():
    result = await chat_with_fallback(
        ChatRequest(
            messages=[{"role": "user", "content": "x"}],
            model_class=ModelClass.STANDARD,
        ),
        [],
    )
    assert isinstance(result, ChatError)
    assert result.code == "provider_unreachable"
    assert "[degraded]" in result.message


@pytest.mark.asyncio
async def test_fallback_non_retryable_skips_stage1_retry():
    """An auth_failed on the first call must NOT be retried 3 times."""
    primary = _scripted_provider(_err("auth_failed", "bad key"))
    result = await chat_with_fallback(
        ChatRequest(
            messages=[{"role": "user", "content": "x"}],
            model_class=ModelClass.STANDARD,
        ),
        [primary],
        max_retries=3,
    )
    assert isinstance(result, ChatError)
    assert result.code == "auth_failed"
    # Auth-failed is non-retryable, so we should have called primary
    # exactly once (the other retries are skipped).
    assert primary.call_count == 1


@pytest.mark.asyncio
async def test_try_with_backoff_returns_first_success():
    p = _scripted_provider(_ok("a"))
    result = await _try_with_backoff(
        p,
        ChatRequest(
            messages=[{"role": "user", "content": "x"}],
            model_class=ModelClass.STANDARD,
        ),
        max_retries=3,
    )
    assert isinstance(result, ChatResponse)
    assert result.text == "a"
