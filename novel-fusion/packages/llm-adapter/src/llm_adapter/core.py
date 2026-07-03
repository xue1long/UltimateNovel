"""L1 Provider Adapter core — chat() contract surface (Phase 0 framework stub).

Layer 1 of the 8-layer novel-fusion architecture.
See docs/novel-fusion-design.md §2.1 and adr/0002-novel-fusion-phase1-implementation.md §2.

This module is a framework shell. Business logic is NOT implemented.
Phase 1 implementation is pending V1.2 decision-circle vote.

---------------------------------------------------------------------------
Contract surface (Phase 1, Protocol docstring — not yet implemented):

    from enum import Enum

    class ModelClass(str, Enum):
        CHEAP = "cheap"
        STANDARD = "standard"
        PREMIUM = "premium"

    class ChatRequest(Protocol):
        messages: list[dict]
        model_class: ModelClass
        max_tokens: int | None
        stream: bool

    class ChatResponse(Protocol):
        text: str
        tokens_in: int
        tokens_out: int
        latency_ms: int
        model_used: str
        model_class: ModelClass

    class ChatError(Protocol):
        code: Literal["provider_unreachable", "rate_limited",
                      "context_overflow", "auth_failed"]
        message: str

    async def chat(req: ChatRequest) -> ChatResponse: ...

---------------------------------------------------------------------------
"""
__version__ = "0.1.0-frame"

raise NotImplementedError(
    "L1 Provider Adapter core is a Phase 0 framework stub. "
    "See adr/0002-novel-fusion-phase1-implementation.md §2 for the Phase 1 design."
)