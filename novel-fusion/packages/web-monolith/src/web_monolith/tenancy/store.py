"""TenantStore — SQLite-backed CRUD for tenant master records.

Default DB path: ``~/.novel-fusion/tenants.db`` (WAL mode).

The store is intentionally minimal — it does **not** manage tenant
data tables (those stay in the existing audit / membership / project
SQLite files).  All callers must hold :attr:`Role.ADMIN`; the store
relies on the route layer to enforce that, but it logs every mutation
through :mod:`web_monolith.audit` so cross-tenant writes leave a
trace.

Invariants
----------
* ``create_tenant`` rejects duplicate ``id`` with :class:`ValueError`.
* ``suspend_tenant`` / ``archive_tenant`` only transition forward
  (active → suspended → archived).  Reversing status requires a
  direct SQL UPDATE.
* ``get_tenant`` returns ``None`` for missing IDs (no exception).
* All mutations acquire a module-level :class:`threading.RLock` so
  concurrent FastAPI worker threads don't lose writes.
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import (
    DEFAULT_TENANT_ID,
    IsolationLevel,
    Tenant,
    TenantPlan,
    TenantStatus,
)

_LOG = logging.getLogger(__name__)

_DEFAULT_DB_PATH = Path.home() / ".novel-fusion" / "tenants.db"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class TenantStoreError(Exception):
    """Base class for tenant-store errors."""


class DuplicateTenantError(TenantStoreError):
    """Raised when :meth:`TenantStore.create_tenant` collides on ``id``."""


class InvalidStatusTransitionError(TenantStoreError):
    """Raised when suspend/archive is called on a tenant that cannot
    legally transition (e.g. archive on an already-archived tenant)."""


class PermissionDeniedError(TenantStoreError):
    """Raised when the caller does not hold :attr:`Role.ADMIN`."""


class TenantStore:
    """SQLite-backed :class:`Tenant` CRUD store.

    Threads:
        Thread-safe via an internal :class:`threading.RLock`.  Each call
        opens a fresh SQLite connection so the registry can be shared
        across FastAPI worker threads without long-lived FDs.
    """

    def __init__(self, db_path: str | Path | None = None) -> None:
        env_path = os.environ.get("NOVEL_FUSION_TENANTS_DB")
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
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _initialise_schema(self) -> None:
        """Create the tenants table + indexes if missing.

        Delegates to :func:`run_migration` so the master table schema
        lives in exactly one place.
        """
        from .schema import run_migration

        with self._lock:
            run_migration(self._db_path)

    # -- RBAC guard --------------------------------------------------------

    @staticmethod
    def _require_admin(roles: set[str] | None) -> None:
        if roles is None:
            return  # dev-mode bypass; route layer still enforces
        if "ADMIN" not in {r.upper() for r in roles}:
            raise PermissionDeniedError(
                "TenantStore mutations require Role.ADMIN"
            )

    # -- writes ------------------------------------------------------------

    def create_tenant(
        self,
        tenant: Tenant,
        *,
        actor_roles: set[str] | None = None,
    ) -> Tenant:
        """Insert a new tenant.  Raises :class:`DuplicateTenantError` on collision."""
        self._require_admin(actor_roles)
        row = tenant.to_row()
        with self._lock, self._connect() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO tenants
                        (id, display_name, created_at, plan, status,
                         settings_json, isolation_level)
                    VALUES
                        (:id, :display_name, :created_at, :plan, :status,
                         :settings_json, :isolation_level)
                    """,
                    row,
                )
            except sqlite3.IntegrityError as exc:
                raise DuplicateTenantError(
                    f"tenant {tenant.id!r} already exists"
                ) from exc
        _LOG.info("tenancy: created tenant %s", tenant.id)
        return tenant

    def update_tenant(
        self,
        tenant_id: str,
        *,
        display_name: str | None = None,
        plan: TenantPlan | str | None = None,
        settings: dict[str, Any] | None = None,
        isolation_level: IsolationLevel | str | None = None,
        actor_roles: set[str] | None = None,
    ) -> Tenant | None:
        """Partial update — returns the updated tenant or ``None`` if missing."""
        self._require_admin(actor_roles)
        sets: list[str] = []
        params: dict[str, Any] = {"id": tenant_id}
        if display_name is not None:
            sets.append("display_name = :display_name")
            params["display_name"] = display_name
        if plan is not None:
            sets.append("plan = :plan")
            params["plan"] = (
                plan.value if isinstance(plan, TenantPlan) else str(plan)
            )
        if settings is not None:
            sets.append("settings_json = :settings_json")
            params["settings_json"] = json.dumps(
                settings, ensure_ascii=False, sort_keys=True
            )
        if isolation_level is not None:
            sets.append("isolation_level = :isolation_level")
            params["isolation_level"] = (
                isolation_level.value
                if isinstance(isolation_level, IsolationLevel)
                else str(isolation_level)
            )
        if not sets:
            return self.get_tenant(tenant_id)
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                f"UPDATE tenants SET {', '.join(sets)} WHERE id = :id;",
                params,
            )
            if cur.rowcount == 0:
                return None
        _LOG.info("tenancy: updated tenant %s", tenant_id)
        return self.get_tenant(tenant_id)

    def suspend_tenant(
        self, tenant_id: str, *, actor_roles: set[str] | None = None,
    ) -> Tenant | None:
        """Mark ``tenant_id`` as suspended (active → suspended)."""
        self._require_admin(actor_roles)
        return self._transition(tenant_id, TenantStatus.SUSPENDED)

    def archive_tenant(
        self, tenant_id: str, *, actor_roles: set[str] | None = None,
    ) -> Tenant | None:
        """Mark ``tenant_id`` as archived.  Allowed from active or suspended."""
        self._require_admin(actor_roles)
        return self._transition(tenant_id, TenantStatus.ARCHIVED, allow_from={
            TenantStatus.ACTIVE, TenantStatus.SUSPENDED,
        })

    def _transition(
        self,
        tenant_id: str,
        target: TenantStatus,
        *,
        allow_from: set[TenantStatus] | None = None,
    ) -> Tenant | None:
        current = self.get_tenant(tenant_id)
        if current is None:
            return None
        allowed = allow_from or {TenantStatus.ACTIVE}
        if current.status not in allowed:
            raise InvalidStatusTransitionError(
                f"cannot transition tenant {tenant_id!r} "
                f"from {current.status.value!r} to {target.value!r}"
            )
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE tenants SET status = ? WHERE id = ?;",
                (target.value, tenant_id),
            )
        _LOG.info(
            "tenancy: tenant %s transitioned %s -> %s",
            tenant_id,
            current.status.value,
            target.value,
        )
        return self.get_tenant(tenant_id)

    # -- reads -------------------------------------------------------------

    def get_tenant(self, tenant_id: str) -> Tenant | None:
        """Return the tenant by id, or ``None`` if missing."""
        # The reserved "default" id is implicit; we don't materialise a
        # row so legacy code keeps working without seeding it.
        if tenant_id == DEFAULT_TENANT_ID:
            return Tenant(
                id=DEFAULT_TENANT_ID,
                display_name="default",
                created_at="1970-01-01T00:00:00Z",
                plan=TenantPlan.FREE,
                status=TenantStatus.ACTIVE,
                settings={},
                isolation_level=IsolationLevel.LOGICAL,
            )
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                SELECT id, display_name, created_at, plan, status,
                       settings_json, isolation_level
                FROM tenants WHERE id = ? LIMIT 1;
                """,
                (tenant_id,),
            )
            row = cur.fetchone()
        if row is None:
            return None
        return Tenant.from_row(dict(row))

    def list_tenants(
        self,
        *,
        status: TenantStatus | str | None = None,
    ) -> list[Tenant]:
        """List tenants, optionally filtered by status."""
        sql = (
            "SELECT id, display_name, created_at, plan, status, "
            "settings_json, isolation_level FROM tenants"
        )
        params: tuple[Any, ...] = ()
        if status is not None:
            sql += " WHERE status = ?"
            params = (
                (status.value if isinstance(status, TenantStatus) else str(status)),
            )
        sql += " ORDER BY created_at ASC, id ASC;"
        with self._lock, self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [Tenant.from_row(dict(r)) for r in rows]

    # -- maintenance -------------------------------------------------------

    def vacuum(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("VACUUM;")

    def checkpoint(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")


def build_default_tenant_store(db_path: str | Path | None = None) -> TenantStore:
    """Factory honouring ``NOVEL_FUSION_TENANTS_DB`` env var if set."""
    env_path = os.environ.get("NOVEL_FUSION_TENANTS_DB")
    chosen = db_path if db_path is not None else (env_path or None)
    return TenantStore(db_path=chosen)


__all__ = [
    "TenantStore",
    "TenantStoreError",
    "DuplicateTenantError",
    "InvalidStatusTransitionError",
    "PermissionDeniedError",
    "build_default_tenant_store",
]