"""V2.4 subagent P — multi-tenant SaaS schema refactor test suite.

Eight targeted tests covering the four pillars of the V2.4 tenancy
work:

* Tenant master record CRUD + lifecycle (suspend / archive).
* ``X-Tenant-Id`` header resolution + dev fallback.
* Row-level filter + audit / membership scoping.
* Idempotent schema migration.

All tests use ``tmp_path`` so they never touch ``~/.novel-fusion/``.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from web_monolith.audit.models import AuditAction, AuditEvent
from web_monolith.audit.store import AuditStore
from web_monolith.auth.membership import MembershipRegistry
from web_monolith.auth.models import ProjectRole
from web_monolith.tenancy import (
    DEFAULT_TENANT_ID,
    IsolationLevel,
    Tenant,
    TenantPlan,
    TenantStatus,
)
from web_monolith.tenancy.middleware import (
    TenantMiddleware,
    _extract_subdomain,
)
from web_monolith.tenancy.rls import (
    apply_tenant_to_dict,
    strip_other_tenants,
    with_tenant_filter,
)
from web_monolith.tenancy.schema import (
    CURRENT_VERSION,
    run_migration,
)
from web_monolith.tenancy.store import (
    DuplicateTenantError,
    InvalidStatusTransitionError,
    TenantStore,
)


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def tenants_db(tmp_path: Path) -> TenantStore:
    """A fresh per-test TenantStore anchored at a tmp SQLite file."""
    return TenantStore(db_path=tmp_path / "tenants.db")


@pytest.fixture
def audit_db(tmp_path: Path) -> AuditStore:
    """A fresh AuditStore with the V2.4 tenant_id column pre-applied."""
    db = tmp_path / "audit.db"
    run_migration(db)
    return AuditStore(db_path=db)


@pytest.fixture
def members_db(tmp_path: Path) -> MembershipRegistry:
    db = tmp_path / "membership.db"
    run_migration(db)
    return MembershipRegistry(db_path=db)


def _tenant(slug: str, **kwargs: Any) -> Tenant:
    return Tenant(
        id=slug,
        display_name=kwargs.pop("display_name", slug.title()),
        plan=kwargs.pop("plan", TenantPlan.PRO),
        status=kwargs.pop("status", TenantStatus.ACTIVE),
        settings=kwargs.pop("settings", {}),
        isolation_level=kwargs.pop("isolation_level", IsolationLevel.LOGICAL),
        **kwargs,
    )


# ---------------------------------------------------------------------------
# 1. Tenant CRUD lifecycle
# ---------------------------------------------------------------------------


def test_tenant_create_get_list_suspend_archive(tenants_db: TenantStore) -> None:
    """create → get → list → suspend → archive transition chain."""
    tenants_db.create_tenant(_tenant("acme"))
    tenants_db.create_tenant(_tenant("contoso", plan=TenantPlan.ENTERPRISE))
    # Default tenant is implicit.
    assert tenants_db.get_tenant("acme").display_name == "Acme"
    assert tenants_db.get_tenant("default") is not None

    listed = tenants_db.list_tenants()
    slugs = {t.id for t in listed}
    # The DB store lists the master rows; the ``default`` tenant is
    # implicit and exposed via get_tenant() only.
    assert {"acme", "contoso"}.issubset(slugs)

    # Suspend then archive.
    suspended = tenants_db.suspend_tenant("acme")
    assert suspended is not None
    assert suspended.status == TenantStatus.SUSPENDED

    archived = tenants_db.archive_tenant("acme")
    assert archived is not None
    assert archived.status == TenantStatus.ARCHIVED

    # Already-archived → archive again is rejected (transition guard).
    with pytest.raises(InvalidStatusTransitionError):
        tenants_db.archive_tenant("acme")

    # Duplicate create is rejected.
    with pytest.raises(DuplicateTenantError):
        tenants_db.create_tenant(_tenant("acme"))


# ---------------------------------------------------------------------------
# 2. Middleware — header extraction + reject + dev fallback
# ---------------------------------------------------------------------------


def _run_asgi(app, scope: dict) -> tuple[int, dict[str, str], bytes]:
    """Drive the ASGI middleware with the given scope.

    Returns ``(status, headers, body)`` for the response.
    """
    sent: list[dict[str, Any]] = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    import asyncio

    asyncio.run(app(scope, receive, send))

    status = 0
    headers: dict[str, str] = {}
    body = b""
    for msg in sent:
        if msg["type"] == "http.response.start":
            status = msg["status"]
            headers = {k.decode(): v.decode() for k, v in msg.get("headers", [])}
        elif msg["type"] == "http.response.body":
            body += msg.get("body", b"")
    return status, headers, body


def _asgi_downstream(state: dict[str, Any]):
    """Build a tiny ASGI downstream that records the resolved tenant."""

    async def app(scope, receive, send):
        # Echo back the tenant id we observed on request.state.
        body = (
            f'tenant_id={(scope.get("state") or {}).get("tenant_id", "<none>")}'
        ).encode()
        await send({"type": "http.response.start", "status": 200, "headers": [
            (b"content-type", b"text/plain"),
            (b"content-length", str(len(body)).encode()),
        ]})
        await send({"type": "http.response.body", "body": body})

    return app


def test_tenant_middleware_extracts_x_tenant_id_header(
    tenants_db: TenantStore, monkeypatch,
) -> None:
    """``X-Tenant-Id`` header drives tenant resolution end-to-end."""
    tenants_db.create_tenant(_tenant("acme"))
    os.environ["TENANCY_BASE_DOMAIN"] = "novel-fusion.app"
    monkeypatch.delenv("TENANCY_DEV_MODE", raising=False)
    TenantMiddleware.set_tenant_store_override(tenants_db)
    try:
        downstream = _asgi_downstream({})
        app = TenantMiddleware(downstream)
        scope = {
            "type": "http",
            "path": "/projects/anything",
            "headers": [(b"host", b"example.test"), (b"x-tenant-id", b"acme")],
            "query_string": b"",
            "state": {},
        }
        status, _, body = _run_asgi(app, scope)
        assert status == 200, body
        assert b"tenant_id=acme" in body
    finally:
        TenantMiddleware.set_tenant_store_override(None)


def test_tenant_middleware_rejects_unknown_tenant_403(monkeypatch) -> None:
    """Unknown ``X-Tenant-Id`` returns 403 with ``code=TENANT_UNKNOWN``."""
    monkeypatch.delenv("TENANCY_DEV_MODE", raising=False)
    os.environ["TENANCY_BASE_DOMAIN"] = "novel-fusion.app"

    async def downstream(scope, receive, send):  # pragma: no cover
        raise AssertionError("downstream should not run for unknown tenant")

    app = TenantMiddleware(downstream)
    scope = {
        "type": "http",
        "path": "/projects/anything",
        "headers": [(b"host", b"example.test"), (b"x-tenant-id", b"ghost")],
        "query_string": b"",
        "state": {},
    }
    status, headers, body = _run_asgi(app, scope)
    assert status == 403
    assert headers.get("content-type", "").startswith("application/json")
    assert b"TENANT_UNKNOWN" in body


def test_tenant_middleware_dev_fallback_query_param(
    tenants_db: TenantStore, monkeypatch,
) -> None:
    """When ``TENANCY_DEV_MODE=1``, ``?as_tenant=...`` resolves the tenant."""
    tenants_db.create_tenant(_tenant("dev1"))
    monkeypatch.setenv("TENANCY_DEV_MODE", "1")
    monkeypatch.setenv("TENANCY_BASE_DOMAIN", "novel-fusion.app")
    TenantMiddleware.set_tenant_store_override(tenants_db)
    try:
        downstream = _asgi_downstream({})
        app = TenantMiddleware(downstream)
        scope = {
            "type": "http",
            "path": "/projects/anything",
            "headers": [(b"host", b"localhost")],
            "query_string": b"as_tenant=dev1",
            "state": {},
        }
        status, _, body = _run_asgi(app, scope)
        assert status == 200
        assert b"tenant_id=dev1" in body
    finally:
        TenantMiddleware.set_tenant_store_override(None)


def test_tenant_middleware_subdomain_extracts() -> None:
    """Subdomain resolution — pure helper."""
    assert _extract_subdomain("acme.novel-fusion.app", "novel-fusion.app") == "acme"
    assert _extract_subdomain("acme.novel-fusion.app:443", "novel-fusion.app") == "acme"
    assert _extract_subdomain("www.novel-fusion.app", "novel-fusion.app") is None
    assert _extract_subdomain("novel-fusion.app", "novel-fusion.app") is None
    assert _extract_subdomain("acme.example.com", "novel-fusion.app") is None
    # Invalid slugs are rejected.
    assert _extract_subdomain("BAD!.novel-fusion.app", "novel-fusion.app") is None


# ---------------------------------------------------------------------------
# 3. Row-level filter
# ---------------------------------------------------------------------------


def test_row_level_filter_strips_cross_tenant_records() -> None:
    """with_tenant_filter appends a WHERE tenant_id = ? predicate."""
    sql = "SELECT id, name FROM projects WHERE name = ?"
    new_sql, params = with_tenant_filter(sql, "acme", params=["alpha"])
    assert "tenant_id = ?" in new_sql
    assert params == ["alpha", "acme"]

    # Already-filtered queries are passed through unchanged.
    sql2 = "SELECT id FROM projects WHERE tenant_id = ? AND name = ?"
    same_sql, same_params = with_tenant_filter(sql2, "acme", params=["acme", "alpha"])
    assert same_sql == sql2
    assert same_params == ["acme", "alpha"]

    # strip_other_tenants is the belt-and-braces list filter.
    rows = [
        {"id": "1", "tenant_id": "acme"},
        {"id": "2", "tenant_id": "contoso"},
        {"id": "3"},  # missing tenant_id → treated as default
    ]
    assert strip_other_tenants(rows, "acme") == [{"id": "1", "tenant_id": "acme"}]
    assert strip_other_tenants(rows, "default") == [{"id": "3"}]

    # Cross-tenant writes are blocked.
    with pytest.raises(PermissionError):
        apply_tenant_to_dict({"tenant_id": "contoso"}, "acme")


def test_audit_events_scoped_to_tenant(audit_db: AuditStore) -> None:
    """Audit reads are restricted to the supplied tenant."""
    audit_db.record(
        AuditEvent(action=AuditAction.CHAPTER_COMMIT, actor_id="alice"),
        tenant_id="acme",
    )
    audit_db.record(
        AuditEvent(action=AuditAction.CHAPTER_COMMIT, actor_id="alice"),
        tenant_id="contoso",
    )
    # No tenant filter → returns the ``default`` tenant only.
    assert len(audit_db.list_for_user("alice")) == 0
    # Tenant filter restricts the read.
    acme_rows = audit_db.list_for_user("alice", tenant_id="acme")
    contoso_rows = audit_db.list_for_user("alice", tenant_id="contoso")
    assert len(acme_rows) == 1 and len(contoso_rows) == 1
    assert acme_rows[0].actor_id == "alice"
    assert audit_db.count_for_user("alice", tenant_id="acme") == 1


def test_memberships_scoped_to_tenant(members_db: MembershipRegistry) -> None:
    """Membership grants are scoped to the supplied tenant."""
    members_db.grant("alice", "p1", ProjectRole.OWNER, tenant_id="acme")
    members_db.grant("bob", "p1", ProjectRole.OWNER, tenant_id="acme")
    members_db.grant("bob", "p2", ProjectRole.VIEWER, tenant_id="contoso")

    # Same project_id, different tenants — alice's role on p1 is
    # *only* visible inside acme.
    assert members_db.list_user_projects("alice", tenant_id="acme") == {"p1"}
    assert members_db.list_user_projects("alice", tenant_id="contoso") == set()

    # Bob has memberships in BOTH tenants; the unfiltered view returns
    # the union (V2.1–V2.3 behaviour for callers that haven't been
    # migrated yet).
    assert members_db.list_user_projects("bob") == {"p1", "p2"}
    assert members_db.list_user_projects("bob", tenant_id="acme") == {"p1"}
    assert members_db.list_user_projects("bob", tenant_id="contoso") == {"p2"}

    # Revocation is also tenant-scoped.
    assert members_db.revoke("bob", "p2", tenant_id="contoso") == 1
    assert members_db.list_user_projects("bob", tenant_id="contoso") == set()


# ---------------------------------------------------------------------------
# 4. Migration idempotency
# ---------------------------------------------------------------------------


def test_migration_idempotent_skips_already_applied(tmp_path: Path) -> None:
    """Re-running the migration is a no-op once ``CURRENT_VERSION`` is recorded."""
    db = tmp_path / "fresh.db"
    first = run_migration(db, verbose=False)
    assert "tenants" in first["created"]
    second = run_migration(db, verbose=False)
    assert second == {"created": [], "altered": []}
    # The version stamp survives re-runs.
    from web_monolith.tenancy.schema import migration_status

    status = migration_status(db)
    assert any(a["version"] == CURRENT_VERSION for a in status["applied"])


def test_migration_adds_tenant_id_to_existing_tables(tmp_path: Path) -> None:
    """Migration back-fills ``tenant_id`` with ``'default'`` on legacy DBs."""
    import sqlite3

    db = tmp_path / "legacy.db"
    # Simulate a pre-V2.4 DB with an audit_events table missing
    # the tenant_id column.
    conn = sqlite3.connect(str(db))
    conn.execute(
        """
        CREATE TABLE audit_events (
            id TEXT PRIMARY KEY,
            ts TEXT NOT NULL,
            actor_id TEXT NOT NULL DEFAULT 'anonymous',
            action TEXT NOT NULL,
            project_id TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "INSERT INTO audit_events (id, ts, action) VALUES (?, ?, ?);",
        ("row-1", "2026-07-04T00:00:00Z", "LOGIN"),
    )
    conn.commit()
    conn.close()

    summary = run_migration(db)
    assert "audit_events" in summary["created"] or any(
        item.startswith("audit_events") for item in summary["altered"]
    )
    # The pre-existing row got back-filled to 'default'.
    conn = sqlite3.connect(str(db))
    row = conn.execute(
        "SELECT tenant_id FROM audit_events WHERE id = ?;", ("row-1",),
    ).fetchone()
    conn.close()
    assert row[0] == DEFAULT_TENANT_ID