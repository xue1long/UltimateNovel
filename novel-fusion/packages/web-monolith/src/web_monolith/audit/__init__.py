"""Audit log infrastructure for V2.1 task K — GDPR compliance.

Exposes:

* :class:`AuditEvent`     — pydantic model for a single audit record
* :class:`AuditAction`    — enumerated action taxonomy (LOGIN, RBAC_DENY, …)
* :class:`AuditStore`     — append-only SQLite store (WAL-mode) backed by
                             ``~/.novel-fusion/audit.db`` by default
* :class:`AuditEmitter`   — process-wide singleton wrapper used by route
                             handlers to emit events without coupling to
                             the store directly

GDPR compliance notes
---------------------
GDPR "right to be forgotten" is implemented by **redacting** the PII
fields (``actor_email``, ``ip_address``) of audit events rather than
deleting the rows — this preserves the cryptographic chain (event
``id`` + ``ts`` + ``actor_id``) while complying with the regulation.
See :meth:`AuditStore.forget_user` and the ``/gdpr/forget`` endpoint in
:mod:`web_monolith.routes.gdpr`.
"""
from .emitter import AuditEmitter, get_emitter
from .membership import MembershipRegistry
from .models import AuditAction, AuditEvent
from .store import AuditStore

__all__ = [
    "AuditAction",
    "AuditEvent",
    "AuditEmitter",
    "AuditStore",
    "MembershipRegistry",
    "get_emitter",
]