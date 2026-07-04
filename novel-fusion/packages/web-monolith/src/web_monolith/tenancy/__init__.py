"""Multi-tenant SaaS primitives for V2.4 subagent P.

Layout (each module is a thin facade — heavy lifting lives in the
underlying SQLite stores):

* :class:`Tenant`        — pydantic model for the tenant master record.
* :mod:`.schema`         — idempotent migration that adds ``tenant_id``
                            to every domain table + tracks versions in
                            ``_migrations``.
* :mod:`.store`          — :class:`TenantStore` (CRUD + suspend/archive).
* :mod:`.middleware`     — :class:`TenantMiddleware` (ASGI).
* :mod:`.deps`           — FastAPI dependency helpers.
* :mod:`.rls`            — row-level filtering helpers
                            (:func:`with_tenant_filter` +
                            :func:`apply_tenant_to_dict`).

Default tenant
--------------
Existing V2.1–V2.3 single-tenant deployments keep working because every
new column has ``NOT NULL DEFAULT 'default'``.  Operators provision a
real tenant via the :class:`TenantStore` and switch by adding an
``X-Tenant-Id`` header (or by switching the subdomain in front of the
``*.novel-fusion.app`` ingress).

Constraints
-----------
* Cross-tenant data access MUST raise :class:`PermissionError` (logged
  as ``RBAC_DENY`` via V2.1 audit).
* All tenant-store mutations require the caller to hold
  :attr:`Role.ADMIN`.
"""
from __future__ import annotations

import enum
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TenantPlan(str, enum.Enum):
    """Closed taxonomy of billing plans (controls quota ceilings)."""

    FREE = "free"
    PRO = "pro"
    ENTERPRISE = "enterprise"


class TenantStatus(str, enum.Enum):
    """Tenant lifecycle states.

    * ``ACTIVE``    — fully provisioned, accepts requests.
    * ``SUSPENDED`` — temporarily disabled (billing hold); 403 on
                       incoming traffic with ``tenant.suspended``.
    * ``ARCHIVED``  — soft-deleted; rows preserved for audit / GDPR
                       but reads + writes return 410 Gone.
    """

    ACTIVE = "active"
    SUSPENDED = "suspended"
    ARCHIVED = "archived"


class IsolationLevel(str, enum.Enum):
    """Per-tenant isolation strategy.

    * ``LOGICAL``   — shared SQLite DB, ``tenant_id`` filters + RLS.
    * ``PHYSICAL``  — dedicated SQLite DB at
                       ``~/.novel-fusion/tenants/<id>/audit.db``
                       (future work; reserved here so the model is
                       forward-compatible).
    """

    LOGICAL = "logical"
    PHYSICAL = "physical"


_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _new_tenant_id() -> str:
    # Generate a 12-char hex suffix so the default "<slug>" form has
    # near-zero collision probability when used in tests.
    return uuid.uuid4().hex[:12]


class Tenant(BaseModel):
    """A tenant master record (one row in the ``tenants`` table).

    Field invariants
    ----------------
    * ``id``               — URL-safe slug; lowercase, 3-64 chars,
                             matches :data:`_SLUG_RE`.
    * ``display_name``     — human-readable label shown in dashboards.
    * ``created_at``       — ISO-8601 UTC; immutable.
    * ``plan``             — one of :class:`TenantPlan`.
    * ``status``           — one of :class:`TenantStatus`.
    * ``settings``         — free-form key/value bag (feature flags,
                             quota overrides, branding tokens).
    * ``isolation_level``  — :class:`IsolationLevel`.
    """

    model_config = ConfigDict(extra="forbid", use_enum_values=False)

    id: str
    display_name: str = ""
    created_at: str = Field(default_factory=_utc_now_iso)
    plan: TenantPlan = TenantPlan.FREE
    status: TenantStatus = TenantStatus.ACTIVE
    settings: dict[str, Any] = Field(default_factory=dict)
    isolation_level: IsolationLevel = IsolationLevel.LOGICAL

    @field_validator("id")
    @classmethod
    def _slug_must_match(cls, value: str) -> str:
        if not _SLUG_RE.match(value):
            raise ValueError(
                f"tenant id {value!r} must match {_SLUG_RE.pattern}"
            )
        return value

    def to_row(self) -> dict[str, Any]:
        """Serialise to a dict ready for ``INSERT INTO tenants``."""
        return {
            "id": self.id,
            "display_name": self.display_name,
            "created_at": self.created_at,
            "plan": self.plan.value,
            "status": self.status.value,
            "settings_json": _canonical_json(self.settings),
            "isolation_level": self.isolation_level.value,
        }

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "Tenant":
        """Inverse of :meth:`to_row`."""
        import json

        raw_settings = row.get("settings_json") or row.get("settings") or "{}"
        if isinstance(raw_settings, dict):
            settings = raw_settings
        else:
            try:
                settings = json.loads(raw_settings) if raw_settings else {}
            except (TypeError, ValueError):
                settings = {}
        return cls(
            id=row["id"],
            display_name=row.get("display_name", ""),
            created_at=row.get("created_at") or _utc_now_iso(),
            plan=TenantPlan(row.get("plan", "free")),
            status=TenantStatus(row.get("status", "active")),
            settings=settings,
            isolation_level=IsolationLevel(
                row.get("isolation_level", "logical")
            ),
        )


def _canonical_json(value: Any) -> str:
    import json

    return json.dumps(value, ensure_ascii=False, sort_keys=True)


DEFAULT_TENANT_ID = "default"


def new_tenant_id() -> str:
    """Factory used by tests; production operators supply their own slug."""
    return _new_tenant_id()


__all__ = [
    "Tenant",
    "TenantPlan",
    "TenantStatus",
    "IsolationLevel",
    "DEFAULT_TENANT_ID",
    "new_tenant_id",
]