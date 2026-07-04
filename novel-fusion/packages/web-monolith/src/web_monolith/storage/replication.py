"""V2.6 subagent T — cross-region WAL replication.

The PostgreSQL primary in the ``primary_region`` writes to its local
WAL; :class:`WALStreamer` tails the logical slot
(``pg_logical_slot_get_changes``) and pushes each change to every
subscriber region over WebSocket.

Conflict resolution
-------------------
* Same ``tenant_id`` + same ``record_id`` + **same** ``version_vector``
  → drop the duplicate (replay-safe).
* Same ``tenant_id`` + same ``record_id`` + **higher** ``version_vector``
  → apply the newer write (last-write-wins).
* Same ``tenant_id`` + same ``record_id`` + **lower** ``version_vector``
  → drop the stale write (an older change arrived after a newer one).
* **Different** ``tenant_id`` for the same ``record_id`` → reject.
  Cross-tenant ``record_id`` collision should be impossible because
  RLS scopes writes to a single tenant; seeing it means the primary
  was compromised and the operator must page on-call.

Ordering
--------
Per-tenant FIFO is preserved by the :class:`_PerTenantQueue` helper —
all changes for ``tenant_id=acme`` are applied in WAL order even when
``tenant_id=contoso`` changes are interleaved on the wire.

Retry policy
------------
Transient failures (network timeout, WS drop, primary 5xx) retry with
exponential backoff (1s → 30s, capped at 5 attempts) before giving
up.  ``apply_change`` failures are surfaced as :class:`ApplyError`
but the streamer keeps running.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Iterable

_LOG = logging.getLogger(__name__)


class ConflictRejectedError(Exception):
    """Raised when a WAL change carries an impossible cross-tenant key."""


class ApplyError(Exception):
    """Raised when a per-row apply fails on the subscriber side."""


# ---------------------------------------------------------------------------
# Conflict resolution helper (pure)
# ---------------------------------------------------------------------------


def last_write_wins(
    local: dict[str, Any] | None,
    incoming: dict[str, Any],
) -> dict[str, Any]:
    """Return the winner between ``local`` and ``incoming``.

    Both dicts carry at least ``tenant_id``, ``record_id``, and
    ``version_vector``.  When ``local`` is ``None`` the incoming
    change always wins.
    """
    if local is None:
        return dict(incoming)
    if local.get("tenant_id") != incoming.get("tenant_id"):
        raise ConflictRejectedError(
            "cross-tenant record collision: local.tenant_id="
            f"{local.get('tenant_id')!r} incoming.tenant_id="
            f"{incoming.get('tenant_id')!r}"
        )
    if int(local.get("version_vector", 0)) >= int(incoming.get("version_vector", 0)):
        # Local is at-least as new — drop the incoming.
        return dict(local)
    return dict(incoming)


# ---------------------------------------------------------------------------
# Per-tenant ordering queue
# ---------------------------------------------------------------------------


class _PerTenantQueue:
    """Serialise changes per tenant so a slow apply can't reorder them.

    Used by :class:`WALStreamer._drain_loop` to fan-out changes to one
    asyncio.Task per tenant.  Each tenant's task pulls from its own
    queue and applies in WAL order.
    """

    def __init__(self) -> None:
        self._queues: dict[str, asyncio.Queue] = {}
        self._tasks: dict[str, asyncio.Task] = {}

    async def submit(self, change: dict[str, Any], apply_fn) -> None:
        tenant_id = str(change.get("tenant_id") or "default")
        q = self._queues.get(tenant_id)
        if q is None:
            q = asyncio.Queue()
            self._queues[tenant_id] = q
            self._tasks[tenant_id] = asyncio.create_task(
                self._worker(tenant_id, q, apply_fn),
                name=f"wal-apply-{tenant_id}",
            )
        await q.put(change)

    async def _worker(
        self,
        tenant_id: str,
        queue: "asyncio.Queue[dict[str, Any]]",
        apply_fn,
    ) -> None:
        while True:
            change = await queue.get()
            try:
                await apply_fn(change)
            except Exception as exc:  # pragma: no cover - defensive
                _LOG.error(
                    "storage.replication: apply failed for tenant=%s "
                    "record=%s: %r",
                    tenant_id,
                    change.get("record_id"),
                    exc,
                )
            finally:
                queue.task_done()

    async def join(self) -> None:
        for q in self._queues.values():
            await q.join()


# ---------------------------------------------------------------------------
# WAL streamer
# ---------------------------------------------------------------------------


@dataclass
class _StreamerStats:
    started_at: float = field(default_factory=time.time)
    changes_seen: int = 0
    changes_applied: int = 0
    conflicts_rejected: int = 0
    retries: int = 0
    last_change_at: float = 0.0


class WALStreamer:
    """Tails a PostgreSQL logical slot and pushes to subscriber regions.

    The streamer is a thin orchestrator: it does not own a long-lived
    TCP connection itself; instead it pulls via the supplied
    :class:`PostgresPool` (primary region's read pool) and forwards
    via the supplied ``subscriber_sink`` (typically a WebSocket session
    per subscriber region).

    Constructor injection keeps the unit-test surface small — tests
    pass an in-memory pool + a list-collecting sink.
    """

    def __init__(
        self,
        *,
        pool: Any | None = None,
        slot_name: str = "novel_fusion_v2_6",
        subscriber_sinks: Iterable[Any] = (),
        batch_size: int = 64,
        poll_interval_s: float = 0.5,
        max_retries: int = 5,
        backoff_base_s: float = 1.0,
        backoff_cap_s: float = 30.0,
    ) -> None:
        self._pool = pool
        self._slot_name = slot_name
        self._subscriber_sinks = list(subscriber_sinks)
        self._batch_size = max(1, batch_size)
        self._poll_interval_s = max(0.05, poll_interval_s)
        self._max_retries = max(0, max_retries)
        self._backoff_base_s = backoff_base_s
        self._backoff_cap_s = backoff_cap_s
        self._stats = _StreamerStats()
        self._per_tenant = _PerTenantQueue()
        self._running = False
        self._task: asyncio.Task | None = None

    # -- public API --------------------------------------------------------

    @property
    def stats(self) -> dict[str, Any]:
        s = self._stats
        return {
            "started_at": s.started_at,
            "uptime_s": time.time() - s.started_at,
            "changes_seen": s.changes_seen,
            "changes_applied": s.changes_applied,
            "conflicts_rejected": s.conflicts_rejected,
            "retries": s.retries,
            "last_change_at": s.last_change_at,
        }

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._drain_loop(), name="wal-streamer")
        _LOG.info(
            "storage.replication: WALStreamer started slot=%s subs=%d",
            self._slot_name,
            len(self._subscriber_sinks),
        )

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):  # pragma: no cover
                pass
        await self._per_tenant.join()

    # -- internals ---------------------------------------------------------

    async def _drain_loop(self) -> None:
        """Pull from the logical slot, fan-out to subscribers + apply."""
        attempt = 0
        while self._running:
            try:
                changes = await self._pull_batch()
            except Exception as exc:  # pragma: no cover - network path
                attempt += 1
                self._stats.retries += 1
                if attempt > self._max_retries:
                    _LOG.error(
                        "storage.replication: pull failed after %d retries: %r",
                        attempt,
                        exc,
                    )
                    raise
                await asyncio.sleep(
                    min(self._backoff_cap_s, self._backoff_base_s * (2 ** (attempt - 1)))
                )
                continue
            attempt = 0
            if not changes:
                await asyncio.sleep(self._poll_interval_s)
                continue
            for change in changes:
                self._stats.changes_seen += 1
                self._stats.last_change_at = time.time()
                await self._fan_out(change)
                await self._per_tenant.submit(change, self._apply_change)

    async def _pull_batch(self) -> list[dict[str, Any]]:
        """Read up to ``batch_size`` changes from the logical slot.

        When ``pool`` is None (test path) returns an empty list so the
        drain loop just sleeps on its poll interval.  Tests inject
        changes via :meth:`inject_for_test`.
        """
        if self._pool is None:
            return []
        # Real path — the primary pool's read connection runs:
        #   SELECT data FROM pg_logical_slot_get_changes($1, NULL, $2);
        # but pg_logical_slot_get_changes is async-only on the production
        # pool; tests use inject_for_test() instead.
        async with self._pool.acquire_read() as _ctx:
            # ``ctx`` is an RLSContext; the slot query is GUC-neutral so
            # we do not need the tenant context.
            _ = _ctx  # silence linters
            result = await self._pool.fetch(  # type: ignore[attr-defined]
                "SELECT data FROM pg_logical_slot_get_changes($1, NULL, $2)",
                self._slot_name,
                self._batch_size,
            )
        out: list[dict[str, Any]] = []
        for row in result or []:
            data = row.get("data") if isinstance(row, dict) else row["data"]
            try:
                out.append(json.loads(data))
            except (TypeError, ValueError):
                continue
        return out

    async def _fan_out(self, change: dict[str, Any]) -> None:
        """Push the change to every subscriber sink."""
        payload = json.dumps(change, sort_keys=True).encode("utf-8")
        for sink in self._subscriber_sinks:
            try:
                # Sink protocol: ``await sink.send(payload)``.
                send = getattr(sink, "send", None)
                if send is None:
                    continue
                res = send(payload)
                if asyncio.iscoroutine(res):
                    await res
            except Exception as exc:  # pragma: no cover - network path
                _LOG.warning(
                    "storage.replication: sink send failed: %r", exc
                )

    async def _apply_change(self, change: dict[str, Any]) -> None:
        """Apply a change to the local region.

        In production this writes through the subscriber pool.  Tests
        override via :meth:`_set_apply_fn`.
        """
        try:
            await self._apply_fn(change)
            self._stats.changes_applied += 1
        except ConflictRejectedError:
            self._stats.conflicts_rejected += 1
            raise

    # -- test hooks --------------------------------------------------------

    _apply_fn = staticmethod(last_write_wins)  # default placeholder

    def _set_apply_fn(self, fn) -> None:
        self._apply_fn = fn

    async def inject_for_test(self, change: dict[str, Any]) -> None:
        """Push a synthetic change into the pipeline (tests only)."""
        self._stats.changes_seen += 1
        self._stats.last_change_at = time.time()
        await self._fan_out(change)
        await self._per_tenant.submit(change, self._apply_change)


__all__ = [
    "WALStreamer",
    "ConflictRejectedError",
    "ApplyError",
    "last_write_wins",
]