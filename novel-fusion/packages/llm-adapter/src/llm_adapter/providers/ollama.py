"""Ollama provider for the L1 Provider Adapter.

Talks to a local Ollama daemon at ``http://localhost:11434/api/chat``.
No auth. Default models target a typical 7-8B local rig.

Note: ``premium`` is intentionally *discouraged* on Ollama — local 7-8B
models have a much worse cost/quality ratio than the same tier on a
hosted provider (which is "expensive" because it's better, not slower).
Construct this provider with ``default_models`` to override the default
mapping if you really need a 70B-class local model.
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

_DEFAULT_BASE_URL = "http://localhost:11434"
_TIMEOUT_SEC = 120.0  # local inference can be slow


class OllamaProvider(BaseProvider):
    """Local Ollama provider — no auth required.

    The provider_id is ``"ollama"`` so cost-table lookups return $0.00
    (local inference is electricity, not a billable API).
    """

    provider_id = "ollama"

    def __init__(
        self,
        *,
        base_url: str | None = None,
        default_models: dict[ModelClass, str] | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        super().__init__(
            default_models=default_models
            or {
                ModelClass.CHEAP: "qwen2.5:7b",
                ModelClass.STANDARD: "llama3.1:8b",
                ModelClass.PREMIUM: "llama3.1:8b",  # discouraged — see module docstring
            }
        )
        self._base_url = (
            base_url
            or os.environ.get("OLLAMA_HOST")
            or _DEFAULT_BASE_URL
        ).rstrip("/")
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

    def supports(self, model_id: str) -> bool:
        # Any non-empty id is acceptable; Ollama will 404 if it doesn't
        # recognize the model and we surface that as provider_unreachable.
        return bool(model_id)

    async def chat(self, req: ChatRequest) -> ChatResponse | ChatError:
        model = self.model_for(req.model_class)
        messages: list[dict[str, Any]] = list(req.messages)
        if req.cacheable_rules_segment:
            messages = [
                {"role": "system", "content": req.cacheable_rules_segment},
                *messages,
            ]
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": False,
        }
        if req.max_tokens is not None:
            payload["options"] = {"num_predict": req.max_tokens}
        if req.temperature is not None:
            payload.setdefault("options", {})["temperature"] = req.temperature

        t0 = time.perf_counter()
        try:
            client = await self._get_client()
            resp = await client.post(
                f"{self._base_url}/api/chat",
                json=payload,
            )
        except httpx.HTTPError as e:
            return ChatError(
                code="provider_unreachable",
                message=f"Ollama not reachable at {self._base_url}: {e}",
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

        message = data.get("message") or {}
        text = str(message.get("content", ""))
        # Ollama reports token counts in `prompt_eval_count` and `eval_count`.
        tokens_in = int(data.get("prompt_eval_count", 0))
        tokens_out = int(data.get("eval_count", 0))
        cost_usd = estimate_cost_total(
            self.provider_id, req.model_class, tokens_in, tokens_out
        )
        return ChatResponse(
            text=text,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            latency_ms=latency_ms,
            model_used=model,
            model_class=req.model_class,
            cost_usd=cost_usd,
            cache_hit=False,
        )


__all__ = ["OllamaProvider"]
