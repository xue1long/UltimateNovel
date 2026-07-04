"""GDPR endpoints (V2.1 task K).

* ``GET  /gdpr/export/{user_id}``  — return all audit events + project
  memberships for a user as JSON.  Requires ``ADMIN`` role, OR the
  requester is the user themselves.
* ``POST /gdpr/forget/{user_id}``  — redact PII (email + IP) from every
  audit event tied to ``user_id``, then drop them from project
  memberships.  Preserves event ``id`` + ``ts`` for chain integrity.
  Requires ``ADMIN`` role.
* ``GET  /gdpr/audit/{user_id}``   — transparency endpoint — return
  only the count of audit events for a user.  Requires ``ADMIN`` role.

Role enforcement
----------------
The role check is intentionally decoupled from the V2.1-J auth
subsystem: this router reads ``X-User-Id`` + ``X-User-Roles`` request
headers (the canonical header names J's OIDC middleware sets), with
a fallback to a query parameter ``?as_user=`` so tests + dev calls
don't need a full SAML stack.  When the auth subsystem ships, swap
the inline helpers for the J-supplied ``require_role`` dependency.
"""
from __future__ import annotations

from typing import Iterable

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from ..audit import AuditEmitter, MembershipRegistry
from ..audit.models import AuditAction, AuditEvent
from ..deps import get_audit, get_membership

router = APIRouter(prefix="/gdpr", tags=["gdpr"])


# -- role helpers -----------------------------------------------------------

ADMIN_ROLE = "ADMIN"


class _Caller:
    """Resolved caller identity from request headers.

    V2.1-J auth middleware sets these headers on every authenticated
    request.  Until that ships we accept ``?as_user=`` + ``?as_roles=``
    so tests + dev-mode curl work.
    """

    __slots__ = ("user_id", "roles", "ip", "user_agent")

    def __init__(self, user_id: str, roles: Iterable[str], ip: str, user_agent: str) -> None:
        self.user_id = user_id
        self.roles = set(roles)
        self.ip = ip
        self.user_agent = user_agent

    def has_role(self, role: str) -> bool:
        return role in self.roles


def _split_roles(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [r.strip() for r in raw.split(",") if r.strip()]


def get_caller(request: Request) -> _Caller:
    """Resolve the calling user from headers + query params (dev fallback)."""
    user_id = (
        request.headers.get("X-User-Id")
        or request.query_params.get("as_user")
        or "anonymous"
    )
    roles = _split_roles(request.headers.get("X-User-Roles"))
    if not roles:
        roles = _split_roles(request.query_params.get("as_roles"))
    client_host = request.client.host if request.client else ""
    return _Caller(
        user_id=user_id,
        roles=roles,
        ip=client_host,
        user_agent=request.headers.get("user-agent", ""),
    )


# -- response models --------------------------------------------------------


class _GdprModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProjectMembership(_GdprModel):
    project_id: str


class GdprExportResponse(_GdprModel):
    user_id: str
    audit_event_count: int
    project_memberships: list[ProjectMembership]
    audit_events: list[dict] = Field(default_factory=list)


class GdprForgetResponse(_GdprModel):
    user_id: str
    audit_events_redacted: int
    project_memberships_removed: list[str]


class GdprAuditCountResponse(_GdprModel):
    user_id: str
    audit_event_count: int


# -- endpoints --------------------------------------------------------------


@router.get(
    "/export/{user_id}",
    response_model=GdprExportResponse,
    status_code=status.HTTP_200_OK,
)
def export_user_data(
    user_id: str,
    request: Request,
    audit: AuditEmitter = Depends(get_audit),
    membership: MembershipRegistry = Depends(get_membership),
) -> GdprExportResponse:
    """Return all data tied to ``user_id`` (audit events + memberships).

    Auth: caller must be ADMIN, or the user themselves.
    """
    caller = get_caller(request)
    if user_id != caller.user_id and not caller.has_role(ADMIN_ROLE):
        # Record the RBAC denial so the audit chain captures the attempt.
        audit.on_rbac_deny(
            actor_id=caller.user_id,
            required_role=ADMIN_ROLE,
            target_type="gdpr",
            target_id=user_id,
            ip_address=caller.ip,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="requires ADMIN role or self-export",
        )
    events = audit.store.list_for_user(user_id)
    projects = membership.list_for_user(user_id)
    # Record the export action itself.
    audit.on_export_data(
        actor_id=caller.user_id,
        target_user_id=user_id,
        ip_address=caller.ip,
    )
    return GdprExportResponse(
        user_id=user_id,
        audit_event_count=len(events),
        project_memberships=[ProjectMembership(project_id=p) for p in projects],
        audit_events=[_event_to_json(e) for e in events],
    )


@router.post(
    "/forget/{user_id}",
    response_model=GdprForgetResponse,
    status_code=status.HTTP_200_OK,
)
def forget_user(
    user_id: str,
    request: Request,
    audit: AuditEmitter = Depends(get_audit),
    membership: MembershipRegistry = Depends(get_membership),
) -> GdprForgetResponse:
    """GDPR right-to-be-forgotten: redact PII, drop memberships.

    Audit chain (event ``id`` + ``ts``) is preserved.  Email becomes
    ``"[REDACTED]"``, IP becomes ``""``.
    """
    caller = get_caller(request)
    if not caller.has_role(ADMIN_ROLE):
        audit.on_rbac_deny(
            actor_id=caller.user_id,
            required_role=ADMIN_ROLE,
            target_type="gdpr",
            target_id=user_id,
            extra_payload={"operation": "forget"},
            ip_address=caller.ip,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"{ADMIN_ROLE} role required",
        )
    # 1) Redact PII on every audit row tied to the user.
    redacted = audit.store.forget_user(user_id)
    # 2) Drop the user from every project membership.
    removed_projects = membership.remove_user(user_id)
    # 3) Record the forget operation itself — this row stays
    # intact (chain anchor for the forget event).
    audit.on_forget_user(
        actor_id=caller.user_id,
        target_user_id=user_id,
        redacted_count=redacted,
        ip_address=caller.ip,
    )
    return GdprForgetResponse(
        user_id=user_id,
        audit_events_redacted=redacted,
        project_memberships_removed=removed_projects,
    )


@router.get(
    "/audit/{user_id}",
    response_model=GdprAuditCountResponse,
    status_code=status.HTTP_200_OK,
)
def audit_count(
    user_id: str,
    request: Request,
    audit: AuditEmitter = Depends(get_audit),
) -> GdprAuditCountResponse:
    """Return the count of audit events tied to ``user_id``.

    Transparency endpoint — does NOT expose event contents.  Requires
    ADMIN role so a regular user cannot enumerate another user's
    activity volume.
    """
    caller = get_caller(request)
    if not caller.has_role(ADMIN_ROLE):
        audit.on_rbac_deny(
            actor_id=caller.user_id,
            required_role=ADMIN_ROLE,
            target_type="gdpr",
            target_id=user_id,
            extra_payload={"operation": "audit_count"},
            ip_address=caller.ip,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"{ADMIN_ROLE} role required",
        )
    return GdprAuditCountResponse(
        user_id=user_id,
        audit_event_count=audit.store.count_for_user(user_id),
    )


# -- helpers ----------------------------------------------------------------


def _event_to_json(event: AuditEvent) -> dict:
    """Serialise one :class:`AuditEvent` to a JSON-safe dict."""
    action = event.action
    if isinstance(action, AuditAction):
        action = action.value
    return {
        "id": event.id,
        "ts": event.ts,
        "actor_id": event.actor_id,
        "actor_email": event.actor_email,
        "action": action,
        "target_type": event.target_type,
        "target_id": event.target_id,
        "project_id": event.project_id,
        "payload": event.payload,
        "ip_address": event.ip_address,
        "user_agent": event.user_agent,
    }


__all__ = ["router", "get_caller"]