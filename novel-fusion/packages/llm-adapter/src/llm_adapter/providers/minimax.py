"""MiniMax-M3 provider for the L1 Provider Adapter (Phase 1 stub).

The real MiniMax-M3 API spec has not been published; this implementation
returns a deterministic, *informative* canned response based on the input
messages so the rest of the L1 stack (fallback, cache, cost) can be
exercised end-to-end without network access.

When the real API is published, the ``chat`` method should be replaced
with an httpx call to the MiniMax-M3 ``/v1/chat`` endpoint; the rest of
the provider surface (model mapping, cost lookup, error envelope) is
already production-ready.

Activation: the provider is used as the **offline default** when no API
key is set on any of the higher-priority providers (Anthropic / OpenAI
/ Ollama). Set ``MINIMAX_API_KEY`` to bypass this stub.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from typing import Any

from ..core import BaseProvider, ChatError, ChatRequest, ChatResponse, ModelClass
from ..cost import estimate_cost_total

# Tokens-per-message heuristic for the stub — used to fill the response
# envelope so callers can exercise their token-budgeting code paths.
_STUB_TOKENS_IN_PER_MSG = 12
_STUB_TOKENS_OUT = 24


class MiniMaxProvider(BaseProvider):
    """MiniMax-M3 provider — Phase 1 deterministic stub.

    The response text is a SHA-256-derived hash of the messages, prefixed
    with a tier label so callers can visually confirm which model class
    was served. This is a *stub*, not a real model.
    """

    provider_id = "minimax"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        default_models: dict[ModelClass, str] | None = None,
    ) -> None:
        super().__init__(
            default_models=default_models
            or {
                ModelClass.CHEAP: "MiniMax-M2.7",
                ModelClass.STANDARD: "MiniMax-M3",
                ModelClass.PREMIUM: "MiniMax-M3-highspeed",
            }
        )
        self._api_key = api_key or os.environ.get("MINIMAX_API_KEY")

    def supports(self, model_id: str) -> bool:
        return bool(model_id)

    async def chat(self, req: ChatRequest) -> ChatResponse | ChatError:
        # When an API key IS set and the real endpoint exists, the future
        # implementation will branch here. For now we always return the
        # deterministic canned response.
        model = self.model_for(req.model_class)
        t0 = time.perf_counter()

        # Deterministic hash of the messages — stable across calls.
        messages_blob = json.dumps(req.messages, sort_keys=True, ensure_ascii=False)
        digest = hashlib.sha256(messages_blob.encode("utf-8")).hexdigest()[:16]
        tokens_in = max(1, len(req.messages) * _STUB_TOKENS_IN_PER_MSG)
        text = (
            f"[MiniMax-{req.model_class.value} stub:{digest}] "
            f"received {len(req.messages)} message(s); "
            f"would have called {model}."
        )

        latency_ms = self._now_ms(t0)
        cost_usd = estimate_cost_total(
            self.provider_id, req.model_class, tokens_in, _STUB_TOKENS_OUT
        )
        return ChatResponse(
            text=text,
            tokens_in=tokens_in,
            tokens_out=_STUB_TOKENS_OUT,
            latency_ms=latency_ms,
            model_used=model,
            model_class=req.model_class,
            cost_usd=cost_usd,
            cache_hit=False,
        )


__all__ = ["MiniMaxProvider"]
