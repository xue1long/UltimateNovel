"""L1 Provider Adapter core — chat() contract surface (Phase 1 implementation).

Layer 1 of the 8-layer novel-fusion architecture.
See docs/novel-fusion-design.md §2.1 and adr/0002-novel-fusion-phase1-implementation.md §2.

This module defines:
- ``ModelClass`` — three-tier routing enum (cheap / standard / premium).
- ``ChatRequest`` / ``ChatResponse`` / ``ChatError`` — Pydantic v2 wire models.
- ``ProviderAdapter`` — async Protocol every concrete provider must satisfy.
- ``BaseProvider`` — convenience base class implementing ``estimate_cost`` and
  the shared ``_record`` hook used by all providers for telemetry / caching.
- ``route`` — synchronous helper that picks the cheapest provider capable of
  serving a given model_class.

Phase 1 ships with 6 working providers (Anthropic, OpenAI-compat, Ollama,
MiniMax, deterministic stub, and a passthrough stub for tests) plus a
3-stage fallback chain (``fallback.chat_with_fallback``) and a USD cost
estimator that reads pricing tables from ``.claude/rules.json``.
"""
from __future__ import annotations

import os
import time
from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

__version__ = "1.0.0"


# ---------------------------------------------------------------------------
# Model routing enum
# ---------------------------------------------------------------------------

class ModelClass(str, Enum):
    """Three-tier service class — maps to a pricing column in rules.json."""

    CHEAP = "cheap"
    STANDARD = "standard"
    PREMIUM = "premium"

    def downgrade(self) -> "ModelClass":
        """Return the next-cheaper tier; PREMIUM -> STANDARD -> CHEAP -> CHEAP."""
        order = [ModelClass.PREMIUM, ModelClass.STANDARD, ModelClass.CHEAP]
        idx = order.index(self)
        return order[min(idx + 1, len(order) - 1)]


# ---------------------------------------------------------------------------
# Pydantic wire models
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    """Request envelope passed to ``ProviderAdapter.chat``."""

    model_config = ConfigDict(extra="allow")

    messages: list[dict[str, Any]] = Field(..., description="OpenAI-style messages array")
    model_class: ModelClass = Field(..., description="Routing tier")
    max_tokens: int | None = Field(default=None, ge=1)
    stream: bool = Field(default=False)
    cacheable_rules_segment: str | None = Field(
        default=None,
        description="Byte-identical rules prefix; if matched in cache, providers "
        "may attach cache_control: ephemeral to the matching content block.",
    )
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)


class ChatResponse(BaseModel):
    """Successful response envelope."""

    text: str
    tokens_in: int = Field(ge=0)
    tokens_out: int = Field(ge=0)
    latency_ms: int = Field(ge=0)
    model_used: str
    model_class: ModelClass
    cost_usd: float = Field(ge=0.0)
    cache_hit: bool = False


class ChatError(BaseModel):
    """Failure envelope — never raise; always return one of these.

    Codes are part of the public contract; new codes are additive and must
    be appended to ``ErrorCode`` in this module.
    """

    code: Literal[
        "provider_unreachable",
        "rate_limited",
        "context_overflow",
        "auth_failed",
        "budget_exceeded",
    ]
    message: str
    provider: str
    retry_after_ms: int | None = None


# ---------------------------------------------------------------------------
# Protocol — what every provider must implement
# ---------------------------------------------------------------------------

@runtime_checkable
class ProviderAdapter(Protocol):
    """The 3-method contract every L1 provider must satisfy."""

    provider_id: str

    async def chat(self, req: ChatRequest) -> ChatResponse | ChatError: ...

    def supports(self, model_id: str) -> bool: ...

    def estimate_cost(self, model_class: ModelClass, n_tokens: int) -> float: ...


# ---------------------------------------------------------------------------
# Base class — shared glue for the 5 concrete providers
# ---------------------------------------------------------------------------

class BaseProvider(ABC):
    """Common base — implements ``estimate_cost`` and a simple latency timer."""

    provider_id: str = "base"

    def __init__(self, *, default_models: dict[ModelClass, str] | None = None) -> None:
        self.default_models: dict[ModelClass, str] = default_models or {}

    # ---- abstract surface -------------------------------------------------

    @abstractmethod
    async def chat(self, req: ChatRequest) -> ChatResponse | ChatError: ...

    @abstractmethod
    def supports(self, model_id: str) -> bool: ...

    # ---- default cost impl — concrete providers override estimate_cost --

    def estimate_cost(self, model_class: ModelClass, n_tokens: int) -> float:
        """Default cost lookup — delegates to ``cost.estimate_cost`` if loaded.

        Concrete providers can override this to use their own pricing table;
        the default implementation reads from rules.json when available and
        falls back to zero for missing tiers (which should not happen in
        production but allows tests to run without a rules.json).
        """
        # Local import — avoids a circular dependency at module import time.
        from .cost import estimate_cost as _estimate_cost

        return _estimate_cost(self.provider_id, model_class, n_tokens)

    # ---- helpers ---------------------------------------------------------

    def model_for(self, model_class: ModelClass) -> str:
        """Resolve a concrete model id for a given tier.

        Raises ``KeyError`` if the provider does not serve that tier — callers
        are expected to catch that in the fallback chain.
        """
        if model_class not in self.default_models:
            raise KeyError(
                f"provider {self.provider_id!r} does not serve tier {model_class.value!r}"
            )
        return self.default_models[model_class]

    def _now_ms(self, t0: float) -> int:
        return int((time.perf_counter() - t0) * 1000)


# ---------------------------------------------------------------------------
# Routing helper
# ---------------------------------------------------------------------------

def route(
    model_class: ModelClass,
    providers: list[ProviderAdapter],
) -> ProviderAdapter | None:
    """Pick the first provider that claims to serve ``model_class``.

    Returns ``None`` if no provider can serve the tier — callers must decide
    whether to downgrade, mark degraded, or fail-fast.
    """
    for p in providers:
        try:
            default = getattr(p, "default_models", None) or {}
            if model_class in default:
                return p
        except Exception:  # pragma: no cover - defensive
            continue
    return None


# ---------------------------------------------------------------------------
# Error classification helper — used by all providers
# ---------------------------------------------------------------------------

def classify_http_error(
    provider_id: str,
    status_code: int,
    body: str,
) -> ChatError:
    """Map an HTTP status + body to a typed ``ChatError``.

    Rules:
        401, 403  -> auth_failed
        429       -> rate_limited
        400, 413  -> context_overflow
        5xx, network -> provider_unreachable
    """
    if status_code in (401, 403):
        return ChatError(
            code="auth_failed",
            message=f"HTTP {status_code}: {body[:200]}",
            provider=provider_id,
        )
    if status_code == 429:
        return ChatError(
            code="rate_limited",
            message=f"HTTP 429: {body[:200]}",
            provider=provider_id,
            retry_after_ms=1000,
        )
    if status_code in (400, 413) and ("context" in body.lower() or "token" in body.lower()):
        return ChatError(
            code="context_overflow",
            message=f"HTTP {status_code}: {body[:200]}",
            provider=provider_id,
        )
    return ChatError(
        code="provider_unreachable",
        message=f"HTTP {status_code}: {body[:200]}",
        provider=provider_id,
    )


__all__ = [
    "ModelClass",
    "ChatRequest",
    "ChatResponse",
    "ChatError",
    "ProviderAdapter",
    "BaseProvider",
    "route",
    "classify_http_error",
    "__version__",
]
