"""FastAPI dependency callables that pull adapters off ``app.state``.

Each getter is a thin one-liner so the route handlers can use
``Depends(get_memory)`` etc.  Tests can swap adapters in by mutating
``app.state`` directly without going through the lifespan.
"""
from __future__ import annotations

from typing import Any

from fastapi import Request

from .audit import AuditEmitter, MembershipRegistry, get_emitter


def get_memory(request: Request) -> Any:
    """Return the L2 :class:`MemoryAdapter` from app.state."""
    return request.app.state.memory


def get_workflow(request: Request) -> Any:
    """Return the L3 :class:`WorkflowAdapter` from app.state."""
    return request.app.state.workflow


def get_llm(request: Request) -> Any:
    """Return the L1 :class:`LLMAdapter` from app.state."""
    return request.app.state.llm


def get_quality_gate(request: Request) -> Any:
    """Return the L5 :class:`QualityGateAdapter` from app.state."""
    return request.app.state.quality_gate


def get_audit(request: Request) -> AuditEmitter:
    """Return the process-wide :class:`AuditEmitter`.

    Falls back to :func:`get_emitter` so a stale ``app.state`` after
    a test reset never returns ``None``.
    """
    if hasattr(request.app.state, "audit") and request.app.state.audit is not None:
        return request.app.state.audit
    return get_emitter()


def get_membership(request: Request) -> MembershipRegistry:
    """Return the process-wide :class:`MembershipRegistry`."""
    if hasattr(request.app.state, "membership") and request.app.state.membership is not None:
        return request.app.state.membership
    # Fall back to a per-process singleton (audit.emitter holds the same one).
    from .audit.emitter import _SINGLETON  # type: ignore[attr-defined]
    return getattr(_SINGLETON, "_membership", None) or MembershipRegistry()


def get_quota_checker(request: Request) -> Any:
    """Return the per-process :class:`QuotaChecker`.

    Falls back to a fresh checker when ``app.state`` was reset by a
    test fixture, so the route layer never sees ``None``.
    """
    from .auth.quotas import QuotaChecker

    if hasattr(request.app.state, "quota_checker") and request.app.state.quota_checker is not None:
        return request.app.state.quota_checker
    return QuotaChecker()


def get_voice_library(request: Request) -> Any:
    """Return the V2.4 voice library.

    The library is intentionally process-singleton — SQLite handles
    cross-thread serialisation inside the class.  We cache it on
    ``app.state`` so tests can monkeypatch it before issuing
    requests.
    """
    if hasattr(request.app.state, "voice_library") and request.app.state.voice_library is not None:
        return request.app.state.voice_library
    # Lazy import to keep ``web_monolith.deps`` import-light.
    from publishing_epub_tts import VoiceLibrary

    lib = VoiceLibrary()
    request.app.state.voice_library = lib
    return lib


__all__ = [
    "get_memory",
    "get_workflow",
    "get_llm",
    "get_quality_gate",
    "get_audit",
    "get_membership",
    "get_quota_checker",
    "get_voice_library",
]
