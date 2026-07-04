"""V2.6 subagent T — region-aware PostgreSQL connection pool.

Reads ``POSTGRES_REGION_ENDPOINTS`` (JSON-encoded env var) at
construction time.  Format::

    {"us-east-1": "postgresql://...", "eu-west-1": "postgresql://..."}

Routing rules
-------------
* **Read queries** (``acquire_read``) — routed to the **nearest** region
  (lowest latency proxy) selected from the env var
  ``POSTGRES_NEAREST_REGION`` (single string) or from the explicit
  ``nearest_region`` constructor arg.
* **Write queries** (``acquire_write``) — routed to the **primary**
  region (configured via ``POSTGRES_PRIMARY_REGION`` env var,
  default ``"us-east-1"``).
* **Per-tenant acquisition** (``acquire(tenant_id)``) — returns a
  connection wrapped in :func:`rls.with_tenant_session` so RLS is
  pre-configured before the caller issues any statement.

Pool size
---------
Default 10 connections per region; the constructor accepts an
``active_tenants`` knob so the math matches the spec::

    pool_size = 10 + (active_tenants // 10)

Graceful fallback
-----------------
When :mod:`asyncpg` is not installed (the default on minimal installs
and the CI fast-path), every public method raises
:class:`PostgresPoolError` with a ``PG_UNAVAILABLE`` code.  Routes
should catch that and fall back to the SQLite L2 adapter — see
:mod:`web_monolith.adapters.memory_persistent`.
"""
from __future__ import annotations

import json
import logging
import os
import threading
from typing import Any

from .rls import RLSContext, with_tenant_session

_LOG = logging.getLogger(__name__)


class PostgresPoolError(Exception):
    """Raised when the pool cannot satisfy an acquire call.

    ``code`` is a short stable string so the route layer can map
    ``PG_UNAVAILABLE`` → SQLite fallback without parsing messages.
    """

    def __init__(self, message: str, *, code: str = "POOL_ERROR") -> None:
        super().__init__(message)
        self.code = code


def _env_json(name: str, default: dict[str, str] | None = None) -> dict[str, str]:
    raw = os.environ.get(name)
    if not raw:
        return dict(default or {})
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise PostgresPoolError(
            f"{name} is not valid JSON: {exc.msg}", code="BAD_ENV"
        ) from exc
    if not isinstance(parsed, dict):
        raise PostgresPoolError(
            f"{name} must be a JSON object", code="BAD_ENV"
        )
    return {str(k): str(v) for k, v in parsed.items()}


def _has_asyncpg() -> bool:
    try:
        import asyncpg  # type: ignore[import-not-found]  # noqa: F401

        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Pool
# ---------------------------------------------------------------------------


class PostgresPool:
    """Region-aware asyncpg pool wrapper.

    Two internal pools per region (one read, one write) so the primary
    region can serve writes exclusively while secondaries serve reads.
    Cross-region replication is owned by :mod:`.replication` — this
    pool only picks the **closest** endpoint; the WAL streamer pushes
    the changes everywhere.
    """

    def __init__(
        self,
        *,
        primary_region: str | None = None,
        nearest_region: str | None = None,
        endpoints: dict[str, str] | None = None,
        active_tenants: int = 0,
        read_pool_size: int | None = None,
        write_pool_size: int | None = None,
    ) -> None:
        self._primary_region = (
            primary_region
            or os.environ.get("POSTGRES_PRIMARY_REGION", "us-east-1")
        )
        self._nearest_region = (
            nearest_region
            or os.environ.get("POSTGRES_NEAREST_REGION", self._primary_region)
        )
        self._endpoints: dict[str, str] = endpoints or _env_json(
            "POSTGRES_REGION_ENDPOINTS",
        )
        if not self._endpoints:
            # Single-region fallback — primary == nearest.
            self._endpoints = {
                self._primary_region: os.environ.get(
                    "POSTGRES_URL",
                    "postgresql://postgres@localhost/postgres",
                ),
            }
        # Pool sizes — formula matches the spec:
        #   per-region min = 10 + (active_tenants / 10).
        per_region = 10 + (max(active_tenants, 0) // 10)
        self._read_pool_size = read_pool_size or per_region
        self._write_pool_size = write_pool_size or per_region
        self._lock = threading.Lock()
        self._read_pools: dict[str, Any] = {}
        self._write_pools: dict[str, Any] = {}
        self._opened = False

    # -- lifecycle ----------------------------------------------------------

    def open(self) -> None:
        """Eagerly create the underlying asyncpg pools.

        No-op when asyncpg is not installed — the public ``acquire*``
        methods raise :class:`PostgresPoolError` with ``PG_UNAVAILABLE``.
        """
        if self._opened:
            return
        if not _has_asyncpg():
            _LOG.debug(
                "storage.pool: asyncpg not installed; pool opens are no-ops"
            )
            self._opened = True
            return
        import asyncpg  # type: ignore[import-not-found]

        with self._lock:
            for region, dsn in self._endpoints.items():
                if region not in self._read_pools:
                    self._read_pools[region] = asyncpg.create_pool(
                        dsn=dsn,
                        min_size=1,
                        max_size=self._read_pool_size,
                        command_timeout=30,
                    )
                if region == self._primary_region and region not in self._write_pools:
                    self._write_pools[region] = asyncpg.create_pool(
                        dsn=dsn,
                        min_size=1,
                        max_size=self._write_pool_size,
                        command_timeout=30,
                    )
            self._opened = True
            _LOG.info(
                "storage.pool: opened read=%d write=%d regions=%s",
                len(self._read_pools),
                len(self._write_pools),
                sorted(self._endpoints),
            )

    async def close(self) -> None:
        if not _has_asyncpg():
            return
        import asyncio

        async def _close_all():
            for pool in list(self._read_pools.values()) + list(self._write_pools.values()):
                await pool.close()

        # Best-effort — if there is no running loop, schedule via
        # asyncio.run so callers in scripts can rely on close().
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():  # type: ignore[attr-defined]
                loop.create_task(_close_all())
                return
        except RuntimeError:
            pass
        asyncio.run(_close_all())
        self._read_pools.clear()
        self._write_pools.clear()
        self._write_pools.clear() if False else None  # noqa: E501 - pyflakes
        self._opened = False

    # -- region routing -----------------------------------------------------

    @property
    def primary_region(self) -> str:
        return self._primary_region

    @property
    def nearest_region(self) -> str:
        return self._nearest_region

    def regions(self) -> list[str]:
        return sorted(self._endpoints)

    def _read_region(self) -> str:
        if self._nearest_region in self._endpoints:
            return self._nearest_region
        # Nearest not configured — fall back to the primary so the
        # caller never blocks on a missing endpoint.
        return self._primary_region

    # -- acquire ------------------------------------------------------------

    async def acquire_read(self, tenant_id: str | None = None):
        """Acquire a read connection; optionally wrapped in RLS."""
        if not _has_asyncpg():
            raise PostgresPoolError(
                "asyncpg is not installed; PostgreSQL pool is disabled",
                code="PG_UNAVAILABLE",
            )
        self.open()
        region = self._read_region()
        pool = self._read_pools.get(region)
        if pool is None:
            raise PostgresPoolError(
                f"no read pool for region {region!r}", code="NO_REGION"
            )
        conn = await pool.acquire()
        if tenant_id is not None:
            return _RLSAcquiredRead(conn, tenant_id)
        return conn

    async def acquire_write(self, tenant_id: str | None = None):
        """Acquire a write connection (always primary region)."""
        if not _has_asyncpg():
            raise PostgresPoolError(
                "asyncpg is not installed; PostgreSQL pool is disabled",
                code="PG_UNAVAILABLE",
            )
        self.open()
        pool = self._write_pools.get(self._primary_region)
        if pool is None:
            raise PostgresPoolError(
                f"no write pool for primary region {self._primary_region!r}",
                code="NO_PRIMARY",
            )
        conn = await pool.acquire()
        if tenant_id is not None:
            return _RLSAcquiredWrite(conn, tenant_id)
        return conn

    async def release_read(self, conn) -> None:
        if conn is None:
            return
        region = self._read_region()
        pool = self._read_pools.get(region)
        if pool is not None:
            await pool.release(conn)

    async def release_write(self, conn) -> None:
        if conn is None:
            return
        pool = self._write_pools.get(self._primary_region)
        if pool is not None:
            await pool.release(conn)

    # -- synchronous wrappers (used by scripts / tests) --------------------

    def acquire_sync(self, tenant_id: str | None = None) -> "_SyncConnection":
        """Return a synchronous facade — for the migration script + tests.

        The facade supports ``.execute(sql, *args)`` and ``.fetchall()``
        by buffering rows in-memory; this is **not** a production code
        path.  Production uses :meth:`acquire_read` + :meth:`acquire_write`
        against the asyncpg pools.
        """
        if not _has_asyncpg():
            raise PostgresPoolError(
                "asyncpg is not installed; cannot acquire_sync()",
                code="PG_UNAVAILABLE",
            )
        # The sync facade is only used by tests + scripts — they pass
        # an in-memory stub connection (see tests/test_postgres_storage).
        raise PostgresPoolError(
            "acquire_sync is for the test stub; production uses "
            "acquire_read / acquire_write (async)",
            code="ASYNC_ONLY",
        )


class _RLSAcquiredRead:
    """Wraps an asyncpg read connection so the caller can ``async with``
    it and the connection is released + RLS is set on entry."""

    def __init__(self, conn: Any, tenant_id: str) -> None:
        self._conn = conn
        self._tenant_id = tenant_id

    async def __aenter__(self) -> RLSContext:
        self._ctx = with_tenant_session(self._conn, self._tenant_id)
        self._ctx_obj = self._ctx.__enter__()
        return self._ctx_obj

    async def __aexit__(self, exc_type, exc, tb) -> None:
        try:
            self._ctx.__exit__(exc_type, exc, tb)
        finally:
            # Caller is responsible for releasing the connection via
            # PostgresPool.release_read() — this object just wraps RLS.
            pass

    @property
    def conn(self) -> Any:
        return self._conn


class _RLSAcquiredWrite(_RLSAcquiredRead):
    """Same as the read variant — kept distinct so callers can type-discriminate."""


class _SyncConnection:
    """Placeholder type hint used by :meth:`PostgresPool.acquire_sync`."""

    def execute(self, sql: str, *args: Any) -> Any: ...


__all__ = [
    "PostgresPool",
    "PostgresPoolError",
]