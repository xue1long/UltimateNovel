"""L1 adapter — thin facade over ``llm_adapter`` (cheap/standard/premium).

Phase 4 W1 ships an in-memory stub keyed by model class.  W2 will swap
to a real L1 provider that loads from rules.json pricing tables and
delegates to ``llm_adapter.fallback.chat_with_fallback``.

Interface
---------
* :meth:`LLMAdapter.chat` — synchronous convenience wrapper around the
  L1 async chat.  Returns a dict with ``text`` / ``model_used`` /
  ``tokens_in`` / ``tokens_out`` / ``latency_ms``.
"""
from __future__ import annotations

import time
from typing import Any, Protocol


class LLMAdapter(Protocol):
    """The contract every L1 adapter must satisfy."""

    provider_id: str

    def chat(self, model_class: str, messages: list[dict[str, Any]]) -> dict[str, Any]: ...


class _StubLLMAdapter:
    """Phase 4 W1 stub: echoes the last user message back.

    Returns a dict compatible with :class:`llm_adapter.core.ChatResponse`.
    """

    provider_id = "stub"

    def chat(self, model_class: str, messages: list[dict[str, Any]]) -> dict[str, Any]:
        t0 = time.perf_counter()
        last_user = ""
        for m in reversed(messages):
            if isinstance(m, dict) and m.get("role") == "user":
                last_user = str(m.get("content", ""))
                break
        text = f"[stub:{model_class}] {last_user}" if last_user else f"[stub:{model_class}]"
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return {
            "text": text,
            "tokens_in": sum(len(str(m.get("content", "")).split()) for m in messages),
            "tokens_out": len(text.split()),
            "latency_ms": elapsed_ms,
            "model_used": f"stub-{model_class}",
            "model_class": model_class,
            "cost_usd": 0.0,
            "cache_hit": False,
        }


def build_default_llm_adapter() -> LLMAdapter:
    """Factory: try to wire up the real ``llm_adapter`` package,
    fall back to the in-process stub if the package is missing or fails
    to initialise (e.g. in CI with no rules.json).
    """
    try:
        from llm_adapter import StubProvider  # type: ignore[import-not-found]

        class _RealAdapter:
            provider_id = "stub-real"

            def __init__(self) -> None:
                self._inner = StubProvider()

            def chat(self, model_class: str, messages: list[dict[str, Any]]) -> dict[str, Any]:
                t0 = time.perf_counter()
                # The L1 chat() is async; for the synchronous HTTP boundary
                # we run it via asyncio.run.  This keeps the route surface
                # simple at the cost of one event-loop hop per request.
                import asyncio
                from llm_adapter import ChatRequest, ModelClass  # type: ignore[import-not-found]

                try:
                    mc = ModelClass(model_class)
                except ValueError:
                    mc = ModelClass.STANDARD
                req = ChatRequest(messages=messages, model_class=mc)
                result = asyncio.run(self._inner.chat(req))
                latency_ms = int((time.perf_counter() - t0) * 1000)
                if hasattr(result, "text"):
                    return {
                        "text": result.text,
                        "tokens_in": getattr(result, "tokens_in", 0),
                        "tokens_out": getattr(result, "tokens_out", 0),
                        "latency_ms": latency_ms,
                        "model_used": getattr(result, "model_used", "stub"),
                        "model_class": model_class,
                        "cost_usd": getattr(result, "cost_usd", 0.0),
                        "cache_hit": getattr(result, "cache_hit", False),
                    }
                # ChatError: surface it as a dict so the route can decide.
                return {
                    "text": "",
                    "tokens_in": 0,
                    "tokens_out": 0,
                    "latency_ms": latency_ms,
                    "model_used": "stub",
                    "model_class": model_class,
                    "cost_usd": 0.0,
                    "cache_hit": False,
                    "error": getattr(result, "message", "unknown error"),
                }

        return _RealAdapter()
    except Exception:
        return _StubLLMAdapter()
