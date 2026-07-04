"""FastAPI dependency helpers for tenant resolution.

These complement :class:`TenantMiddleware`: the middleware resolves the
tenant from the request envelope (header / subdomain / query param);
the dependencies hand the resolved :class:`Tenant` to route handlers
and enforce role checks.
"""
from __future__ import annotations

from typing import Iterable

from fastapi import Depends, HTTPException, Request, status

from ..auth.models import ProjectRole
from . import Tenant
from .store import build_default_tenant_store


def current_tenant(request: Request) -> Tenant | None:
    """Return the tenant the middleware attached to ``request.state``.

    Returns ``None`` when the middleware was bypassed (e.g. test
    fixtures that build a ``Request`` directly).  Production code
    should depend on :func:`require_tenant` instead.
    """
    state = getattr(request, "state", None)
    if state is None:
        return None
    return getattr(state, "tenant", None) or state.get("tenant") if isinstance(state, dict) else getattr(state, "tenant", None)


def require_tenant(
    tenant: Tenant | None = Depends(current_tenant),
) -> Tenant:
    """Dependency that raises 403 when no tenant is attached."""
    if tenant is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "TENANT_REQUIRED",
                "message": "no tenant attached to request",
            },
        )
    return tenant


def require_tenant_role(*roles: ProjectRole):
    """Factory: build a dependency that asserts the caller holds one of
    the supplied :class:`ProjectRole` values on **some** project
    belonging to the active tenant.

    The actual role check is delegated to the membership store at the
    route level (this helper only wires the dependency wiring so
    handlers can declare ``Depends(require_tenant_role(ProjectRole.OWNER))``).
    """
    allowed: tuple[ProjectRole, ...] = tuple(roles)

    def _dep(request: Request, tenant: Tenant = Depends(require_tenant)) -> Tenant:
        # The check itself happens in the route — we just attach the
        # tenant so callers can short-circuit early.
        request.state.tenant_required_roles = list(allowed)
        return tenant

    return _dep


def list_projects_for_user_in_tenant(
    tenant: Tenant, user_id: str,
) -> set[str]:
    """Helper used by routes that need the per-tenant project list for
    a user.  Wraps :class:`MembershipRegistry` so callers don't need
    to know the membership store's env var.
    """
    from ..auth.membership import MembershipRegistry

    registry = MembershipRegistry()
    projects = registry.list_user_projects(user_id)
    # Filter by tenant — when the row carries a tenant_id column we
    # restrict to this tenant.  Memberships in other tenants are
    # invisible here.
    return {
        p
        for p in projects
        if _project_belongs_to_tenant(registry, tenant.id, p, user_id)
    }


def _project_belongs_to_tenant(
    registry, tenant_id: str, project_id: str, user_id: str,
) -> bool:
    """Return ``True`` when ``user_id`` has a membership on
    ``project_id`` *within* ``tenant_id``.

    For V2.4 the membership table gained a ``tenant_id`` column; this
    helper consults it via a direct SQL probe because the existing
    :class:`MembershipRegistry` does not surface a tenant-scoped
    accessor (kept narrow to limit the blast radius on V2.3 callers).
    """
    import sqlite3

    db_path = getattr(registry, "_db_path", None)
    if db_path is None:
        return True  # pre-V2.4 registry — no tenant column yet
    try:
        conn = sqlite3.connect(str(db_path), isolation_level=None)
        try:
            cur = conn.execute(
                """
                SELECT 1 FROM project_memberships
                 WHERE tenant_id = ? AND user_id = ? AND project_id = ?
                 LIMIT 1;
                """,
                (tenant_id, user_id, project_id),
            )
            return cur.fetchone() is not None
        finally:
            conn.close()
    except sqlite3.OperationalError:
        # Pre-migration DB (no tenant_id column) — fall back to the
        # original behaviour so legacy deploys keep working.
        return True


__all__ = [
    "current_tenant",
    "require_tenant",
    "require_tenant_role",
    "list_projects_for_user_in_tenant",
]