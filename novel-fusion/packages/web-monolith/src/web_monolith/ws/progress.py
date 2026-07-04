"""WebSocket progress endpoint — Phase 4 W4.

Path:
    /ws/projects/{project_id}/chapters/{chapter_id}/progress

Wire protocol:
    1. Client opens WS — server sends ``{"type": "ready", "ts": "..."}`` .
    2. Server fans out :class:`ProgressEvent` JSON dicts as chapters
       flow through the L3 orchestrator.
    3. Client may send ``{"type": "ping"}`` — server replies
       ``{"type": "pong", "ts": "..."}`` .
    4. Server sends ``{"type": "eos", "reason": "..."}`` before closing.

Subscribing to a project_id="*" / chapter_id="*" wildcard is allowed
(e.g. for an AdminDashboard view).  The :class:`EventBus` is process-local
(per FastAPI app instance) — for multi-worker uvicorn deployments,
swap to Redis pub/sub; see ADR-0022 §6.1 R1.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import APIRouter, Header, HTTPException, Response, WebSocket, WebSocketDisconnect

from ..observability import (
    check_metrics_token,
    get_metrics_registry,
    is_metrics_enabled,
    record_delivery_latency,
    record_ws_delivery,
    record_ws_emit,
    set_queue_depth,
)
from . import ProgressEvent, build_progress_event

_log = logging.getLogger(__name__)

router = APIRouter(tags=["ws"])


class EventBus:
    """Process-local pub/sub for :class:`ProgressEvent`.

    Each WS connection owns one :class:`asyncio.Queue`; the bus pushes
    events whose ``project_id`` / ``chapter_id`` match the subscription
    (exact match OR the connection subscribed to wildcard ``"*"``).

    Concurrency: subscription dict is guarded by an asyncio.Lock; queue
    writes are non-blocking (the asyncio.Queue is unbounded by default
    so a slow consumer cannot back-pressure the producer — see ADR-0022
    §6.1 for the trade-off and the documented 100ms latency target).
    """

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._subs: dict[tuple[str, str], set[asyncio.Queue[ProgressEvent]]] = {}

    async def subscribe(
        self, project_id: str, chapter_id: str,
    ) -> asyncio.Queue[ProgressEvent]:
        q: asyncio.Queue[ProgressEvent] = asyncio.Queue()
        async with self._lock:
            self._subs.setdefault((project_id, chapter_id), set()).add(q)
        return q

    async def unsubscribe(
        self, project_id: str, chapter_id: str, q: asyncio.Queue[ProgressEvent],
    ) -> None:
        async with self._lock:
            bucket = self._subs.get((project_id, chapter_id))
            if bucket is not None:
                bucket.discard(q)
                if not bucket:
                    self._subs.pop((project_id, chapter_id), None)

    async def publish(self, event: ProgressEvent) -> int:
        """Broadcast to all matching subscribers.

        Returns the number of queues the event was pushed onto.
        """
        delivered = 0
        # Build the candidate list under the lock, then push outside it
        # so a slow consumer can't stall other subscribers' delivery.
        async with self._lock:
            targets: list[asyncio.Queue[ProgressEvent]] = []
            for (proj, chap), queues in self._subs.items():
                if self._matches(proj, chap, event.project_id, event.chapter_id):
                    targets.extend(queues)
        # Capture the publish timestamp so per-delivery latency histograms
        # can record the publish->recv gap (V1.9 ADR-0026 §3.1).
        emit_ts = event.ts
        for q in targets:
            await q.put(event)
            delivered += 1
            record_ws_delivery(event.kind, target="in-memory")
        # Side-channel: total emit count (one per publish() call, not per
        # delivery).  Distinct from ws_events_delivered_total which fans
        # out per target queue.
        record_ws_emit(event.kind)
        # Single-sample latency observation — publishing latency when at
        # least one subscriber was reached.  Tests assert the histogram
        # at least one observation; production sees one per emit.
        if delivered > 0 and isinstance(emit_ts, str) and emit_ts:
            # Wall-clock seconds since the event was built — best-effort
            # proxy for delivery latency when we don't have a recv ack.
            try:
                from datetime import datetime
                built_at = datetime.fromisoformat(emit_ts)
                now = datetime.now(built_at.tzinfo)
                record_delivery_latency(max(0.0, (now - built_at).total_seconds()))
            except (TypeError, ValueError):
                pass
        return delivered

    @staticmethod
    def _matches(
        sub_proj: str, sub_chap: str,
        ev_proj: str, ev_chap: str,
    ) -> bool:
        proj_ok = sub_proj == "*" or sub_proj == ev_proj
        chap_ok = sub_chap == "*" or sub_chap == ev_chap
        return proj_ok and chap_ok

    def stats(self) -> dict[str, int]:
        """Snapshot for /healthz / debug."""
        return {
            "subscriptions": sum(len(s) for s in self._subs.values()),
            "topics": len(self._subs),
        }


# Module-level singleton — created on import, replaced per-app via
# ``set_event_bus`` so tests can inject a fresh bus.
#
# V1.7 WS workstream (ADR-0022 §6.1 R1 mitigation): if the operator sets
# ``REDIS_URL`` in the environment we wire up a :class:`RedisEventBus`
# at process start so multi-worker uvicorn deployments fan out correctly.
# Otherwise we keep the in-memory :class:`EventBus` (zero deps, 100% local).
_BUS: EventBus = EventBus()
_REDIS_BUS = None  # populated when REDIS_URL is set; used by close()
_REDIS_DISPATCH_TASK: asyncio.Task[None] | None = None


def _build_default_bus() -> EventBus:
    """Return the right default bus based on env.

    Honors ``set_event_bus`` overrides — if a test injected one, keep it.
    Only invoked when the module-level ``_BUS`` is still the original
    in-memory singleton.
    """
    redis_url = os.environ.get("REDIS_URL", "").strip()
    if not redis_url:
        return EventBus()

    # Lazy import so the redis dep stays optional for in-memory users.
    try:
        from .redis_bus import RedisEventBus
    except Exception as exc:  # pragma: no cover — depends on install
        _log.error("REDIS_URL set but redis import failed: %s — falling back", exc)
        return EventBus()

    _log.info("WS EventBus starting in redis mode (REDIS_URL=%s)",
              _redact(redis_url))
    try:
        bus = RedisEventBus(redis_url)
        # Ping synchronously would block; do it lazily via the listener.
        return bus
    except Exception as exc:  # pragma: no cover
        _log.error("REDIS_URL set but RedisEventBus init failed: %s — "
                   "falling back to in-memory", exc)
        return EventBus()


def _redact(url: str) -> str:
    if "@" not in url:
        return url
    scheme, rest = url.split("://", 1)
    _, host = rest.split("@", 1)
    return f"{scheme}://{host}"


def is_redis_mode() -> bool:
    """True when the active bus is a :class:`RedisEventBus`."""
    return _BUS.__class__.__name__ == "RedisEventBus"


def get_event_bus() -> EventBus:
    """Return the process-local :class:`EventBus` (or Redis adapter)."""
    return _BUS


def set_event_bus(bus: EventBus) -> None:
    """Replace the global bus (test fixture helper)."""
    global _BUS, _REDIS_BUS
    # If we previously held a Redis bus, close it before swapping.
    if _REDIS_BUS is not None and _REDIS_BUS is not _BUS:
        # Best effort; close() is async, so we fire-and-forget if a loop
        # is running, else drop the reference and let GC do its job.
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(_REDIS_BUS.close())
        except RuntimeError:
            pass
    _BUS = bus
    if bus.__class__.__name__ == "RedisEventBus":
        _REDIS_BUS = bus


async def init_event_bus() -> EventBus:
    """Async initializer — prefer calling this from the FastAPI lifespan.

    Performs a ``PING`` against Redis when ``REDIS_URL`` is set so a
    misconfigured deployment fails at boot, not on first WS connect.
    Returns the active bus so it can be assigned to the global from the
    lifespan.
    """
    global _BUS, _REDIS_BUS
    # Respect test-injected overrides — do nothing.
    if type(_BUS) is not EventBus:
        return _BUS

    redis_url = os.environ.get("REDIS_URL", "").strip()
    if not redis_url:
        return _BUS

    try:
        from .redis_bus import RedisEventBus
    except Exception as exc:  # pragma: no cover
        _log.error("REDIS_URL set but redis import failed: %s — "
                   "falling back to in-memory", exc)
        return _BUS

    try:
        bus = RedisEventBus(redis_url)
        await bus._redis.ping()  # noqa: SLF001  (intentional eager health check)
        _BUS = bus
        _REDIS_BUS = bus
        _log.info("WS EventBus initialised in redis mode (PING ok)")
        return bus
    except Exception as exc:
        _log.error("Redis ping failed (%s) — falling back to in-memory", exc)
        return _BUS


async def shutdown_event_bus() -> None:
    """Tear down the active bus (Redis connection etc.)."""
    global _REDIS_BUS
    if _REDIS_BUS is not None:
        await _REDIS_BUS.close()
        _REDIS_BUS = None


# ---------------------------------------------------------------------------
# V1.9 / ADR-0026 — Prometheus metrics endpoint + queue-depth sampler
# ---------------------------------------------------------------------------
#
# The endpoint is mounted at ``/metrics`` (Prometheus scrape target).
# Auth is enforced via ``X-Metrics-Token`` header when ``METRICS_TOKEN``
# is set in the environment (production convention).  When unset the
# endpoint is open — fine for dev, never fine for prod (per CLAUDE.md
# Hard environment rules).
#
# The queue-depth sampler is a background asyncio task started by
# ``start_queue_depth_sampler`` (called from the FastAPI lifespan).  It
# walks the bus subscription dict every 10s and writes a gauge per
# (project_id, chapter_id).  Metrics-off installs skip the sampler
# entirely.


_METRICS_PATH = "/metrics"
_SAMPLER_INTERVAL_S = 10.0
_SAMPLER_TASK: asyncio.Task[None] | None = None


async def _sample_queue_depth(bus: EventBus) -> None:
    """Sample the bus subscription queue depths and update the gauge."""
    # The EventBus keeps the (project_id, chapter_id) -> set[Queue] map
    # in ``_subs``; we snapshot the keys under the lock to avoid races.
    try:
        async with bus._lock:  # noqa: SLF001 — intentional internal access
            snapshot = [
                ((proj, chap), sum(q.qsize() for q in queues))
                for (proj, chap), queues in bus._subs.items()  # noqa: SLF001
            ]
    except Exception:  # noqa: BLE001
        return
    for (proj, chap), depth in snapshot:
        set_queue_depth(proj, chap, depth)


async def _queue_depth_sampler_loop(bus: EventBus) -> None:
    """Background loop — never exits unless cancelled."""
    while True:
        try:
            await _sample_queue_depth(bus)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            _log.warning("queue depth sampler failed: %s", exc)
        try:
            await asyncio.sleep(_SAMPLER_INTERVAL_S)
        except asyncio.CancelledError:
            raise


def start_queue_depth_sampler(bus: EventBus | None = None) -> asyncio.Task[None] | None:
    """Spawn the queue-depth sampler; return the task (or ``None`` when off).

    Called from the FastAPI lifespan after :func:`init_event_bus`.  When
    metrics are disabled (default in dev/CI) the function returns
    ``None`` and the lifespan skips awaiting anything on shutdown.
    """
    global _SAMPLER_TASK
    if not is_metrics_enabled():
        return None
    if _SAMPLER_TASK is not None and not _SAMPLER_TASK.done():
        return _SAMPLER_TASK
    bus = bus or get_event_bus()
    _SAMPLER_TASK = asyncio.create_task(
        _queue_depth_sampler_loop(bus), name="ws-queue-depth-sampler",
    )
    return _SAMPLER_TASK


async def stop_queue_depth_sampler() -> None:
    """Cancel the sampler — called from the FastAPI lifespan shutdown."""
    global _SAMPLER_TASK
    if _SAMPLER_TASK is None:
        return
    if _SAMPLER_TASK.done():
        _SAMPLER_TASK = None
        return
    _SAMPLER_TASK.cancel()
    try:
        await _SAMPLER_TASK
    except (asyncio.CancelledError, Exception):  # noqa: BLE001
        pass
    _SAMPLER_TASK = None


@router.get(_METRICS_PATH, tags=["meta"])
async def metrics_endpoint(
    x_metrics_token: str | None = Header(default=None, alias="X-Metrics-Token"),
) -> Response:
    """Prometheus scrape target.

    Auth: when ``METRICS_TOKEN`` is configured, callers MUST supply the
    matching ``X-Metrics-Token`` header.  When unset (dev/CI) the
    endpoint is open — see CLAUDE.md Hard environment rules.
    """
    if not is_metrics_enabled():
        raise HTTPException(
            status_code=404,
            detail="metrics are disabled (set METRICS_ENABLED=1 to opt in)",
        )
    if not check_metrics_token(x_metrics_token):
        raise HTTPException(status_code=401, detail="invalid or missing metrics token")
    body = get_metrics_registry().render()
    return Response(content=body, media_type=get_metrics_registry().content_type)


async def _send_json(ws: WebSocket, payload: dict) -> None:
    await ws.send_text(json.dumps(payload, ensure_ascii=False))


@asynccontextmanager
async def _subscription(
    bus: EventBus, project_id: str, chapter_id: str,
) -> AsyncIterator[asyncio.Queue[ProgressEvent]]:
    q = await bus.subscribe(project_id, chapter_id)
    try:
        yield q
    finally:
        await bus.unsubscribe(project_id, chapter_id, q)


@router.websocket("/ws/projects/{project_id}/chapters/{chapter_id}/progress")
async def chapter_progress_ws(
    websocket: WebSocket,
    project_id: str,
    chapter_id: str,
) -> None:
    """Per-chapter progress WebSocket — see module docstring."""
    await websocket.accept()
    bus = get_event_bus()
    async with _subscription(bus, project_id, chapter_id) as queue:
        await _send_json(websocket, {"type": "ready",
                                      "project_id": project_id,
                                      "chapter_id": chapter_id})
        try:
            while True:
                # Race a queue.get against a client ping/pong so a stuck
                # client cannot block us forever.  30s is a balance between
                # NAT keepalive tolerance and server-side liveness.
                get_task = asyncio.create_task(queue.get())
                recv_task = asyncio.create_task(websocket.receive_text())
                done, pending = await asyncio.wait(
                    {get_task, recv_task},
                    return_when=asyncio.FIRST_COMPLETED,
                    timeout=30.0,
                )
                for t in pending:
                    t.cancel()

                if get_task in done:
                    event: ProgressEvent = get_task.result()
                    await _send_json(websocket, {"type": "event",
                                                  **event.to_wire()})
                    continue

                if recv_task in done:
                    try:
                        raw = recv_task.result()
                    except WebSocketDisconnect:
                        raise
                    msg = json.loads(raw) if raw else {}
                    if msg.get("type") == "ping":
                        await _send_json(websocket, {"type": "pong"})
                        continue
                    # Unknown client frame — echo + log, keep the socket open.
                    _log.debug("ws recv: %r from %s/%s",
                               msg, project_id, chapter_id)
                    continue

                # Timeout — send a server-side keepalive.
                await _send_json(websocket, {"type": "keepalive"})
        except WebSocketDisconnect:
            return
        finally:
            try:
                await _send_json(websocket, {"type": "eos",
                                              "reason": "server-close"})
            except Exception:  # pragma: no cover
                pass


# Convenience helper used by the L3 orchestrator side (see W4.3 / W4.4)
async def emit(
    kind: str,
    project_id: str,
    chapter_id: str,
    *,
    payload: dict | None = None,
    round: int | None = None,
    current: int = 0,
    total: int = 0,
) -> int:
    """Build a :class:`ProgressEvent` and publish it. Returns delivery count."""
    event = build_progress_event(
        kind, project_id, chapter_id,
        payload=payload, round=round, current=current, total=total,
    )
    return await get_event_bus().publish(event)


# ---------------------------------------------------------------------------
# Publishing-pipeline helper (V1.8 / ADR-0024 §6)
# ---------------------------------------------------------------------------
#
# The L8 publishing packages (publishing-latex / publishing-epub-tts /
# publishing-cover-scheduler) emit V1.8-progress events as their operations
# finish.  They MUST NOT depend on web-monolith being installed (a publishing
# package may run standalone on a workstation without the FastAPI app), so
# :func:`emit_publishing_event` is a SYNC best-effort helper that:
#
# 1. Builds a :class:`ProgressEvent` with the additive V1.8 kind.
# 2. Publishes it through :func:`get_event_bus` (the in-memory or Redis bus).
# 3. Returns the delivery count.
#
# When :mod:`web_monolith.ws` is not importable (publishing package used
# standalone) the helper logs once at WARNING level and returns ``0`` —
# a missing publisher must never break the publishing pipeline.


def _publish_publishing_sync(event: ProgressEvent) -> int:
    """Sync publish shim — runs the async :meth:`EventBus.publish` from sync code.

    Bridges the gap between the L8 publishing packages (which use plain
    ``def`` for CLI / library ergonomics) and the asyncio-only EventBus.
    Falls back to logging if no event loop is available or the bus rejects.
    """
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # Inside a running loop (e.g. FastAPI request handler that
            # triggered an MCP call).  Schedule the publish; the event
            # will land within the current loop iteration.
            loop.create_task(get_event_bus().publish(event))
            return 1
        loop.run_until_complete(get_event_bus().publish(event))
        return 1
    except RuntimeError:
        # No event loop in this thread — create one for the publish.
        try:
            return asyncio.run(get_event_bus().publish(event))
        except Exception:  # noqa: BLE001
            return 0
    except Exception:  # noqa: BLE001
        return 0


def emit_publishing_event(
    kind: str,
    project_id: str,
    chapter_id: str,
    payload: dict,
) -> int:
    """Emit a V1.8 publishing :class:`ProgressEvent` to the WS EventBus.

    Parameters
    ----------
    kind:
        One of ``chapter-rendered`` / ``pdf-exported`` / ``epub-built`` /
        ``mp3-synthesized`` / ``cover-fetched`` / ``scheduler-tick``.
    project_id:
        Project scope; ``*`` for global publishing events.
    chapter_id:
        Chapter scope; ``*`` for project-wide publishing events.
    payload:
        Event-specific body. Examples::

            {"volume_count": 3, "output_dir": "<...>", "total_chapters": 30}
            {"chapter_count": 12, "output_path": "<...>"}
            {"voice": "zh-CN-XiaoxiaoNeural", "cache_hit": True}
            {"prompt_hash": "abc123", "output_path": "<...>", "budget_remaining": 4.50}

    Returns
    -------
    int
        Delivery count (``0`` when the bus is unreachable, ``>= 1`` on
        success). Never raises — a missing publisher MUST NOT break the
        publishing pipeline.
    """
    # Lazy import to keep the module importable when web_monolith.ws isn't
    # on sys.path (publishing packages run standalone).
    try:
        from . import build_progress_event as _build  # type: ignore
    except Exception:  # noqa: BLE001
        _log.warning(
            "emit_publishing_event: web_monolith.ws not importable; "
            "dropping %s event for %s/%s",
            kind, project_id, chapter_id,
        )
        return 0

    try:
        event = _build(
            kind, project_id, chapter_id,
            payload=payload or {},
        )
    except ValueError as exc:
        # Unknown kind or bad payload — log and skip rather than crash.
        _log.warning(
            "emit_publishing_event: rejected event kind=%r (%s); dropping",
            kind, exc,
        )
        return 0

    return _publish_publishing_sync(event)


__all__ = [
    "EventBus",
    "emit",
    "emit_publishing_event",
    "get_event_bus",
    "set_event_bus",
    "chapter_progress_ws",
    "router",
]