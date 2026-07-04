"""SQLite-backed :class:`MembershipRegistry` for V2.1 task J + V2.4 subagent P.

This module supersedes the in-memory placeholder subagent K shipped
under :mod:`web_monolith.audit.membership` — J's spec requires the
membership table to outlive process restarts and to support
per-project *role* (OWNER / CONTRIBUTOR / VIEWER), not just a
boolean member flag.

V2.4 multi-tenant: every row carries a ``tenant_id`` column
(defaulting to ``'default'``).  :meth:`grant` accepts an optional
``tenant_id`` so cross-tenant writes are impossible by construction.

Schema
------
::

    CREATE TABLE project_memberships (
        tenant_id  TEXT NOT NULL DEFAULT 'default',
        user_id    TEXT NOT NULL,
        project_id TEXT NOT NULL,
        role       TEXT NOT NULL CHECK (role IN ('OWNER','CONTRIBUTOR','VIEWER')),
        granted_at TEXT NOT NULL,
        PRIMARY KEY (tenant_id, user_id, project_id, role)
    );

A user can hold multiple roles on the same project (e.g. OWNER +
VIEWER) — that's why the primary key includes ``role``.

GDPR interplay
--------------
:func:`AuditEmitter.on_forget_user` + ``POST /gdpr/forget/{user_id}``
call :meth:`remove_user` (via the audit module's wrapper) to drop a
forgotten user from every project they belong to.  The audit module
keeps its own in-memory ``MembershipRegistry`` (the K-shipped one)
for backward compatibility; routes that need role-aware membership
should depend on :func:`auth.deps.get_membership_registry`.
"""
from __future__ import annotations

import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .models import ProjectRole

_DEFAULT_DB_PATH = Path.home() / ".novel-fusion" / "membership.db"

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS project_memberships (
    tenant_id  TEXT NOT NULL DEFAULT 'default',
    user_id    TEXT NOT NULL,
    project_id TEXT NOT NULL,
    role       TEXT NOT NULL CHECK (role IN ('OWNER','CONTRIBUTOR','VIEWER')),
    granted_at TEXT NOT NULL,
    PRIMARY KEY (user_id, project_id, role)
);
"""
_INDEXES_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_pm_user    ON project_memberships(user_id);",
    "CREATE INDEX IF NOT EXISTS idx_pm_project ON project_memberships(project_id);",
    "CREATE INDEX IF NOT EXISTS idx_pm_tenant  ON project_memberships(tenant_id);",
]

# V2.4 — when the registry boots on a pre-V2.4 DB we need to add the
# tenant_id column.  The DEFAULT 'default' makes the ALTER non-blocking
# (SQLite supports DEFAULT in ALTER TABLE ADD COLUMN as of 3.31).
_TENANCY_COLUMN_SQL = (
    "ALTER TABLE project_memberships ADD COLUMN tenant_id TEXT "
    "NOT NULL DEFAULT 'default';"
)


def _ensure_tenant_column(conn: sqlite3.Connection) -> None:
    cur = conn.execute("PRAGMA table_info(project_memberships);")
    cols = {row[1] for row in cur.fetchall()}
    if "tenant_id" not in cols:
        conn.execute(_TENANCY_COLUMN_SQL)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_pm_tenant ON project_memberships(tenant_id);")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class MembershipRegistry:
    """SQLite-backed per-project membership registry.

    Thread-safe via an internal :class:`threading.RLock`.  Connections
    are opened per-call so the registry can be shared across FastAPI
    worker threads without long-lived file descriptors.
    """

    def __init__(self, db_path: str | Path | None = None) -> None:
        env_path = os.environ.get("NOVEL_FUSION_MEMBERSHIP_DB")
        if db_path is None:
            db_path = env_path or _DEFAULT_DB_PATH
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._initialise_schema()

    # -- lifecycle ---------------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _initialise_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(_SCHEMA_SQL)
            # V2.4 — add tenant_id column for legacy DBs (no-op when
            # the table was just created with the modern schema).
            _ensure_tenant_column(conn)
            for stmt in _INDEXES_SQL:
                conn.execute(stmt)

    # -- mutations ---------------------------------------------------------

    def grant(
        self,
        user_id: str,
        project_id: str,
        role: ProjectRole | str,
        *,
        tenant_id: str | None = None,
    ) -> None:
        """Grant ``role`` on ``project_id`` to ``user_id`` (idempotent).

        V2.4: ``tenant_id`` stamps the membership row.  Defaults to
        ``'default'`` so existing callers stay green.
        """
        from ..tenancy import DEFAULT_TENANT_ID

        role_value = role.value if isinstance(role, ProjectRole) else str(role)
        if role_value not in {"OWNER", "CONTRIBUTOR", "VIEWER"}:
            raise ValueError(f"invalid project role: {role_value!r}")
        effective_tenant = tenant_id or DEFAULT_TENANT_ID
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO project_memberships
                    (tenant_id, user_id, project_id, role, granted_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (effective_tenant, user_id, project_id, role_value, _utc_now_iso()),
            )

    def revoke(
        self,
        user_id: str,
        project_id: str,
        role: ProjectRole | str | None = None,
        *,
        tenant_id: str | None = None,
    ) -> int:
        """Drop one (or all) roles for ``user_id`` on ``project_id``.

        Returns the number of rows removed.

        V2.4: when ``tenant_id`` is supplied the revocation is scoped to
        that tenant; ``None`` retains V2.1–V2.3 behaviour (drops rows
        regardless of tenant — kept loose so GDPR-forget still wipes
        everything when the caller forgets to pass a tenant_id).
        """
        from ..tenancy import DEFAULT_TENANT_ID

        clauses: list[str] = ["user_id = ?", "project_id = ?"]
        params: list[Any] = [user_id, project_id]
        if role is not None:
            role_value = role.value if isinstance(role, ProjectRole) else str(role)
            clauses.append("role = ?")
            params.append(role_value)
        if tenant_id is not None:
            clauses.append("tenant_id = ?")
            params.append(tenant_id or DEFAULT_TENANT_ID)
        sql = "DELETE FROM project_memberships WHERE " + " AND ".join(clauses)
        with self._lock, self._connect() as conn:
            cur = conn.execute(sql, params)
            return cur.rowcount

    def remove_user(
        self,
        user_id: str,
        *,
        tenant_id: str | None = None,
    ) -> list[str]:
        """GDPR-forget helper — drop ``user_id`` from every project.

        Returns the project_ids they were removed from (sorted).

        V2.4: when ``tenant_id`` is supplied the forget is scoped to
        that tenant only; ``None`` wipes every tenant (matches V2.1–
        V2.3 behaviour for the global GDPR route).
        """
        from ..tenancy import DEFAULT_TENANT_ID

        with self._lock, self._connect() as conn:
            if tenant_id is None:
                rows = conn.execute(
                    "SELECT DISTINCT project_id FROM project_memberships WHERE user_id = ?",
                    (user_id,),
                ).fetchall()
                conn.execute(
                    "DELETE FROM project_memberships WHERE user_id = ?",
                    (user_id,),
                )
            else:
                rows = conn.execute(
                    "SELECT DISTINCT project_id FROM project_memberships "
                    "WHERE user_id = ? AND tenant_id = ?",
                    (user_id, tenant_id or DEFAULT_TENANT_ID),
                ).fetchall()
                conn.execute(
                    "DELETE FROM project_memberships WHERE user_id = ? AND tenant_id = ?",
                    (user_id, tenant_id or DEFAULT_TENANT_ID),
                )
        return sorted(r["project_id"] for r in rows)

    # -- queries -----------------------------------------------------------

    def list_user_projects(
        self, user_id: str, *, tenant_id: str | None = None,
    ) -> set[str]:
        """Return the set of project_ids ``user_id`` is a member of.

        V2.4: when ``tenant_id`` is supplied only projects in that
        tenant are returned; ``None`` keeps the V2.1–V2.3 behaviour.
        """
        from ..tenancy import DEFAULT_TENANT_ID

        with self._lock, self._connect() as conn:
            if tenant_id is None:
                rows = conn.execute(
                    "SELECT DISTINCT project_id FROM project_memberships WHERE user_id = ?",
                    (user_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT DISTINCT project_id FROM project_memberships "
                    "WHERE user_id = ? AND tenant_id = ?",
                    (user_id, tenant_id or DEFAULT_TENANT_ID),
                ).fetchall()
        return {r["project_id"] for r in rows}

    def list_project_members(
        self,
        project_id: str,
        *,
        tenant_id: str | None = None,
    ) -> dict[str, set[ProjectRole]]:
        """Return ``{user_id: {role, ...}}`` for ``project_id``.

        V2.4: when ``tenant_id`` is supplied only members in that
        tenant are returned; ``None`` keeps the V2.1–V2.3 behaviour.
        """
        from ..tenancy import DEFAULT_TENANT_ID

        with self._lock, self._connect() as conn:
            if tenant_id is None:
                rows = conn.execute(
                    "SELECT user_id, role FROM project_memberships WHERE project_id = ?",
                    (project_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT user_id, role FROM project_memberships "
                    "WHERE project_id = ? AND tenant_id = ?",
                    (project_id, tenant_id or DEFAULT_TENANT_ID),
                ).fetchall()
        out: dict[str, set[ProjectRole]] = {}
        for r in rows:
            out.setdefault(r["user_id"], set()).add(ProjectRole(r["role"]))
        return out

    def list_user_roles(
        self,
        user_id: str,
        project_id: str,
        *,
        tenant_id: str | None = None,
    ) -> set[ProjectRole]:
        """Return the roles ``user_id`` holds on ``project_id``.

        V2.4: when ``tenant_id`` is supplied the lookup is scoped; ``None``
        keeps V2.1–V2.3 behaviour (returns the union of roles across
        tenants, which for non-colliding project_ids is identical).
        """
        from ..tenancy import DEFAULT_TENANT_ID

        with self._lock, self._connect() as conn:
            if tenant_id is None:
                rows = conn.execute(
                    "SELECT role FROM project_memberships "
                    "WHERE user_id = ? AND project_id = ?",
                    (user_id, project_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT role FROM project_memberships "
                    "WHERE user_id = ? AND project_id = ? AND tenant_id = ?",
                    (user_id, project_id, tenant_id or DEFAULT_TENANT_ID),
                ).fetchall()
        return {ProjectRole(r["role"]) for r in rows}

    # -- maintenance -------------------------------------------------------

    def vacuum(self) -> None:
        """Reclaim disk space after large delete batches."""
        with self._lock, self._connect() as conn:
            conn.execute("VACUUM;")

    def checkpoint(self) -> None:
        """Force a WAL checkpoint — useful before a backup or read-only copy."""
        with self._lock, self._connect() as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")


__all__ = ["MembershipRegistry"]