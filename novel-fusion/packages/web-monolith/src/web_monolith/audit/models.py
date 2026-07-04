"""Audit event model + action taxonomy (V2.1 task K)."""
from __future__ import annotations

import enum
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AuditAction(str, enum.Enum):
    """Closed taxonomy of audit-relevant actions.

    Adding a new value here automatically extends the SQL CHECK
    constraint on ``audit_events.action`` (see ``store.py``).
    """

    LOGIN = "LOGIN"
    LOGOUT = "LOGOUT"
    PROJECT_CREATE = "PROJECT_CREATE"
    PROJECT_DELETE = "PROJECT_DELETE"
    CHAPTER_COMMIT = "CHAPTER_COMMIT"
    QUALITY_REVIEW = "QUALITY_REVIEW"
    AGENT_INVOKE = "AGENT_INVOKE"
    EXPORT_PDF = "EXPORT_PDF"
    EXPORT_EPUB = "EXPORT_EPUB"
    TTS_CHAPTER = "TTS_CHAPTER"
    RBAC_DENY = "RBAC_DENY"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"
    EXPORT_DATA = "EXPORT_DATA"
    FORGET_USER = "FORGET_USER"


def _utc_now_iso_ms() -> str:
    """UTC ISO-8601 with millisecond precision, e.g. ``2026-07-04T12:34:56.789Z``."""
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def _new_event_id() -> str:
    """UUID4 hex string used as the row primary key + chain anchor."""
    return uuid.uuid4().hex


class AuditEvent(BaseModel):
    """One immutable audit record.

    Field invariants
    ----------------
    * ``id``      — UUID4 hex; unique, immutable.  GDPR-forget preserves it.
    * ``ts``      — ISO-8601 UTC with millisecond precision.  Immutable.
    * ``actor_id`` — nullable; ``"anonymous"`` for unauthenticated probes.
    * ``actor_email`` — **PII**; redacted on GDPR-forget (``"[REDACTED]"``).
    * ``ip_address``  — **PII**; redacted on GDPR-forget (``""``).
    * ``payload``     — arbitrary JSON-serialisable context.
    """

    model_config = ConfigDict(extra="forbid", use_enum_values=False)

    id: str = Field(default_factory=_new_event_id)
    ts: str = Field(default_factory=_utc_now_iso_ms)
    actor_id: str = "anonymous"
    actor_email: str = ""
    action: AuditAction
    target_type: str = ""
    target_id: str = ""
    project_id: str = ""
    payload: dict[str, Any] = Field(default_factory=dict)
    ip_address: str = ""
    user_agent: str = ""

    def to_row(self) -> dict[str, Any]:
        """Serialise to a dict ready for ``INSERT INTO audit_events``.

        ``action`` is stored as ``str`` (``AuditAction.value``) so the
        DB column can stay a plain ``TEXT`` with a CHECK constraint.
        ``payload`` is serialised to canonical JSON for stable round-trips.
        """
        return {
            "id": self.id,
            "ts": self.ts,
            "actor_id": self.actor_id,
            "actor_email": self.actor_email,
            "action": self.action.value,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "project_id": self.project_id,
            "payload": json.dumps(self.payload, ensure_ascii=False, sort_keys=True),
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
        }

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "AuditEvent":
        """Inverse of :meth:`to_row` — used by :meth:`AuditStore.query`."""
        payload_raw = row.get("payload")
        if isinstance(payload_raw, str):
            try:
                payload = json.loads(payload_raw) if payload_raw else {}
            except (TypeError, ValueError):
                payload = {}
        elif isinstance(payload_raw, dict):
            payload = payload_raw
        else:
            payload = {}
        return cls(
            id=row["id"],
            ts=row["ts"],
            actor_id=row["actor_id"],
            actor_email=row["actor_email"],
            action=AuditAction(row["action"]),
            target_type=row["target_type"],
            target_id=row["target_id"],
            project_id=row["project_id"],
            payload=payload,
            ip_address=row["ip_address"],
            user_agent=row["user_agent"],
        )


__all__ = ["AuditAction", "AuditEvent"]