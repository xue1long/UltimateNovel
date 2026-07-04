"""Process-wide AuditEmitter singleton (V2.1 task K).

Route handlers and middleware should call :func:`get_emitter` and then
``emit(action=..., actor_id=..., ...)`` rather than wiring the store
directly.  The emitter also exposes semantic helpers
(:meth:`AuditEmitter.on_login`, :meth:`AuditEmitter.on_rbac_deny`, …)
that map the common call sites to canonical :class:`AuditAction`
values.
"""
from __future__ import annotations

import threading
from typing import Any

from .membership import MembershipRegistry
from .models import AuditAction, AuditEvent
from .store import AuditStore, build_default_audit_store

_DEFAULT_ACTOR = "anonymous"


class AuditEmitter:
    """Thin wrapper over :class:`AuditStore` with semantic helpers."""

    def __init__(
        self,
        store: AuditStore | None = None,
        membership: MembershipRegistry | None = None,
    ) -> None:
        self._store = store if store is not None else build_default_audit_store()
        self._membership = membership if membership is not None else MembershipRegistry()

    @property
    def store(self) -> AuditStore:
        """Expose the underlying store for tests + the GDPR endpoints."""
        return self._store

    @property
    def membership(self) -> MembershipRegistry:
        """Expose the membership registry (used by the GDPR forget endpoint)."""
        return self._membership

    # -- low-level ---------------------------------------------------------

    def emit(
        self,
        action: AuditAction | str,
        *,
        actor_id: str = _DEFAULT_ACTOR,
        actor_email: str = "",
        target_type: str = "",
        target_id: str = "",
        project_id: str = "",
        payload: dict[str, Any] | None = None,
        ip_address: str = "",
        user_agent: str = "",
    ) -> AuditEvent:
        """Record one event.  Returns the persisted :class:`AuditEvent`.

        ``action`` may be a raw string for forward-compat (e.g. an
        enum value added after this binary was built); the store will
        fail loudly if the string is not a known action.
        """
        if isinstance(action, str):
            action = AuditAction(action)
        event = AuditEvent(
            actor_id=actor_id or _DEFAULT_ACTOR,
            actor_email=actor_email or "",
            action=action,
            target_type=target_type,
            target_id=target_id,
            project_id=project_id,
            payload=payload or {},
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self._store.record(event)
        return event

    # -- semantic helpers --------------------------------------------------

    def on_login(
        self,
        *,
        actor_id: str,
        actor_email: str = "",
        ip_address: str = "",
        user_agent: str = "",
    ) -> AuditEvent:
        return self.emit(
            AuditAction.LOGIN,
            actor_id=actor_id,
            actor_email=actor_email,
            target_type="user",
            target_id=actor_id,
            ip_address=ip_address,
            user_agent=user_agent,
        )

    def on_logout(
        self,
        *,
        actor_id: str,
        actor_email: str = "",
        ip_address: str = "",
        user_agent: str = "",
    ) -> AuditEvent:
        return self.emit(
            AuditAction.LOGOUT,
            actor_id=actor_id,
            actor_email=actor_email,
            target_type="user",
            target_id=actor_id,
            ip_address=ip_address,
            user_agent=user_agent,
        )

    def on_project_create(
        self,
        *,
        actor_id: str,
        project_id: str,
        actor_email: str = "",
        ip_address: str = "",
    ) -> AuditEvent:
        return self.emit(
            AuditAction.PROJECT_CREATE,
            actor_id=actor_id,
            actor_email=actor_email,
            target_type="project",
            target_id=project_id,
            project_id=project_id,
            ip_address=ip_address,
        )

    def on_project_delete(
        self,
        *,
        actor_id: str,
        project_id: str,
        actor_email: str = "",
        ip_address: str = "",
    ) -> AuditEvent:
        return self.emit(
            AuditAction.PROJECT_DELETE,
            actor_id=actor_id,
            actor_email=actor_email,
            target_type="project",
            target_id=project_id,
            project_id=project_id,
            ip_address=ip_address,
        )

    def on_chapter_commit(
        self,
        *,
        actor_id: str,
        project_id: str,
        chapter_id: str,
        actor_email: str = "",
        commit_id: str = "",
        ip_address: str = "",
    ) -> AuditEvent:
        return self.emit(
            AuditAction.CHAPTER_COMMIT,
            actor_id=actor_id,
            actor_email=actor_email,
            target_type="chapter",
            target_id=chapter_id,
            project_id=project_id,
            payload={"commit_id": commit_id} if commit_id else {},
            ip_address=ip_address,
        )

    def on_quality_review(
        self,
        *,
        actor_id: str,
        project_id: str,
        chapter_id: str,
        verdict: str = "",
        actor_email: str = "",
        ip_address: str = "",
    ) -> AuditEvent:
        return self.emit(
            AuditAction.QUALITY_REVIEW,
            actor_id=actor_id,
            actor_email=actor_email,
            target_type="chapter",
            target_id=chapter_id,
            project_id=project_id,
            payload={"verdict": verdict} if verdict else {},
            ip_address=ip_address,
        )

    def on_agent_invoke(
        self,
        *,
        actor_id: str,
        agent_name: str,
        task_id: str = "",
        project_id: str = "",
        actor_email: str = "",
        ip_address: str = "",
    ) -> AuditEvent:
        return self.emit(
            AuditAction.AGENT_INVOKE,
            actor_id=actor_id,
            actor_email=actor_email,
            target_type="agent",
            target_id=agent_name,
            project_id=project_id,
            payload={"task_id": task_id} if task_id else {},
            ip_address=ip_address,
        )

    def on_rbac_deny(
        self,
        *,
        actor_id: str,
        required_role: str,
        target_type: str = "",
        target_id: str = "",
        project_id: str = "",
        actor_email: str = "",
        ip_address: str = "",
        extra_payload: dict[str, Any] | None = None,
    ) -> AuditEvent:
        payload: dict[str, Any] = {"required_role": required_role}
        if extra_payload:
            payload.update(extra_payload)
        return self.emit(
            AuditAction.RBAC_DENY,
            actor_id=actor_id,
            actor_email=actor_email,
            target_type=target_type,
            target_id=target_id,
            project_id=project_id,
            payload=payload,
            ip_address=ip_address,
        )

    def on_quota_exceeded(
        self,
        *,
        actor_id: str,
        quota: str,
        project_id: str = "",
        actor_email: str = "",
        ip_address: str = "",
    ) -> AuditEvent:
        return self.emit(
            AuditAction.QUOTA_EXCEEDED,
            actor_id=actor_id,
            actor_email=actor_email,
            target_type="project" if project_id else "user",
            target_id=project_id or actor_id,
            project_id=project_id,
            payload={"quota": quota},
            ip_address=ip_address,
        )

    def on_export(
        self,
        *,
        action: AuditAction,
        actor_id: str,
        target_type: str,
        target_id: str,
        project_id: str = "",
        actor_email: str = "",
        ip_address: str = "",
    ) -> AuditEvent:
        """One helper for the three export actions (PDF / EPUB / TTS)."""
        return self.emit(
            action,
            actor_id=actor_id,
            actor_email=actor_email,
            target_type=target_type,
            target_id=target_id,
            project_id=project_id,
            ip_address=ip_address,
        )

    def on_export_data(
        self,
        *,
        actor_id: str,
        target_user_id: str,
        actor_email: str = "",
        ip_address: str = "",
    ) -> AuditEvent:
        """GDPR ``/gdpr/export`` invocation — records who exported whose data."""
        return self.emit(
            AuditAction.EXPORT_DATA,
            actor_id=actor_id,
            actor_email=actor_email,
            target_type="user",
            target_id=target_user_id,
            payload={"operation": "export"},
            ip_address=ip_address,
        )

    def on_forget_user(
        self,
        *,
        actor_id: str,
        target_user_id: str,
        actor_email: str = "",
        redacted_count: int = 0,
        ip_address: str = "",
    ) -> AuditEvent:
        """GDPR ``/gdpr/forget`` invocation — records who forgot whom + how many rows."""
        return self.emit(
            AuditAction.FORGET_USER,
            actor_id=actor_id,
            actor_email=actor_email,
            target_type="user",
            target_id=target_user_id,
            payload={"operation": "forget", "redacted_count": redacted_count},
            ip_address=ip_address,
        )


# -- process-wide singleton -------------------------------------------------

_LOCK = threading.Lock()
_SINGLETON: AuditEmitter | None = None


def get_emitter() -> AuditEmitter:
    """Return the process-wide :class:`AuditEmitter` (lazy initialised)."""
    global _SINGLETON
    with _LOCK:
        if _SINGLETON is None:
            _SINGLETON = AuditEmitter()
        return _SINGLETON


def reset_emitter_for_tests(emitter: AuditEmitter | None = None) -> AuditEmitter:
    """Replace the singleton — used by the test conftest to inject a temp store."""
    global _SINGLETON
    with _LOCK:
        _SINGLETON = emitter if emitter is not None else AuditEmitter()
        return _SINGLETON


__all__ = ["AuditEmitter", "get_emitter", "reset_emitter_for_tests"]