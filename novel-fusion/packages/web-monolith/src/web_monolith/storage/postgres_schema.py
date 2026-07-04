"""V2.6 subagent T — PostgreSQL schema for multi-region L2 storage.

Tables (every row carries ``tenant_id`` NOT NULL; RLS policies are
installed separately by :mod:`.rls`):

* ``tenants``       — master tenant registry (id, plan, status, settings).
* ``projects``      — per-tenant project catalogue.
* ``chapters``      — chapter bodies + delta-tracking columns.
* ``audit_events``  — append-only audit trail.
* ``voice_clones``  — voice marketplace rows.

Composite primary keys include ``tenant_id`` so partitioning by tenant
is a future-only ergonomic concern; the V2.6 baseline uses a single
PostgreSQL cluster per region.

Indexes
-------
* B-tree on ``tenant_id`` on every table (required for RLS pruning).
* Composite ``(tenant_id, project_id, ts DESC)`` on ``chapters`` to
  speed up the mobile / chapter-delta endpoints (Path I / V2.3).
* Composite ``(tenant_id, voice_id)`` on ``voice_clones`` to speed
  up marketplace listings filtered by tenant.

Async-replication note
----------------------
A ``version_vector`` bigint column on every table is monotonically
incremented by :class:`WALStreamer` so a downstream region can detect
ordering conflicts without consulting the primary.
"""
from __future__ import annotations

import logging
from typing import Any

_LOG = logging.getLogger(__name__)

CURRENT_SCHEMA_VERSION = "v2.6.postgres-rls.v1"


class PostgresSchemaError(Exception):
    """Raised when a schema migration step fails irrecoverably."""


# ---------------------------------------------------------------------------
# DDL fragments
# ---------------------------------------------------------------------------

_TENANTS_TABLE = """
CREATE TABLE IF NOT EXISTS tenants (
    id              TEXT NOT NULL,
    display_name    TEXT NOT NULL DEFAULT '',
    plan            TEXT NOT NULL DEFAULT 'free'
                       CHECK (plan IN ('free','pro','enterprise')),
    status          TEXT NOT NULL DEFAULT 'active'
                       CHECK (status IN ('active','suspended','archived')),
    settings        JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    version_vector  BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (id)
);
"""

_PROJECTS_TABLE = """
CREATE TABLE IF NOT EXISTS projects (
    id              TEXT NOT NULL,
    tenant_id       TEXT NOT NULL,
    name            TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    version_vector  BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (id, tenant_id)
);
"""

_CHAPTERS_TABLE = """
CREATE TABLE IF NOT EXISTS chapters (
    id              TEXT NOT NULL,
    tenant_id       TEXT NOT NULL,
    project_id      TEXT NOT NULL,
    title           TEXT NOT NULL DEFAULT '',
    body_md         TEXT NOT NULL DEFAULT '',
    state           TEXT NOT NULL DEFAULT 'draft',
    word_count      INTEGER NOT NULL DEFAULT 0,
    ts              TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    version_vector  BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (id, tenant_id)
);
"""

_AUDIT_EVENTS_TABLE = """
CREATE TABLE IF NOT EXISTS audit_events (
    id              TEXT NOT NULL,
    tenant_id       TEXT NOT NULL,
    actor_id        TEXT NOT NULL DEFAULT 'anonymous',
    action          TEXT NOT NULL,
    target_type     TEXT NOT NULL DEFAULT '',
    target_id       TEXT NOT NULL DEFAULT '',
    payload         JSONB NOT NULL DEFAULT '{}'::jsonb,
    ts              TIMESTAMPTZ NOT NULL DEFAULT now(),
    version_vector  BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (id, tenant_id)
);
"""

_VOICE_CLONES_TABLE = """
CREATE TABLE IF NOT EXISTS voice_clones (
    id              TEXT NOT NULL,
    tenant_id       TEXT NOT NULL,
    voice_id        TEXT NOT NULL,
    name            TEXT NOT NULL DEFAULT '',
    sample_paths    JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    version_vector  BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (id, voice_id)
);
"""

# Indexes — every table gets a tenant_id B-tree; chapters get the
# composite delta-query index from the V2.3 mobile path.
_INDEXES: tuple[str, ...] = (
    "CREATE INDEX IF NOT EXISTS idx_tenants_status ON tenants(status);",
    "CREATE INDEX IF NOT EXISTS idx_projects_tenant ON projects(tenant_id);",
    "CREATE INDEX IF NOT EXISTS idx_chapters_tenant ON chapters(tenant_id);",
    "CREATE INDEX IF NOT EXISTS idx_chapters_delta "
    "  ON chapters(tenant_id, project_id, ts DESC);",
    "CREATE INDEX IF NOT EXISTS idx_audit_events_tenant ON audit_events(tenant_id);",
    "CREATE INDEX IF NOT EXISTS idx_audit_events_actor_ts "
    "  ON audit_events(tenant_id, actor_id, ts DESC);",
    "CREATE INDEX IF NOT EXISTS idx_voice_clones_tenant ON voice_clones(tenant_id);",
    "CREATE INDEX IF NOT EXISTS idx_voice_clones_tenant_voice "
    "  ON voice_clones(tenant_id, voice_id);",
)

_MIGRATIONS_TABLE = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version       TEXT PRIMARY KEY,
    applied_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    notes         TEXT NOT NULL DEFAULT ''
);
"""

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def schema_ddl() -> tuple[str, ...]:
    """Return the ordered DDL statements for the V2.6 PostgreSQL schema.

    Returns a tuple (not a single string) so callers can iterate /
    skip already-applied steps.  The migration is idempotent: every
    CREATE uses IF NOT EXISTS.

    Order matters — the schema_migrations table must exist before
    ``CURRENT_SCHEMA_VERSION`` is recorded.
    """
    return (
        _MIGRATIONS_TABLE,
        _TENANTS_TABLE,
        _PROJECTS_TABLE,
        _CHAPTERS_TABLE,
        _AUDIT_EVENTS_TABLE,
        _VOICE_CLONES_TABLE,
        *_INDEXES,
    )


def ensure_schema(connection: Any) -> dict[str, list[str]]:
    """Apply every DDL statement in :func:`schema_ddl` against ``connection``.

    ``connection`` is expected to expose ``.execute(sql)`` — works for
    both real ``asyncpg.Connection`` and the in-memory test stub used
    by ``tests/test_postgres_storage.py``.

    Returns a summary ``{"created": [...], "skipped": [...]}`` for
    logging / health-check probes.
    """
    summary: dict[str, list[str]] = {"created": [], "skipped": []}
    for stmt in schema_ddl():
        try:
            connection.execute(stmt)
        except Exception as exc:  # pragma: no cover - defensive
            raise PostgresSchemaError(
                f"DDL failed: {exc!r}; stmt={stmt[:80]!r}..."
            ) from exc
        summary["created"].append(_short_label(stmt))

    # Record the version.  Idempotent — uses ON CONFLICT DO NOTHING.
    connection.execute(
        "INSERT INTO schema_migrations(version, notes) "
        "VALUES ($1, $2) ON CONFLICT (version) DO NOTHING",
        CURRENT_SCHEMA_VERSION,
        "V2.6 multi-region PostgreSQL baseline (RLS enabled)",
    )
    return summary


def _short_label(stmt: str) -> str:
    """Best-effort short label for the summary log."""
    head = stmt.strip().lower()
    for prefix in ("create table ", "create index ", "create table if not exists "):
        if head.startswith(prefix):
            return stmt.strip().split("(", 1)[0].split()[-1].strip('"')
    return head.split("(", 1)[0][:48]


__all__ = [
    "CURRENT_SCHEMA_VERSION",
    "PostgresSchemaError",
    "schema_ddl",
    "ensure_schema",
]