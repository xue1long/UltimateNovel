"""L1 Provider Adapter for novel-fusion (Phase 1 implementation).

Public API surface for the L1 layer — 3 model tiers, 5 provider
implementations, prompt cache, 3-stage fallback chain, and USD cost
estimator.

Quick start::

    import asyncio
    from llm_adapter import (
        ChatRequest, ModelClass, StubProvider, chat_with_fallback,
    )

    async def main():
        req = ChatRequest(
            messages=[{"role": "user", "content": "Hello, world."}],
            model_class=ModelClass.STANDARD,
        )
        result = await chat_with_fallback(
            req,
            [StubProvider(), StubProvider()],
        )
        print(result)

    asyncio.run(main())
"""
from .cache import PromptCache, get_default_cache, reset_default_cache
from .core import (
    BaseProvider,
    ChatError,
    ChatRequest,
    ChatResponse,
    ModelClass,
    ProviderAdapter,
    classify_http_error,
    route,
)
from .cost import (
    estimate_cost,
    estimate_cost_total,
    get_hard_cap_usd,
    get_pricing_table,
    get_soft_cap_usd,
    is_over_budget,
)
from .fallback import chat_with_fallback
from .providers import (
    PROVIDER_REGISTRY,
    AnthropicProvider,
    MiniMaxProvider,
    OllamaProvider,
    OpenAICompatProvider,
    StubProvider,
    list_provider_ids,
    resolve_provider,
)

__version__ = "1.0.0"  # V2.0.0 stable (per ADR-0027)

__all__ = [
    # core
    "BaseProvider",
    "ChatError",
    "ChatRequest",
    "ChatResponse",
    "ModelClass",
    "ProviderAdapter",
    "classify_http_error",
    "route",
    # providers
    "AnthropicProvider",
    "MiniMaxProvider",
    "OllamaProvider",
    "OpenAICompatProvider",
    "PROVIDER_REGISTRY",
    "StubProvider",
    "list_provider_ids",
    "resolve_provider",
    # cache
    "PromptCache",
    "get_default_cache",
    "reset_default_cache",
    # cost
    "estimate_cost",
    "estimate_cost_total",
    "get_hard_cap_usd",
    "get_pricing_table",
    "get_soft_cap_usd",
    "is_over_budget",
    # fallback
    "chat_with_fallback",
    # version
    "__version__",
]
