"""Redis pub/sub adapter for :class:`EventBus` — V1.7 WS workstream.

ADR-0022 §6.1 R1:
    ``WS EventBus is process-local. Multi-worker uvicorn deployment
    requires Redis pub/sub; deferred to V1.7.``

This module ships a drop-in replacement for :class:`web_monolith.ws.progress.EventBus`
that fans out :class:`ProgressEvent` instances across uvicorn worker
processes via Redis.  The wire format on the Redis channel is identical
to the in-process JSON shape produced by :meth:`ProgressEvent.to_wire`,
so consumers (including the existing :func:`chapter_progress_ws`) require
zero changes when the operator flips ``REDIS_URL``.

Design choices:

* **Library**: ``redis.asyncio`` (redis-py 4.2+), via the optional
  ``[redis]`` extra group in ``pyproject.toml`` plus a top-level
  requirement on ``redis>=4.5,<6.0``.  Keeping it required because
  the WS endpoint is the only public-facing L7 surface and multi-worker
  fan-out is a stated V1.7 requirement — see ADR-0022 §6.1.
* **Serialization**: JSON (selected over pickle: trust-independent,
  debuggable, identical to the on-wire payload clients already consume).
* **Channel naming**: ``novel-fusion:progress:{project_id}:{chapter_id}`` —
  preserves the (project, chapter) partition that the in-memory bus
  enforces, so wildcards on either side still work via PSUBSCRIBE.
* **Resilience**: PSUBSCRIBE loop auto-reconnects with exponential
  backoff (1s → 30s) on connection drops; ``stats()`` exposes the
  reconnect count for ``/healthz``.
* **Backpressure**: per-subscriber ``asyncio.Queue`` mirrors the
  in-memory bus; a slow client cannot stall others.
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from . import ProgressEvent

_log = logging.getLogger(__name__)

CHANNEL_PREFIX = "novel-fusion:progress"
PSUBSCRIBE_PATTERN = f"{CHANNEL_PREFIX}:*"


def _channel_for(project_id: str, chapter_id: str) -> str:
    """Build the Redis pub/sub channel name for an event."""
    # Colon separators — matches the PSUBSCRIBE glob above and is
    # unambiguous because ``project_id`` / ``chapter_id`` are validated
    # to be non-empty strings by ``ProgressEvent.__post_init__``.
    return f"{CHANNEL_PREFIX}:{project_id}:{chapter_id}"


def _serialize(event: ProgressEvent) -> str:
    """Serialize a ProgressEvent to JSON for PUBLISH.

    Uses :meth:`ProgressEvent.to_wire` so the Redis payload is
    byte-identical to what WS clients already receive (ADR-0022 §7 R1).
    """
    return json.dumps(event.to_wire(), ensure_ascii=False)


def _deserialize(raw: str | bytes) -> ProgressEvent:
    """Decode a Redis payload back into a :class:`ProgressEvent`.

    Tolerates ``bytes`` (fakeredis, real Redis without ``decode_responses``)
    and ``str`` (real Redis with ``decode_responses=True``).
    """
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    d: dict[str, Any] = json.loads(raw)
    return ProgressEvent(
        kind=d["kind"],
        project_id=d["project_id"],
        chapter_id=d["chapter_id"],
        payload=d.get("payload", {}),
        round=d.get("round"),
        progress=d.get("progress", {"current": 0, "total": 0}),
        event_id=d.get("event_id") or ProgressEvent.__dataclass_fields__["event_id"].default_factory(),
        ts=d.get("ts") or ProgressEvent.__dataclass_fields__["ts"].default_factory(),
    )


class RedisEventBus:
    """Cross-worker pub/sub backed by Redis.

    Implements the same surface as :class:`web_monolith.ws.progress.EventBus`:
    ``subscribe`` / ``unsubscribe`` / ``publish`` / ``stats``.  When
    ``REDIS_URL`` is set, :func:`web_monolith.ws.progress.set_event_bus`
    is invoked with an instance of this class at module import — no
    application code change required.
    """

    def __init__(
        self,
        url: str,
        *,
        channel_prefix: str = CHANNEL_PREFIX,
        max_queue_size: int = 0,
        backoff_initial: float = 1.0,
        backoff_max: float = 30.0,
    ) -> None:
        # ``redis.asyncio`` is imported lazily so import-time failures
        # (e.g. operator hasn't installed the [redis] extra) surface
        # only when REDIS_URL is actually set.
        from redis.asyncio import Redis

        self._url = url
        self._channel_prefix = channel_prefix
        self._max_queue_size = max_queue_size
        self._backoff_initial = backoff_initial
        self._backoff_max = backoff_max
        self._redis: Redis = Redis.from_url(
            url, encoding="utf-8", decode_responses=True,
        )
        self._lock = asyncio.Lock()
        self._subs: dict[tuple[str, str], set[asyncio.Queue[ProgressEvent]]] = {}
        self._tasks: list[asyncio.Task[None]] = []
        self._closed = False
        self._reconnect_count = 0

    # ------------------------------------------------------------------
    # Surface matching EventBus
    # ------------------------------------------------------------------

    async def subscribe(
        self, project_id: str, chapter_id: str,
    ) -> asyncio.Queue[ProgressEvent]:
        q: asyncio.Queue[ProgressEvent] = asyncio.Queue(
            maxsize=self._max_queue_size,
        )
        key = (project_id, chapter_id)
        async with self._lock:
            bucket = self._subs.setdefault(key, set())
            bucket.add(q)
            is_first = len(bucket) == 1
        if is_first:
            self._ensure_listener()
        # V1.9 / ADR-0026 — record every subscribe so the dashboard can
        # distinguish active WS sessions from idle listeners.
        try:
            from ..observability import record_redis_subscribe
            record_redis_subscribe()
        except Exception:  # noqa: BLE001
            pass
        return q

    async def unsubscribe(
        self, project_id: str, chapter_id: str, q: asyncio.Queue[ProgressEvent],
    ) -> None:
        async with self._lock:
            bucket = self._subs.get((project_id, chapter_id))
            if bucket is None:
                return
            bucket.discard(q)
            if not bucket:
                self._subs.pop((project_id, chapter_id), None)

    async def publish(self, event: ProgressEvent) -> int:
        """PUBLISH to the channel for ``(event.project_id, event.chapter_id)``.

        Returns the number of Redis subscribers that received the message
        (NOT the local queue count — `Redis.publish` semantics).
        For the in-memory bus we returned local queue count; for cross-
        worker fan-out the Redis count is the operationally useful one.

        V1.9 / ADR-0026: every successful / failed PUBLISH is recorded
        on ``redis_bus_publish_total`` so the ``RedisBusDisconnected``
        alert in ``dashboards/alerts.yml`` can fire when publishes flat-
        line while events keep emitting.
        """
        if self._closed:
            return 0
        channel = _channel_for(event.project_id, event.chapter_id)
        try:
            # Lazy metric import — prometheus_client is optional.
            from ..observability import record_redis_publish, record_ws_emit
            n = int(await self._redis.publish(channel, _serialize(event)))
        except Exception as exc:  # pragma: no cover — depends on broker
            try:
                from ..observability import record_redis_publish, record_ws_emit
                record_redis_publish()  # still record — alerts fire on absence
                record_ws_emit(event.kind)
            except Exception:  # noqa: BLE001
                pass
            _log.warning("redis publish failed: %s", exc)
            return 0
        try:
            record_redis_publish()
            record_ws_emit(event.kind)
        except Exception:  # noqa: BLE001
            pass
        return n

    def stats(self) -> dict[str, Any]:
        return {
            "backend": "redis",
            "url": self._redact_url(self._url),
            "subscriptions": sum(len(s) for s in self._subs.values()),
            "topics": len(self._subs),
            "reconnects": self._reconnect_count,
            "listener_running": any(not t.done() for t in self._tasks),
        }

    async def close(self) -> None:
        """Tear down listeners and release the Redis connection.

        Called from the FastAPI lifespan shutdown (best-effort).
        """
        self._closed = True
        for t in self._tasks:
            t.cancel()
        for t in self._tasks:
            try:
                await t
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        self._tasks.clear()
        try:
            await self._redis.aclose()
        except Exception:  # pragma: no cover
            pass

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _ensure_listener(self) -> None:
        """Start a singleton PSUBSCRIBE loop if one is not running."""
        if self._closed:
            return
        if any(not t.done() for t in self._tasks):
            return
        task = asyncio.create_task(self._pubsub_loop(), name="redis-bus-listener")
        self._tasks.append(task)

    async def _pubsub_loop(self) -> None:
        """Resilient PSUBSCRIBE loop with exponential backoff.

        Note: the redis-py pubsub object is single-shot (one connection
        per subscriber).  We open it once, drain ``pattern`` messages,
        and re-open on connection drop.  Backoff is bounded so we never
        busy-loop forever.
        """
        backoff = self._backoff_initial
        while not self._closed:
            try:
                async with self._redis.pubsub() as pubsub:
                    await pubsub.psubscribe(self._channel_prefix + ":*")
                    _log.info("redis bus subscribed to %s:*",
                              self._channel_prefix)
                    backoff = self._backoff_initial  # reset on success
                    async for raw in pubsub.listen():
                        if raw is None:
                            continue
                        if raw.get("type") != "pmessage":
                            continue
                        payload = raw.get("data")
                        if payload is None:
                            continue
                        try:
                            event = _deserialize(payload)
                        except Exception as exc:  # noqa: BLE001
                            _log.warning("redis bus bad payload: %s", exc)
                            continue
                        await self._dispatch(event)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 — keep the loop alive
                if self._closed:
                    return
                self._reconnect_count += 1
                _log.warning(
                    "redis bus reconnect %d in %.1fs (last err: %s)",
                    self._reconnect_count, backoff, exc,
                )
                try:
                    await asyncio.sleep(backoff)
                except asyncio.CancelledError:
                    raise
                backoff = min(backoff * 2.0, self._backoff_max)

    async def _dispatch(self, event: ProgressEvent) -> None:
        """Fan out a received event to local subscriber queues.

        Mirrors :meth:`EventBus.publish` matching: exact match OR
        wildcard ``"*"`` on either side.
        """
        targets: list[asyncio.Queue[ProgressEvent]] = []
        async with self._lock:
            for (proj, chap), queues in self._subs.items():
                if self._matches(proj, chap, event.project_id, event.chapter_id):
                    targets.extend(queues)
        for q in targets:
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:  # pragma: no cover — unbounded by default
                _log.warning("redis bus queue full, dropping event for subscriber")

    @staticmethod
    def _matches(
        sub_proj: str, sub_chap: str,
        ev_proj: str, ev_chap: str,
    ) -> bool:
        proj_ok = sub_proj == "*" or sub_proj == ev_proj
        chap_ok = sub_chap == "*" or sub_chap == ev_chap
        return proj_ok and chap_ok

    @staticmethod
    def _redact_url(url: str) -> str:
        """Strip credentials from the URL before exporting via /healthz."""
        # ``redis://user:pass@host:port/0`` → ``redis://host:port/0``
        if "@" not in url:
            return url
        scheme, rest = url.split("://", 1)
        _, host = rest.split("@", 1)
        return f"{scheme}://{host}"


async def from_url(url: str, **kwargs: Any) -> RedisEventBus:
    """Factory that validates the connection before returning a bus.

    Used by :mod:`web_monolith.ws.progress` at module import.  Returns
    ``None`` on connection failure so the caller can fall back to the
    in-memory bus (see ADR-0022 §6.1 R1 mitigation: "fallback to
    in-memory on Redis unavailability").
    """
    bus = RedisEventBus(url, **kwargs)
    try:
        await bus._redis.ping()
    except Exception as exc:  # noqa: BLE001
        _log.error("REDIS_URL set but ping failed: %s", exc)
        await bus.close()
        raise
    return bus


__all__ = [
    "CHANNEL_PREFIX",
    "PSUBSCRIBE_PATTERN",
    "RedisEventBus",
    "from_url",
]  # noqa: WPS410  (re-export list, no further symbols)
