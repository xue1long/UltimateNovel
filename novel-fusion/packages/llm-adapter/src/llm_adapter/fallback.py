"""3-stage fallback chain for the L1 Provider Adapter.

Implements the chain described in ADR-0002 §2 (Phase 0 D2):

    Stage 1: same provider, exponential backoff (``max_retries`` attempts)
    Stage 2: same model_class, secondary provider (next in the list)
    Stage 3: downgrade model_class (premium → standard → cheap) and retry
             the first provider that can serve the cheaper tier.

If all three stages exhaust, the last ``ChatError`` is returned with
``message`` annotated as ``[degraded]`` so the upstream caller (L3
orchestrator) can mark the workflow as degraded.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Iterable

from .core import (
    ChatError,
    ChatRequest,
    ChatResponse,
    ModelClass,
    ProviderAdapter,
)

_log = logging.getLogger(__name__)

# Errors that are *transient* and worth retrying. Context overflow and
# auth failures are not retryable — they will fail the same way on every
# attempt.
_RETRYABLE_CODES = frozenset({"provider_unreachable", "rate_limited"})

# Default exponential backoff sequence, in milliseconds.
_DEFAULT_BACKOFF_MS = (100, 300, 900)


async def _try_with_backoff(
    provider: ProviderAdapter,
    req: ChatRequest,
    *,
    max_retries: int,
    backoff_ms: Iterable[int] = _DEFAULT_BACKOFF_MS,
) -> ChatResponse | ChatError:
    """Stage 1: same provider, exponential backoff."""
    backoff_iter = iter(backoff_ms)
    last_result: ChatResponse | ChatError | None = None
    for attempt in range(max_retries):
        result = await provider.chat(req)
        if isinstance(result, ChatResponse):
            return result
        last_result = result
        # Non-retryable: bail out immediately.
        if result.code not in _RETRYABLE_CODES:
            return result
        # No more backoff budget?
        if attempt < max_retries - 1:
            try:
                wait_ms = next(backoff_iter)
            except StopIteration:
                wait_ms = 300
            await asyncio.sleep(wait_ms / 1000.0)
    return last_result  # type: ignore[return-value]


def _next_cheaper_tier(current: ModelClass) -> ModelClass:
    return current.downgrade()


async def chat_with_fallback(
    req: ChatRequest,
    providers: list[ProviderAdapter],
    *,
    max_retries: int = 3,
) -> ChatResponse | ChatError:
    """Run the 3-stage fallback chain.

    Args:
        req: The original ``ChatRequest`` (we mutate ``model_class`` in
            stage 3 to downgrade the tier).
        providers: Ordered list of providers; earlier entries have higher
            priority. At least one provider that can serve ``req.model_class``
            is required for stage 1+2 to make sense.
        max_retries: Stage-1 retry budget.

    Returns:
        ``ChatResponse`` on success; ``ChatError`` (with ``[degraded]`` tag
        on the message) when all 3 stages fail.
    """
    if not providers:
        return ChatError(
            code="provider_unreachable",
            message="[degraded] no providers configured",
            provider="<none>",
        )

    # ---- Stage 1: same provider, exp backoff -----------------------------
    last_error: ChatError | None = None
    primary = providers[0]
    result = await _try_with_backoff(primary, req, max_retries=max_retries)
    if isinstance(result, ChatResponse):
        return result
    last_error = result if isinstance(result, ChatError) else None
    if last_error is not None and last_error.code not in _RETRYABLE_CODES:
        # Non-retryable error on primary. Skip stages 2 + 3 when the failure
        # is one that downgrade / secondary provider cannot fix:
        #   - auth_failed        : same key, same result
        #   - rate_limited       : account-level, not tier-level
        #   - budget_exceeded    : account-level
        # Context overflow, on the other hand, MAY be rescued by a smaller
        # tier, so we still fall through for that one code.
        if last_error.code in {"auth_failed", "rate_limited", "budget_exceeded"}:
            if "[degraded]" not in last_error.message:
                last_error = last_error.model_copy(
                    update={"message": f"[degraded] {last_error.message}"}
                )
            return last_error
        _log.debug("primary non-retryable: %s — falling through to stage 3", last_error.code)

    # ---- Stage 2: same model_class, secondary provider -------------------
    for secondary in providers[1:]:
        try:
            if req.model_class not in (getattr(secondary, "default_models", {}) or {}):
                continue
        except Exception:
            continue
        result = await _try_with_backoff(secondary, req, max_retries=2)
        if isinstance(result, ChatResponse):
            return result
        if isinstance(result, ChatError):
            last_error = result
        if isinstance(result, ChatError) and result.code not in _RETRYABLE_CODES:
            # Same skip rule as above: a non-retryable error from the
            # secondary won't be rescued by further downgrades.
            if result.code in {"auth_failed", "rate_limited", "budget_exceeded"}:
                if "[degraded]" not in result.message:
                    result = result.model_copy(
                        update={"message": f"[degraded] {result.message}"}
                    )
                return result
            break  # context_overflow — try a cheaper tier in stage 3

    # ---- Stage 3: downgrade model_class ----------------------------------
    current_class = req.model_class
    while True:
        cheaper = _next_cheaper_tier(current_class)
        if cheaper == current_class:
            break  # already at the bottom (cheap)
        current_class = cheaper
        # Mutate a copy so we don't surprise the caller.
        downgraded = req.model_copy(update={"model_class": current_class})
        for provider in providers:
            if current_class not in (getattr(provider, "default_models", {}) or {}):
                continue
            result = await _try_with_backoff(provider, downgraded, max_retries=2)
            if isinstance(result, ChatResponse):
                return result
            if isinstance(result, ChatError):
                last_error = result
                if result.code not in _RETRYABLE_CODES:
                    break
        # Continue downgrading until we reach CHEAP.

    # ---- Final: degraded marker ------------------------------------------
    if last_error is None:
        # Should not happen — at least the primary's last error should be
        # available. Defensive default.
        return ChatError(
            code="provider_unreachable",
            message="[degraded] all stages failed (no error captured)",
            provider="<unknown>",
        )
    if "[degraded]" not in last_error.message:
        last_error = last_error.model_copy(
            update={"message": f"[degraded] {last_error.message}"}
        )
    return last_error


__all__ = ["chat_with_fallback"]
