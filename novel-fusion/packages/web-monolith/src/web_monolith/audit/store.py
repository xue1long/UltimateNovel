"""Append-only SQLite audit store (V2.1 task K + V2.4 subagent P).

The store uses **WAL mode** (``PRAGMA journal_mode=WAL``) so writes are
durable across crashes without holding a write lock for readers.  The
default database path is ``~/.novel-fusion/audit.db``; tests inject a
``tmp_path`` via the ``db_path`` constructor arg.

V2.4 multi-tenant: every row carries a ``tenant_id`` column
(defaulting to ``'default'``).  Reads via :meth:`query`,
:meth:`list_for_user`, and :meth:`count_for_user` accept an optional
``tenant_id`` filter — pass ``None`` to preserve the V2.1 single-tenant
behaviour.

Schema
------
::

    CREATE TABLE audit_events (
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
    CREATE INDEX idx_audit_project_ts ON audit_events(project_id, ts);
    CREATE INDEX idx_audit_actor_ts   ON audit_events(actor_id, ts);
    CREATE INDEX idx_audit_action_ts  ON audit_events(action, ts);
    CREATE INDEX idx_audit_tenant     ON audit_events(tenant_id);

GDPR compliance notes
----------------------
:meth:`forget_user` redacts ``actor_email`` and ``ip_address`` in-place
(rather than DELETE) so:

* the cryptographic chain (event ``id`` + ``ts``) is preserved,
* foreign-key joins from other tables still work,
* audit history for ``actor_id`` survives for legitimate compliance /
  forensic needs without exposing PII.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from .models import AuditAction, AuditEvent

_DEFAULT_DB_PATH = Path.home() / ".novel-fusion" / "audit.db"

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS audit_events (
    id           TEXT PRIMARY KEY,
    ts           TEXT NOT NULL,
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
"""

_INDEXES_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_audit_project_ts ON audit_events(project_id, ts);",
    "CREATE INDEX IF NOT EXISTS idx_audit_actor_ts   ON audit_events(actor_id, ts);",
    "CREATE INDEX IF NOT EXISTS idx_audit_action_ts  ON audit_events(action, ts);",
    "CREATE INDEX IF NOT EXISTS idx_audit_tenant     ON audit_events(tenant_id);",
]

# V2.4 — the tenant_id column added by :mod:`tenancy.schema` lives in
# its own migration.  AuditStore calls into that migration on init so
# the column + index are present from the very first AuditStore boot.
_TENANCY_TENANT_COLUMN_SQL = (
    "ALTER TABLE audit_events ADD COLUMN tenant_id TEXT NOT NULL DEFAULT 'default';"
)
_TENANCY_INDEX_SQL = (
    "CREATE INDEX IF NOT EXISTS idx_audit_tenant ON audit_events(tenant_id);"
)


def _ensure_tenant_column(conn: sqlite3.Connection) -> None:
    """Idempotently add the tenant_id column + index to ``audit_events``.

    Mirrors :func:`tenancy.schema.run_migration` but is inlined here so
    AuditStore works on a brand-new DB before :func:`run_migration`
    has been called (the typical dev / test path).
    """
    cur = conn.execute("PRAGMA table_info(audit_events);")
    cols = {row[1] for row in cur.fetchall()}
    if "tenant_id" not in cols:
        conn.execute(_TENANCY_TENANT_COLUMN_SQL)
    conn.execute(_TENANCY_INDEX_SQL)

_REDACTED_EMAIL = "[REDACTED]"
_REDACTED_IP = ""


def _utc_from_iso(value: str) -> datetime:
    """Parse ISO-8601 string (with or without 'Z' suffix) to a naive UTC datetime.

    Used by ``query`` to convert the ``since``/``until`` parameters to
    a comparable string prefix.  Lexical comparison on the canonical
    ``YYYY-MM-DDTHH:MM:SS.mmm`` form is sufficient.
    """
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        # Fallback — best effort; prefix match still works for YYYY-MM-DD
        return datetime.min
    if dt.tzinfo is not None:
        dt = dt.astimezone(tz=None).replace(tzinfo=None)
    return dt


class AuditStore:
    """Append-only audit store backed by SQLite (WAL-mode).

    Thread-safe via an internal :class:`threading.RLock`.  Connections
    are opened per-call so a single store can be shared across the
    FastAPI process and tests without long-lived file descriptors
    leaking across threads.
    """

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._db_path = Path(db_path) if db_path is not None else _DEFAULT_DB_PATH
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._initialise_schema()

    # -- lifecycle ---------------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _initialise_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(_SCHEMA_SQL)
            # V2.4 — ensure tenant_id column exists before index creation.
            _ensure_tenant_column(conn)
            for stmt in _INDEXES_SQL:
                conn.execute(stmt)

    # -- writes ------------------------------------------------------------

    def record(self, event: AuditEvent, *, tenant_id: str | None = None) -> None:
        """Persist one audit event.  Inserts are idempotent on ``id``.

        V2.4: ``tenant_id`` is stamped onto the row (defaults to
        ``'default'`` for backward compat).  When the caller supplies a
        tenant_id that doesn't match ``event.tenant_id`` we raise
        :class:`PermissionError` to surface accidental cross-tenant
        writes early.
        """
        from ..tenancy import DEFAULT_TENANT_ID
        from ..tenancy.rls import apply_tenant_to_dict

        effective = tenant_id or getattr(event, "tenant_id", None) or DEFAULT_TENANT_ID
        row = apply_tenant_to_dict(event.to_row(), effective)
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO audit_events (
                    id, ts, tenant_id, actor_id, actor_email, action,
                    target_type, target_id, project_id,
                    payload, ip_address, user_agent
                ) VALUES (
                    :id, :ts, :tenant_id, :actor_id, :actor_email, :action,
                    :target_type, :target_id, :project_id,
                    :payload, :ip_address, :user_agent
                )
                """,
                row,
            )

    def record_many(
        self,
        events: Iterable[AuditEvent],
        *,
        tenant_id: str | None = None,
    ) -> None:
        """Bulk record — used by tests + replay paths.

        V2.4: stamps ``tenant_id`` onto every row (defaults to
        ``'default'``).  When an event already carries a tenant_id that
        doesn't match the supplied value, the batch is rejected with
        :class:`PermissionError`.
        """
        from ..tenancy import DEFAULT_TENANT_ID
        from ..tenancy.rls import apply_tenant_to_dict

        effective = tenant_id or DEFAULT_TENANT_ID
        rows = [apply_tenant_to_dict(e.to_row(), effective) for e in events]
        with self._lock, self._connect() as conn:
            conn.executemany(
                """
                INSERT OR IGNORE INTO audit_events (
                    id, ts, tenant_id, actor_id, actor_email, action,
                    target_type, target_id, project_id,
                    payload, ip_address, user_agent
                ) VALUES (
                    :id, :ts, :tenant_id, :actor_id, :actor_email, :action,
                    :target_type, :target_id, :project_id,
                    :payload, :ip_address, :user_agent
                )
                """,
                rows,
            )

    # -- reads -------------------------------------------------------------

    def query(
        self,
        project_id: str,
        since: datetime,
        until: datetime,
        actor_id: str | None = None,
        action: AuditAction | None = None,
        *,
        tenant_id: str | None = None,
    ) -> list[AuditEvent]:
        """Filter events by project + date range; optionally by actor/action.

        All four filters are AND-ed together.  ``since`` and ``until``
        are inclusive lower / exclusive upper bounds against the ``ts``
        column (lexical comparison on the ISO-8601 string is correct
        for any same-form timestamps).

        V2.4: ``tenant_id`` is appended as a final ``AND tenant_id = ?``
        predicate.  Pass ``None`` to read from the ``'default'`` tenant
        (the V2.1–V2.3 behaviour) so legacy callers keep working.
        """
        from ..tenancy import DEFAULT_TENANT_ID
        from ..tenancy.rls import with_tenant_filter

        clauses = [
            "project_id = ?",
            "ts >= ?",
            "ts < ?",
        ]
        params: list[Any] = [
            project_id,
            since.strftime("%Y-%m-%dT%H:%M:%S.") + "000",
            until.strftime("%Y-%m-%dT%H:%M:%S.") + "000",
        ]
        if actor_id is not None:
            clauses.append("actor_id = ?")
            params.append(actor_id)
        if action is not None:
            clauses.append("action = ?")
            params.append(action.value)
        sql = (
            "SELECT id, ts, tenant_id, actor_id, actor_email, action, "
            "target_type, target_id, project_id, payload, ip_address, user_agent "
            "FROM audit_events WHERE " + " AND ".join(clauses) + " "
            "ORDER BY ts ASC, id ASC"
        )
        sql, params = with_tenant_filter(
            sql, tenant_id or DEFAULT_TENANT_ID, params=list(params),
        )
        with self._lock, self._connect() as conn:
            cur = conn.execute(sql, params)
            rows = cur.fetchall()
        return [AuditEvent.from_row(dict(r)) for r in rows]

    def count_for_user(
        self, user_id: str, *, tenant_id: str | None = None,
    ) -> int:
        """Total audit rows tied to ``user_id`` — used by GDPR forget.

        V2.4: when ``tenant_id`` is supplied the count is restricted to
        that tenant; ``None`` returns the V2.1–V2.3 behaviour (counts
        across the ``'default'`` tenant).
        """
        from ..tenancy import DEFAULT_TENANT_ID
        from ..tenancy.rls import with_tenant_filter

        sql, params = with_tenant_filter(
            "SELECT COUNT(*) AS n FROM audit_events WHERE actor_id = ?",
            tenant_id or DEFAULT_TENANT_ID,
            params=[user_id],
        )
        with self._lock, self._connect() as conn:
            cur = conn.execute(sql, params)
            row = cur.fetchone()
        return int(row["n"]) if row is not None else 0

    def list_for_user(
        self, user_id: str, *, tenant_id: str | None = None,
    ) -> list[AuditEvent]:
        """All audit rows tied to ``user_id`` — used by the GDPR export endpoint.

        V2.4: restricted to ``tenant_id`` when supplied.
        """
        from ..tenancy import DEFAULT_TENANT_ID
        from ..tenancy.rls import with_tenant_filter

        sql, params = with_tenant_filter(
            "SELECT id, ts, tenant_id, actor_id, actor_email, action, "
            "target_type, target_id, project_id, payload, ip_address, user_agent "
            "FROM audit_events WHERE actor_id = ? ORDER BY ts ASC, id ASC",
            tenant_id or DEFAULT_TENANT_ID,
            params=[user_id],
        )
        with self._lock, self._connect() as conn:
            cur = conn.execute(sql, params)
            rows = cur.fetchall()
        return [AuditEvent.from_row(dict(r)) for r in rows]

    # -- GDPR --------------------------------------------------------------

    def forget_user(
        self, user_id: str, *, tenant_id: str | None = None,
    ) -> int:
        """Redact PII for all events tied to ``user_id``.

        Preserves ``id`` + ``ts`` (chain integrity) and ``actor_id``
        (still useful for compliance forensics) but overwrites:

        * ``actor_email`` → ``"[REDACTED]"``
        * ``ip_address``  → ``""``

        ``payload`` may still contain user-supplied context; the
        emitter is responsible for keeping it PII-free.

        Returns the number of rows redacted.

        V2.4: ``tenant_id`` restricts the redaction to a single tenant
        when supplied.  ``None`` re-dacts the ``'default'`` tenant only
        (V2.1–V2.3 behaviour).
        """
        from ..tenancy import DEFAULT_TENANT_ID

        params: dict[str, Any] = {
            "redacted_email": _REDACTED_EMAIL,
            "redacted_ip": _REDACTED_IP,
            "user_id": user_id,
        }
        sql = (
            """
            UPDATE audit_events
               SET actor_email = :redacted_email,
                   ip_address  = :redacted_ip
             WHERE actor_id = :user_id
            """
        )
        effective = tenant_id or DEFAULT_TENANT_ID
        if effective != DEFAULT_TENANT_ID or True:
            # Always scope the redaction to a tenant to avoid leaking
            # cross-tenant.  This keeps the GDPR forget behaviour
            # consistent with query() / list_for_user().
            sql += " AND tenant_id = :tenant_id"
            params["tenant_id"] = effective
        with self._lock, self._connect() as conn:
            cur = conn.execute(sql, params)
            return cur.rowcount

    # -- maintenance -------------------------------------------------------

    def vacuum(self) -> None:
        """Reclaim disk space after large delete batches.

        SQLite's WAL can grow unbounded between checkpoints; the
        deployment.md Path H cron runs ``VACUUM`` daily.
        """
        with self._lock, self._connect() as conn:
            conn.execute("VACUUM;")

    def checkpoint(self) -> None:
        """Force a WAL checkpoint — useful before a backup or read-only copy."""
        with self._lock, self._connect() as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")


def build_default_audit_store(db_path: str | Path | None = None) -> AuditStore:
    """Factory — uses ``NOVEL_FUSION_AUDIT_DB`` env var if set, else default."""
    import os

    env_path = os.environ.get("NOVEL_FUSION_AUDIT_DB")
    chosen = db_path if db_path is not None else (env_path or _DEFAULT_DB_PATH)
    return AuditStore(db_path=chosen)


__all__ = ["AuditStore", "build_default_audit_store"]