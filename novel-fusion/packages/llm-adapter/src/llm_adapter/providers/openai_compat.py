"""OpenAI-compatible provider for the L1 Provider Adapter.

A single class that speaks the OpenAI ``/v1/chat/completions`` protocol;
works against any backend that follows it, including:
  * OpenAI            (gpt-4.1, o3, ...)
  * Azure OpenAI      (deployment id = model_id)
  * DeepSeek          (deepseek-chat, deepseek-reasoner)
  * Qwen / DashScope  (qwen-plus, qwen-max, ...)
  * Ollama remote     (llama3.1:8b, qwen2.5:7b)
  * any custom /v1/chat/completions endpoint

Auth: ``OPENAI_API_KEY`` env var (or generic ``LLM_API_KEY``).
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

_DEFAULT_BASE_URL = "https://api.openai.com/v1"
_TIMEOUT_SEC = 60.0


class OpenAICompatProvider(BaseProvider):
    """OpenAI-compatible /v1/chat/completions provider.

    Args:
        base_url: The API root (no trailing slash). Defaults to OpenAI.
        api_key:  Bearer token; falls back to ``OPENAI_API_KEY`` /
                  ``LLM_API_KEY`` env vars.
        provider_id: The provider_id used for cost-table lookup and
            error metadata. Defaults to ``"azure_openai"`` to match the
            rules.json allow-list (the OpenAI family is usually routed
            through Azure in this project).
        default_models: Tier -> model_id map. The default below targets
            the OpenAI family; tests and DeepSeek / Qwen callers should
            override ``default_models`` at construction time.
    """

    provider_id = "azure_openai"

    def __init__(
        self,
        *,
        base_url: str = _DEFAULT_BASE_URL,
        api_key: str | None = None,
        provider_id: str = "azure_openai",
        default_models: dict[ModelClass, str] | None = None,
        client: httpx.AsyncClient | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(
            default_models=default_models
            or {
                ModelClass.CHEAP: "gpt-4.1-mini",
                ModelClass.STANDARD: "gpt-4.1",
                ModelClass.PREMIUM: "o3",
            }
        )
        self.provider_id = provider_id
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key or os.environ.get("OPENAI_API_KEY") or os.environ.get("LLM_API_KEY")
        self._client = client
        self._owns_client = client is None
        self._extra_headers = dict(extra_headers or {})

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
        # Any non-empty model id is acceptable for an OpenAI-compat endpoint;
        # the backend is responsible for validation.
        return bool(model_id)

    async def chat(self, req: ChatRequest) -> ChatResponse | ChatError:
        if not self._api_key:
            return ChatError(
                code="auth_failed",
                message=f"{self.provider_id} API key not set (OPENAI_API_KEY / LLM_API_KEY)",
                provider=self.provider_id,
            )

        model = self.model_for(req.model_class)
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "content-type": "application/json",
            **self._extra_headers,
        }
        payload: dict[str, Any] = {
            "model": model,
            "messages": req.messages,
            "stream": False,
        }
        if req.max_tokens is not None:
            payload["max_tokens"] = req.max_tokens
        if req.temperature is not None:
            payload["temperature"] = req.temperature
        # OpenAI does not currently honor a cache_control hint, so we only
        # forward the rules segment as a synthetic system message when the
        # caller asked for it. (Anthropic gets a richer treatment; see
        # anthropic.py.)
        if req.cacheable_rules_segment:
            payload["messages"] = [
                {
                    "role": "system",
                    "content": req.cacheable_rules_segment,
                },
                *req.messages,
            ]

        t0 = time.perf_counter()
        try:
            client = await self._get_client()
            resp = await client.post(
                f"{self._base_url}/chat/completions",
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

        choices = data.get("choices") or []
        text = ""
        if choices:
            message = choices[0].get("message") or {}
            content = message.get("content")
            if isinstance(content, str):
                text = content
            elif isinstance(content, list):
                # Some OpenAI-compat endpoints return list-of-blocks
                text = "".join(
                    str(b.get("text", "")) for b in content if isinstance(b, dict)
                )
        usage = data.get("usage", {})
        tokens_in = int(usage.get("prompt_tokens", 0))
        tokens_out = int(usage.get("completion_tokens", 0))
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


# ---- Convenience factories ------------------------------------------------


def deepseek_provider(
    *, api_key: str | None = None, base_url: str = "https://api.deepseek.com/v1"
) -> OpenAICompatProvider:
    """Factory: DeepSeek (deepseek-chat for standard, deepseek-reasoner for premium)."""
    return OpenAICompatProvider(
        base_url=base_url,
        api_key=api_key,
        provider_id="deepseek",
        default_models={
            ModelClass.CHEAP: "deepseek-chat",
            ModelClass.STANDARD: "deepseek-chat",
            ModelClass.PREMIUM: "deepseek-reasoner",
        },
    )


def qwen_provider(
    *,
    api_key: str | None = None,
    base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1",
) -> OpenAICompatProvider:
    """Factory: Qwen / DashScope."""
    return OpenAICompatProvider(
        base_url=base_url,
        api_key=api_key,
        provider_id="qwen",
        default_models={
            ModelClass.CHEAP: "qwen-turbo",
            ModelClass.STANDARD: "qwen-plus",
            ModelClass.PREMIUM: "qwen-max",
        },
    )


__all__ = [
    "OpenAICompatProvider",
    "deepseek_provider",
    "qwen_provider",
]
