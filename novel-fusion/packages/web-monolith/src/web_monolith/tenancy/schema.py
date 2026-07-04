"""Idempotent schema migration — V2.4 subagent P.

Adds a ``tenant_id`` column to every domain table, creates the
``tenants`` master table, and tracks applied versions in
``_migrations``.  Existing single-tenant data keeps working because
every new column has ``NOT NULL DEFAULT 'default'``.

The migration is **idempotent** — re-running it against an already-
migrated DB is a no-op.  :func:`run_migration` consults
``_migrations.version`` and skips already-applied steps.

Table coverage
--------------
* ``tenants``           — new master table (id, display_name, plan, status, ...)
* ``tasks``             — add ``tenant_id`` + index
* ``audit_events``      — add ``tenant_id`` + index
* ``quotas``            — already tenant-scoped (no change to columns)
* ``memberships``       — add ``tenant_id`` + index
* ``projects``          — add ``tenant_id`` + index
* ``chapters``          — add ``tenant_id`` + index

For tables that do not yet exist in the target DB (e.g. fresh
installs before :mod:`web_monolith.audit.store` has run once) the
migration creates them with ``tenant_id`` already in the column list,
so the very next :class:`AuditStore` initialise picks up the modern
schema.
"""
from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from typing import Iterable

from . import DEFAULT_TENANT_ID

_LOG = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Schema fragments
# ---------------------------------------------------------------------------

# Master tenant table — created from scratch by run_migration().
_TENANTS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS tenants (
    id              TEXT PRIMARY KEY,
    display_name    TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL,
    plan            TEXT NOT NULL DEFAULT 'free'
                       CHECK (plan IN ('free','pro','enterprise')),
    status          TEXT NOT NULL DEFAULT 'active'
                       CHECK (status IN ('active','suspended','archived')),
    settings_json   TEXT NOT NULL DEFAULT '{}',
    isolation_level TEXT NOT NULL DEFAULT 'logical'
                       CHECK (isolation_level IN ('logical','physical'))
);
"""

_TENANTS_INDEX_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_tenants_status ON tenants(status);",
]

# Domain tables that need a tenant_id column.  The migration adds the
# column to every table, creates indexes, and back-fills existing rows
# to 'default'.  (table_name, exists_check_sql, primary_key_column)
_DOMAIN_TABLES: tuple[tuple[str, str, str], ...] = (
    ("tasks", "tasks", "id"),
    ("audit_events", "audit_events", "id"),
    ("quotas", "quotas", "tenant_id"),
    ("project_memberships", "project_memberships", None),
    ("projects", "projects", "id"),
    ("chapters", "chapters", "id"),
)

# Canonical schema definitions used when the table doesn't yet exist
# (fresh install path).  Mirrors the V2.1 / V2.2 columns exactly so the
# runtime code doesn't notice the difference.  The dict key MUST match
# the *actual table name* so ``_DOMAIN_TABLES`` and this dict stay in
# sync.
_CREATE_TABLE_SQL: dict[str, str] = {
    "tasks": """
        CREATE TABLE IF NOT EXISTS tasks (
            id          TEXT PRIMARY KEY,
            tenant_id   TEXT NOT NULL DEFAULT 'default',
            project_id  TEXT NOT NULL DEFAULT '',
            payload     TEXT NOT NULL DEFAULT '{}',
            state       TEXT NOT NULL DEFAULT 'pending',
            created_at  TEXT NOT NULL,
            updated_at  TEXT NOT NULL
        );
    """,
    "audit_events": """
        CREATE TABLE IF NOT EXISTS audit_events (
            id           TEXT PRIMARY KEY,
            ts           TEXT NOT NULL,
            tenant_id    TEXT NOT NULL DEFAULT 'default',
            actor_id     TEXT NOT NULL DEFAULT 'anonymous',
            actor_email  TEXT NOT NULL DEFAULT '',
            action       TEXT NOT NULL,
            target_type  TEXT NOT NULL DEFAULT '',
            target_id    TEXT NOT NULL DEFAULT '',
            project_id   TEXT NOT NULL DEFAULT '',
            payload      TEXT NOT NULL DEFAULT '{}',
            ip_address   TEXT NOT NULL DEFAULT '',
            user_agent   TEXT NOT NULL DEFAULT ''
        );
    """,
    "quotas": """
        CREATE TABLE IF NOT EXISTS quotas (
            tenant_id    TEXT NOT NULL DEFAULT 'default',
            kind         TEXT NOT NULL,
            limit_value  INTEGER NOT NULL,
            consumed     INTEGER NOT NULL DEFAULT 0,
            period       TEXT NOT NULL DEFAULT 'monthly',
            updated_at   TEXT NOT NULL,
            PRIMARY KEY (tenant_id, kind, period)
        );
    """,
    "project_memberships": """
        CREATE TABLE IF NOT EXISTS project_memberships (
            tenant_id  TEXT NOT NULL DEFAULT 'default',
            user_id    TEXT NOT NULL,
            project_id TEXT NOT NULL,
            role       TEXT NOT NULL CHECK (role IN ('OWNER','CONTRIBUTOR','VIEWER')),
            granted_at TEXT NOT NULL,
            PRIMARY KEY (user_id, project_id, role)
        );
    """,
    "projects": """
        CREATE TABLE IF NOT EXISTS projects (
            id          TEXT PRIMARY KEY,
            tenant_id   TEXT NOT NULL DEFAULT 'default',
            name        TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            created_at  TEXT NOT NULL
        );
    """,
    "chapters": """
        CREATE TABLE IF NOT EXISTS chapters (
            id          TEXT PRIMARY KEY,
            tenant_id   TEXT NOT NULL DEFAULT 'default',
            project_id  TEXT NOT NULL,
            title       TEXT NOT NULL DEFAULT '',
            body_md     TEXT NOT NULL DEFAULT '',
            state       TEXT NOT NULL DEFAULT 'draft',
            created_at  TEXT NOT NULL,
            updated_at  TEXT NOT NULL
        );
    """,
}

# ---------------------------------------------------------------------------
# Migration bookkeeping
# ---------------------------------------------------------------------------

_MIGRATIONS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS _migrations (
    version    TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL
);
"""

CURRENT_VERSION = "v2.4.tenant-id.v1"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _table_has_column(conn: sqlite3.Connection, table: str, column: str) -> bool:
    cur = conn.execute(f"PRAGMA table_info({table});")
    return any(row[1] == column for row in cur.fetchall())


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    cur = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1;",
        (table,),
    )
    return cur.fetchone() is not None


def _already_applied(conn: sqlite3.Connection, version: str) -> bool:
    if not _table_exists(conn, "_migrations"):
        return False
    cur = conn.execute(
        "SELECT 1 FROM _migrations WHERE version = ? LIMIT 1;", (version,),
    )
    return cur.fetchone() is not None


def _record_applied(conn: sqlite3.Connection, version: str) -> None:
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn.execute(
        "INSERT OR IGNORE INTO _migrations (version, applied_at) VALUES (?, ?);",
        (version, now),
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def run_migration(db_path: str | Path, *, verbose: bool = False) -> dict[str, list[str]]:
    """Run the idempotent V2.4 tenant-id migration.

    Args:
        db_path: Target SQLite file.  Created (with parent dir) if absent.
        verbose: When ``True``, log every table/column touched.

    Returns:
        A summary dict ``{"created": [...], "altered": [...]}`` listing
        the SQL operations performed (empty lists on a no-op re-run).
    """
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    summary: dict[str, list[str]] = {"created": [], "altered": []}
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        # _migrations bookkeeping first so we can short-circuit early.
        conn.execute(_MIGRATIONS_TABLE_SQL)
        if _already_applied(conn, CURRENT_VERSION):
            if verbose:
                _LOG.info("tenancy migration %s already applied — no-op", CURRENT_VERSION)
            return summary

        # 1. Create the tenants master table + indexes.
        conn.execute(_TENANTS_TABLE_SQL)
        summary["created"].append("tenants")
        for stmt in _TENANTS_INDEX_SQL:
            conn.execute(stmt)

        # 2. Add tenant_id to each domain table (creating it if absent).
        for _logical_name, actual_table, _pk in _DOMAIN_TABLES:
            # Create the table if it doesn't exist (fresh install).
            if not _table_exists(conn, actual_table):
                create_sql = _CREATE_TABLE_SQL.get(actual_table)
                if create_sql is not None:
                    conn.execute(create_sql)
                    summary["created"].append(actual_table)
                else:
                    if verbose:
                        _LOG.warning(
                            "no create SQL for %s — skipping", actual_table,
                        )
                    continue

            # Add the tenant_id column when missing.
            if not _table_has_column(conn, actual_table, "tenant_id"):
                conn.execute(
                    f"ALTER TABLE {actual_table} ADD COLUMN tenant_id TEXT "
                    f"NOT NULL DEFAULT '{DEFAULT_TENANT_ID}';"
                )
                summary["altered"].append(f"{actual_table}.tenant_id")
            else:
                if verbose:
                    _LOG.info("%s already has tenant_id", actual_table)

            # Add the per-table index.  Index name is tenant-scoped to
            # avoid collisions with existing project_id/actor_id indexes.
            idx_name = f"idx_{actual_table}_tenant"
            conn.execute(
                f"CREATE INDEX IF NOT EXISTS {idx_name} ON {actual_table}(tenant_id);"
            )

        # 3. Record the migration version.
        _record_applied(conn, CURRENT_VERSION)
        if verbose:
            _LOG.info("tenancy migration %s applied", CURRENT_VERSION)
    finally:
        conn.close()
    return summary


def migration_status(db_path: str | Path) -> dict[str, object]:
    """Return a read-only view of which migrations are applied.

    Used by health-checks + the deployment runbook Path K to surface
    drift between web-monolith replicas.
    """
    db_path = Path(db_path)
    if not db_path.is_file():
        return {"applied": [], "current": CURRENT_VERSION, "db_exists": False}
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        if not _table_exists(conn, "_migrations"):
            return {"applied": [], "current": CURRENT_VERSION, "db_exists": True}
        rows = conn.execute(
            "SELECT version, applied_at FROM _migrations ORDER BY applied_at ASC;"
        ).fetchall()
    finally:
        conn.close()
    return {
        "applied": [{"version": r["version"], "applied_at": r["applied_at"]} for r in rows],
        "current": CURRENT_VERSION,
        "db_exists": True,
    }


def list_target_tables() -> Iterable[str]:
    """Return the canonical list of tables the migration touches.

    Used by tests + the CLI to print what will be altered before the
    user confirms ``--dry-run`` → ``apply``.
    """
    return tuple(name for name, _, _ in _DOMAIN_TABLES)


__all__ = [
    "run_migration",
    "migration_status",
    "list_target_tables",
    "CURRENT_VERSION",
]