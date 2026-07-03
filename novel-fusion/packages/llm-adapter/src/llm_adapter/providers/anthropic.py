"""Anthropic (Claude) provider for the L1 Provider Adapter.

Implements ``ProviderAdapter`` against Anthropic's ``/v1/messages`` endpoint.

Auth: ``ANTHROPIC_API_KEY`` env var (or the explicit ``api_key`` kwarg).
Tier -> model mapping:
    cheap    -> claude-haiku-4-5
    standard -> claude-sonnet-4-5
    premium  -> claude-opus-4-6

Errors are returned as ``ChatError`` (never raised) so the fallback chain
can inspect them and decide whether to retry / downgrade.
"""
from __future__ import annotations

import os
import time
from typing import Any

import httpx

from ..core import (
    BaseProvider,
    ChatError,
    ChatRequest,
    ChatResponse,
    ModelClass,
    classify_http_error,
)
from ..cost import estimate_cost_total

_DEFAULT_BASE_URL = "https://api.anthropic.com"
_API_VERSION = "2023-06-01"
_TIMEOUT_SEC = 60.0


class AnthropicProvider(BaseProvider):
    """Calls Anthropic's /v1/messages endpoint."""

    provider_id = "anthropic"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str = _DEFAULT_BASE_URL,
        default_models: dict[ModelClass, str] | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        super().__init__(
            default_models=default_models
            or {
                ModelClass.CHEAP: "claude-haiku-4-5",
                ModelClass.STANDARD: "claude-sonnet-4-5",
                ModelClass.PREMIUM: "claude-opus-4-6",
            }
        )
        self._api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        self._base_url = base_url.rstrip("/")
        # Allow tests to inject a mock client.
        self._client = client
        self._owns_client = client is None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=_TIMEOUT_SEC)
            self._owns_client = True
        return self._client

    async def aclose(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None

    # ---- ProviderAdapter surface ----------------------------------------

    def supports(self, model_id: str) -> bool:
        if not model_id:
            return False
        return any(
            model_id == m or model_id.startswith(m.split("-")[0] + "-")
            for m in self.default_models.values()
        )

    async def chat(self, req: ChatRequest) -> ChatResponse | ChatError:
        if not self._api_key:
            return ChatError(
                code="auth_failed",
                message="ANTHROPIC_API_KEY not set",
                provider=self.provider_id,
            )

        model = self.model_for(req.model_class)
        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": _API_VERSION,
            "content-type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": model,
            "messages": req.messages,
            "max_tokens": req.max_tokens or 1024,
        }
        if req.temperature is not None:
            payload["temperature"] = req.temperature
        # System prompt extraction — Anthropic uses a top-level "system" field
        # rather than a messages entry with role=system.
        system_msgs = [m for m in req.messages if m.get("role") == "system"]
        if system_msgs:
            payload["system"] = "\n\n".join(str(m.get("content", "")) for m in system_msgs)
            payload["messages"] = [m for m in req.messages if m.get("role") != "system"]
        # Prompt-cache hint: when the caller passed a rules segment, attach
        # cache_control on a system block.
        if req.cacheable_rules_segment:
            payload["system"] = [
                {
                    "type": "text",
                    "text": req.cacheable_rules_segment,
                    "cache_control": {"type": "ephemeral"},
                }
            ]

        t0 = time.perf_counter()
        try:
            client = await self._get_client()
            resp = await client.post(
                f"{self._base_url}/v1/messages",
                headers=headers,
                json=payload,
            )
        except httpx.HTTPError as e:
            return ChatError(
                code="provider_unreachable",
                message=str(e)[:200],
                provider=self.provider_id,
            )

        latency_ms = self._now_ms(t0)

        if resp.status_code >= 400:
            return classify_http_error(self.provider_id, resp.status_code, resp.text)

        try:
            data = resp.json()
        except (ValueError, KeyError) as e:
            return ChatError(
                code="provider_unreachable",
                message=f"invalid JSON response: {e}",
                provider=self.provider_id,
            )

        text_blocks = data.get("content") or []
        text = "".join(
            str(b.get("text", "")) for b in text_blocks if b.get("type") == "text"
        )
        usage = data.get("usage", {})
        tokens_in = int(usage.get("input_tokens", 0))
        tokens_out = int(usage.get("output_tokens", 0))
        cost_usd = estimate_cost_total(
            self.provider_id, req.model_class, tokens_in, tokens_out
        )
        # Anthropic returns cache_creation_input_tokens / cache_read_input_tokens
        # when the rules segment was matched. We surface that as cache_hit=True
        # so the caller can record the saving.
        cache_hit = bool(
            usage.get("cache_read_input_tokens")
            or usage.get("cache_creation_input_tokens")
        )
        return ChatResponse(
            text=text,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            latency_ms=latency_ms,
            model_used=model,
            model_class=req.model_class,
            cost_usd=cost_usd,
            cache_hit=cache_hit,
        )


__all__ = ["AnthropicProvider"]
