"""Provider registry for the L1 Provider Adapter.

Maps a string ``provider_id`` (as referenced in
``harness.compatible_models`` and ``evolution_factory.novel_fusion.model_hints``)
to a concrete ``ProviderAdapter`` subclass.

The registry is the *only* supported way to construct a provider at
runtime; tests may of course instantiate each class directly.
"""
from __future__ import annotations

from typing import Any

from ..core import ProviderAdapter
from .anthropic import AnthropicProvider
from .minimax import MiniMaxProvider
from .ollama import OllamaProvider
from .openai_compat import OpenAICompatProvider, deepseek_provider, qwen_provider
from .stub import StubProvider

PROVIDER_REGISTRY: dict[str, type[ProviderAdapter]] = {
    "anthropic": AnthropicProvider,
    "azure_openai": OpenAICompatProvider,
    "claude": AnthropicProvider,  # alias — same endpoint
    "ollama": OllamaProvider,
    "minimax": MiniMaxProvider,
    "stub": StubProvider,
    # Optional factories for OpenAI-compat backends with custom model maps.
    # These return an *instance*, not a class — the registry surface here
    # accepts instances under the "_factory_*" prefix to support this.
}

# Factories (instance-returning) — keyed by id, not class.
_INSTANCE_FACTORIES: dict[str, Any] = {
    "deepseek": deepseek_provider,
    "qwen": qwen_provider,
}


def resolve_provider(provider_id: str, **kwargs: Any) -> ProviderAdapter:
    """Construct a provider instance by id.

    Args:
        provider_id: One of the keys in ``PROVIDER_REGISTRY`` or
            ``_INSTANCE_FACTORIES``.
        **kwargs: Forwarded to the provider constructor.

    Raises:
        KeyError: If the id is unknown.
    """
    if provider_id in _INSTANCE_FACTORIES:
        return _INSTANCE_FACTORIES[provider_id](**kwargs)
    cls = PROVIDER_REGISTRY[provider_id]
    return cls(**kwargs)


def list_provider_ids() -> list[str]:
    """Return all known provider ids (sorted, deduplicated)."""
    return sorted(PROVIDER_REGISTRY.keys() | _INSTANCE_FACTORIES.keys())


__all__ = [
    "PROVIDER_REGISTRY",
    "AnthropicProvider",
    "MiniMaxProvider",
    "OllamaProvider",
    "OpenAICompatProvider",
    "StubProvider",
    "deepseek_provider",
    "list_provider_ids",
    "qwen_provider",
    "resolve_provider",
]
