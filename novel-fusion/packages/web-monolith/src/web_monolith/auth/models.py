"""Auth + RBAC data models for V2.1 task J.

* :class:`Role`       — global application role (AUTHOR / EDITOR / …)
* :class:`ProjectRole`— per-project role (OWNER / CONTRIBUTOR / VIEWER)
* :class:`User`       — pydantic model attached to ``request.state.user``
* :class:`AuditActor` — convenience namedtuple mirrored from the
                        ``X-User-*`` headers so route handlers don't
                        have to re-parse them when emitting audit events.
"""
from __future__ import annotations

import enum
import uuid
from collections import namedtuple
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _new_uuid_hex() -> str:
    return uuid.uuid4().hex


class Role(str, enum.Enum):
    """Global application role.  Values are stable strings — they appear in
    ``X-User-Roles`` request headers and audit payloads, so renaming a value
    is a breaking change."""

    AUTHOR = "AUTHOR"
    EDITOR = "EDITOR"
    REVIEWER = "REVIEWER"
    ADMIN = "ADMIN"


class ProjectRole(str, enum.Enum):
    """Per-project membership role.

    * ``OWNER``       — may delete the project + grant/revoke others
    * ``CONTRIBUTOR`` — may commit chapters + invoke LLM-backed agents
    * ``VIEWER``      — read-only access; any authenticated user
                         effectively gets this on projects they're a
                         member of, even without an explicit grant
    """

    OWNER = "OWNER"
    CONTRIBUTOR = "CONTRIBUTOR"
    VIEWER = "VIEWER"


class User(BaseModel):
    """Resolved authenticated user.

    The middleware sets ``request.state.user = User(...)`` after a
    successful JWT validation; ``request.state.user = None`` is the
    anonymous fall-through.  ``provider`` records which auth backend
    minted the identity (oidc / saml / local) so audit chains can show
    the origin.
    """

    model_config = ConfigDict(extra="forbid", use_enum_values=False)

    id: str = Field(default_factory=_new_uuid_hex)
    email: str = ""
    display_name: str = ""
    roles: set[Role] = Field(default_factory=set)
    project_memberships: dict[str, set[ProjectRole]] = Field(default_factory=dict)
    created_at: str = Field(default_factory=_utc_now_iso)
    last_login_at: str = Field(default_factory=_utc_now_iso)
    provider: str = "local"

    # -- pydantic-friendly setters ---------------------------------------

    def has_role(self, *required: Role) -> bool:
        """``True`` if the user holds ANY of the required global roles."""
        if not required:
            return True
        return any(r in self.roles for r in required)

    def has_all_roles(self, *required: Role) -> bool:
        """``True`` if the user holds ALL of the required global roles."""
        if not required:
            return True
        return all(r in self.roles for r in required)

    def project_role(self, project_id: str) -> set[ProjectRole]:
        """Return the user's project-scoped roles for ``project_id``."""
        return set(self.project_memberships.get(project_id, set()))

    def has_project_role(self, project_id: str, *required: ProjectRole) -> bool:
        """``True`` if the user holds ANY of the required project roles."""
        if not required:
            return True
        held = self.project_role(project_id)
        return any(r in held for r in required)

    # -- header serialisation --------------------------------------------

    def header_roles(self) -> str:
        """Comma-separated :class:`Role` values for ``X-User-Roles``."""
        return ",".join(r.value for r in sorted(self.roles, key=lambda x: x.value))

    def to_header_dict(self) -> dict[str, str]:
        """Build the canonical header set K's audit + GDPR routes read."""
        return {
            "X-User-Id": self.id,
            "X-User-Roles": self.header_roles(),
            "X-User-Email": self.email,
        }


# Namedtuple mirroring the X-User-* headers; downstream audit helpers
# accept either a User object or this tuple.
AuditActor = namedtuple("AuditActor", ["user_id", "email", "roles", "ip", "user_agent"])


def make_user(
    *,
    email: str = "",
    display_name: str = "",
    roles: set[Role] | None = None,
    project_memberships: dict[str, set[ProjectRole]] | None = None,
    provider: str = "local",
    user_id: str | None = None,
) -> User:
    """Construct a :class:`User` with sane defaults (used by tests + providers)."""
    return User(
        id=user_id or _new_uuid_hex(),
        email=email,
        display_name=display_name or email,
        roles=set(roles or set()),
        project_memberships=dict(project_memberships or {}),
        provider=provider,
    )


def user_to_actor(user: User | None, *, ip: str = "", user_agent: str = "") -> AuditActor:
    """Coerce a :class:`User` (possibly ``None``) into an :class:`AuditActor`."""
    if user is None:
        return AuditActor(
            user_id="anonymous", email="", roles=set(), ip=ip, user_agent=user_agent
        )
    return AuditActor(
        user_id=user.id,
        email=user.email,
        roles={r.value for r in user.roles},
        ip=ip,
        user_agent=user_agent,
    )


__all__ = [
    "Role",
    "ProjectRole",
    "User",
    "AuditActor",
    "make_user",
    "user_to_actor",
]