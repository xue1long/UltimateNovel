"""V2.6 subagent T — multi-region PostgreSQL L2 storage.

This package ships the opt-in PostgreSQL backend that replaces (or
complements) the per-tenant SQLite JSON-state adapter shipped in V1.6
W4.  PostgreSQL is **NOT** the default — the SQLite adapter stays the
dev/test default.  Set ``NOVEL_FUSION_USE_POSTGRES=1`` to opt in.

Layout
------

* :mod:`.postgres_schema`  — DDL + composite indexes + version_vector.
* :mod:`.rls`               — Row-level security helpers (app.current_tenant).
* :mod:`.pool`              — Region-aware ``asyncpg`` connection pool.
* :mod:`.replication`       — WAL streamer (logical slots) + conflict resolution.

Every module degrades gracefully when :mod:`asyncpg` is not installed —
importing :mod:`web_monolith.storage` always succeeds; the PostgreSQL
classes raise :class:`PostgresUnavailableError` only when actually used.

Backward compatibility
----------------------
The V1.6 W4 :class:`PersistentMemoryAdapter` and the V2.4 tenancy
module are untouched.  Existing routes keep reading from SQLite; the
PostgreSQL backend is only activated when the env var is set.
"""
from __future__ import annotations

from .postgres_schema import (
    CURRENT_SCHEMA_VERSION,
    PostgresSchemaError,
    ensure_schema,
    schema_ddl,
)
from .rls import (
    RLSContext,
    install_rls_policies,
    install_rls_policies_admin_bypass,
    with_tenant_session,
)
from .pool import PostgresPool, PostgresPoolError
from .replication import (
    ConflictRejectedError,
    WALStreamer,
    last_write_wins,
)


__all__ = [
    # schema
    "CURRENT_SCHEMA_VERSION",
    "PostgresSchemaError",
    "schema_ddl",
    "ensure_schema",
    # RLS
    "RLSContext",
    "with_tenant_session",
    "install_rls_policies",
    "install_rls_policies_admin_bypass",
    # pool
    "PostgresPool",
    "PostgresPoolError",
    # replication
    "WALStreamer",
    "ConflictRejectedError",
    "last_write_wins",
]