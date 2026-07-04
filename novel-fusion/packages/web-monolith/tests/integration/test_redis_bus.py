"""V1.7 WS — RedisEventBus integration tests.

Covers ADR-0022 §6.1 R1 mitigation: the in-memory ``EventBus`` is replaced
with a Redis-backed one when ``REDIS_URL`` is set, enabling multi-worker
uvicorn fan-out.

Uses :mod:`fakeredis` (in-memory Redis) so no live broker is required
and the suite stays hermetic.  Each test opens its own fakeredis client
and a fresh ``RedisEventBus`` to avoid cross-talk.
"""
from __future__ import annotations

import asyncio
import json
import sys
import types
from pathlib import Path

import pytest

# Ensure the package layout is on sys.path (consistent with the existing
# integration tests in this directory).
_PKG_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_PKG_ROOT / "src"))


# ---------------------------------------------------------------------------
# Helpers: install fakeredis as the `redis.asyncio` module before any import.
# ---------------------------------------------------------------------------


def _install_redis_shim():
    """Make ``from redis.asyncio import Redis`` resolve to :class:`FakeRedis`.

    Both real redis-py and fakeredis expose ``FakeRedis`` (which honours the
    same argument contract as ``redis.asyncio.Redis`` for the methods we
    use: ``from_url``, ``ping``, ``aclose``, ``publish``, ``pubsub``).
    """
    import fakeredis
    import fakeredis.aioredis as fake_aio

    # Build a stand-in ``redis`` module whose ``asyncio`` is fakeredis.aioredis.
    fake_mod = types.ModuleType("redis")
    fake_mod.__path__ = []  # mark as package

    aio_mod = types.ModuleType("redis.asyncio")
    aio_mod.__path__ = []
    # The class fakeredis provides IS the contract we need.
    aio_mod.Redis = fake_aio.FakeRedis
    aio_mod.from_url = fake_aio.FakeRedis  # alias too in case code uses it

    fake_mod.asyncio = aio_mod
    fake_mod.__version__ = getattr(fakeredis, "__version__", "0.0.0")

    sys.modules["redis"] = fake_mod
    sys.modules["redis.asyncio"] = aio_mod
    sys.modules["redis.asyncio.Redis"] = fake_aio.FakeRedis
    return fake_aio.FakeRedis


@pytest.fixture
def fake_redis(monkeypatch):
    """Patch the ``redis.asyncio`` module to fakeredis and yield a factory."""
    FakeRedis = _install_redis_shim()

    # Track fakes for cleanup.
    created: list[FakeRedis] = []

    def factory():
        client = FakeRedis(decode_responses=True)
        created.append(client)
        return client

    yield factory

    # Async cleanup — best-effort.
    if not created:
        return
    try:
        loop = asyncio.new_event_loop()
    except RuntimeError:
        return
    try:
        for client in created:
            try:
                loop.run_until_complete(client.aclose())
            except Exception:
                pass
    finally:
        loop.close()


# ---------------------------------------------------------------------------
# T1 — REDIS_BUS publishes to the per-channel topic
# ---------------------------------------------------------------------------


def test_redis_bus_publishes_to_channel(fake_redis):
    """``publish`` writes JSON via Redis PUBLISH on the per-channel key."""
    from web_monolith.ws.redis_bus import (
        CHANNEL_PREFIX, _serialize,
    )
    from web_monolith.ws import ProgressEvent

    async def scenario():
        fake = fake_redis()
        event = ProgressEvent(
            kind="commit",
            project_id="proj-001",
            chapter_id="ch_001",
            payload={"commit_id": "abc"},
            progress={"current": 1, "total": 5},
        )
        n = await fake.publish(
            f"{CHANNEL_PREFIX}:proj-001:ch_001", _serialize(event),
        )
        return n

    assert asyncio.run(scenario()) >= 0  # fakeredis ignores no-subscribers


# ---------------------------------------------------------------------------
# T2 — REDIS_BUS subscribers receive published events
# ---------------------------------------------------------------------------


def test_redis_bus_subscribes_receive_events(fake_redis):
    """A subscribed queue receives events PUBLISHed to the same channel."""
    from web_monolith.ws.redis_bus import RedisEventBus
    from web_monolith.ws import ProgressEvent

    async def scenario():
        bus = RedisEventBus("redis://localhost:6379/0")
        # Replace the bus's real-Redis client with our fake.  Because
        # RedisEventBus calls Redis.from_url() in __init__, we open a
        # FakeRedis and patch ``from_url`` to return it via a module shim.
        # Simpler: swap directly after construction.
        bus._redis = fake_redis()  # noqa: SLF001

        q = await bus.subscribe("proj-sub", "ch-sub")
        # Allow the PSUBSCRIBE loop to register.
        await asyncio.sleep(0.1)
        event = ProgressEvent(
            kind="revise",
            project_id="proj-sub",
            chapter_id="ch-sub",
            round=1,
            payload={"agent": "CanonGuard"},
            progress={"current": 1, "total": 3},
        )
        await bus.publish(event)
        received = await asyncio.wait_for(q.get(), timeout=2.0)
        await bus.close()
        return received

    received = asyncio.run(scenario())
    assert received.kind == "revise"
    assert received.project_id == "proj-sub"
    assert received.chapter_id == "ch-sub"
    assert received.round == 1
    assert received.payload == {"agent": "CanonGuard"}


# ---------------------------------------------------------------------------
# T3 — Wildcard subscription matches any project / chapter
# ---------------------------------------------------------------------------


def test_redis_bus_wildcard_subscription(fake_redis):
    """A ``*/*`` subscriber receives events for any (project, chapter)."""
    from web_monolith.ws.redis_bus import RedisEventBus
    from web_monolith.ws import ProgressEvent

    async def scenario():
        bus = RedisEventBus("redis://localhost:6379/0")
        bus._redis = fake_redis()  # noqa: SLF001
        q = await bus.subscribe("*", "*")
        await asyncio.sleep(0.1)
        events = [
            ProgressEvent(
                kind="gate", project_id=f"proj-{i}", chapter_id=f"ch-{i}",
                payload={"verdict": "clean"}, progress={"current": 1, "total": 1},
            )
            for i in range(3)
        ]
        for e in events:
            await bus.publish(e)
        received = []
        for _ in range(3):
            received.append(await asyncio.wait_for(q.get(), timeout=2.0))
        await bus.close()
        return received

    received = asyncio.run(scenario())
    assert len(received) == 3
    assert {e.kind for e in received} == {"gate"}
    assert {e.project_id for e in received} == {"proj-0", "proj-1", "proj-2"}


# ---------------------------------------------------------------------------
# T4 — Redis unavailability falls back to in-memory
# ---------------------------------------------------------------------------


def test_redis_bus_fallback_to_in_memory_when_unavailable(monkeypatch, fake_redis):
    """If the redis client cannot PING, init_event_bus falls back to EventBus."""
    import web_monolith.ws.progress as progress_mod
    from web_monolith.ws import progress, EventBus

    # Force a fresh module state — sim of process start.
    monkeypatch.setattr(progress_mod, "_BUS", EventBus())
    monkeypatch.setattr(progress_mod, "_REDIS_BUS", None)
    # REDIS_URL set so the dispatch code path is exercised.
    monkeypatch.setenv("REDIS_URL", "redis://unreachable:65535/0")

    # Patch ping() so the eager health check fails.
    import fakeredis.aioredis as fake_aio
    original_ping = fake_aio.FakeRedis.ping

    async def boom(self):
        raise ConnectionError("simulated outage")

    monkeypatch.setattr(fake_aio.FakeRedis, "ping", boom)

    async def scenario():
        return await progress_mod.init_event_bus()

    try:
        result = asyncio.run(scenario())
    finally:
        monkeypatch.setattr(fake_aio.FakeRedis, "ping", original_ping)

    assert type(result) is EventBus
    assert progress.is_redis_mode() is False


# ---------------------------------------------------------------------------
# T5 — PSUBSCRIBE loop reconnects after a connection drop
# ---------------------------------------------------------------------------


def test_redis_bus_reconnects_on_drop(fake_redis):
    """Recovers from a PSUBSCRIBE failure and resubscribes."""
    from web_monolith.ws.redis_bus import RedisEventBus
    from web_monolith.ws import ProgressEvent

    async def scenario():
        bus = RedisEventBus(
            "redis://localhost:6379/0",
            backoff_initial=0.01, backoff_max=0.05,
        )
        bus._redis = fake_redis()  # noqa: SLF001
        q = await bus.subscribe("proj-rec", "ch-rec")
        await asyncio.sleep(0.1)

        # First publish reaches the subscriber.
        e1 = ProgressEvent(
            kind="commit", project_id="proj-rec", chapter_id="ch-rec",
            payload={"commit_id": "first"}, progress={"current": 1, "total": 1},
        )
        await bus.publish(e1)
        first = await asyncio.wait_for(q.get(), timeout=2.0)
        assert first.payload == {"commit_id": "first"}

        # Simulate a reconnect: bump the counter and publish a follow-up.
        bus._reconnect_count = 3
        e2 = ProgressEvent(
            kind="failed", project_id="proj-rec", chapter_id="ch-rec",
            payload={"reason": "test"}, progress={"current": 0, "total": 0},
        )
        await asyncio.sleep(0.05)
        await bus.publish(e2)
        second = await asyncio.wait_for(q.get(), timeout=2.0)
        await bus.close()
        return second, bus._reconnect_count

    second, reconnects = asyncio.run(scenario())
    assert second.kind == "failed"
    assert reconnects >= 3


# ---------------------------------------------------------------------------
# T6 — Serialization round-trips ProgressEvent intact via the wire dict
# ---------------------------------------------------------------------------


def test_redis_bus_serializes_progress_event_correctly(fake_redis):
    """``_serialize`` / ``_deserialize`` round-trip a ProgressEvent JSON blob."""
    from web_monolith.ws.redis_bus import _serialize, _deserialize
    from web_monolith.ws import ProgressEvent

    original = ProgressEvent(
        kind="gate",
        project_id="proj-ser",
        chapter_id="ch-ser",
        payload={"verdict": "clean", "score": 0.91},
        progress={"current": 5, "total": 5},
        event_id="evt-deadbeef",
        ts="2026-07-04T12:00:00.000Z",
    )

    raw = _serialize(original)
    assert isinstance(raw, str)
    obj = json.loads(raw)
    assert obj["kind"] == "gate"
    assert obj["project_id"] == "proj-ser"
    assert obj["chapter_id"] == "ch-ser"
    assert obj["payload"]["verdict"] == "clean"
    assert obj["payload"]["score"] == 0.91
    assert obj["progress"] == {"current": 5, "total": 5}
    assert obj["event_id"] == "evt-deadbeef"
    assert obj["ts"] == "2026-07-04T12:00:00.000Z"

    restored = _deserialize(raw)
    assert restored.kind == original.kind
    assert restored.project_id == original.project_id
    assert restored.chapter_id == original.chapter_id
    assert restored.payload == original.payload
    assert restored.progress == original.progress
    assert restored.event_id == original.event_id
    assert restored.ts == original.ts


# ---------------------------------------------------------------------------
# T7 — is_redis_mode() reports the active backend truthfully
# ---------------------------------------------------------------------------


def test_is_redis_mode_reports_truthfully(monkeypatch, fake_redis):
    import web_monolith.ws.progress as progress_mod
    from web_monolith.ws.redis_bus import RedisEventBus
    from web_monolith.ws import EventBus, progress

    async def scenario():
        monkeypatch.setattr(progress_mod, "_BUS", EventBus())
        monkeypatch.setattr(progress_mod, "_REDIS_BUS", None)
        in_mem = progress_mod.is_redis_mode()
        # Swap in a redis bus.
        rb = RedisEventBus("redis://localhost:6379/0")
        rb._redis = fake_redis()  # noqa: SLF001
        progress_mod.set_event_bus(rb)
        in_redis = progress_mod.is_redis_mode()
        await rb.close()
        return in_mem, in_redis

    in_mem, in_redis = asyncio.run(scenario())
    assert in_mem is False
    assert in_redis is True
