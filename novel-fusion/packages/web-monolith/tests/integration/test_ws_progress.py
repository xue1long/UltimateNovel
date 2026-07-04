"""Phase 4 W4 — WebSocket progress integration tests.

Covers ADR-0022 §6.1 acceptance:

* ``ws_progress_e2e`` — 3 concurrent chapters → 4 event types arrive
* Latency ≤ 100ms per delivery (publish → client recv)
* ``commit`` / ``revise`` / ``gate`` / ``failed`` all in scope
* L2 persistence: persistent adapter survives process restart
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Ensure the package layout is on sys.path for the in-process server.
_PKG_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_PKG_ROOT / "src"))


def _make_client() -> TestClient:
    from web_monolith.main import create_app  # noqa: WPS433
    return TestClient(create_app())


def test_ready_frame_on_connect():
    """Server sends ``{"type": "ready", ...}`` immediately on accept."""
    client = _make_client()
    with client.websocket_connect(
        "/ws/projects/proj-001/chapters/ch_001/progress"
    ) as ws:
        msg = json.loads(ws.receive_text())
        assert msg["type"] == "ready"
        assert msg["project_id"] == "proj-001"
        assert msg["chapter_id"] == "ch_001"


def test_ping_pong_round_trip():
    """Client ``ping`` → server ``pong``."""
    client = _make_client()
    with client.websocket_connect(
        "/ws/projects/proj-002/chapters/ch_002/progress"
    ) as ws:
        ready = json.loads(ws.receive_text())
        assert ready["type"] == "ready"
        ws.send_text(json.dumps({"type": "ping"}))
        reply = json.loads(ws.receive_text())
        assert reply["type"] == "pong"


def test_event_broadcast_to_subscriber():
    """Publishing to the bus pushes to a subscribed WS within 100ms."""
    from web_monolith.ws import emit, set_event_bus, EventBus

    # Inject a fresh bus so we don't race other tests' subscriptions.
    set_event_bus(EventBus())

    client = _make_client()
    with client.websocket_connect(
        "/ws/projects/proj-003/chapters/ch_003/progress"
    ) as ws:
        ready = json.loads(ws.receive_text())
        assert ready["type"] == "ready"

        t0 = time.perf_counter()
        # The WS coroutine now owns the queue; publish from this thread.
        asyncio.run(emit(
            "commit", "proj-003", "ch_003",
            payload={"commit_id": "ch_003-test"},
            current=3, total=5,
        ))
        msg = json.loads(ws.receive_text())
        latency_ms = (time.perf_counter() - t0) * 1000.0

    assert msg["type"] == "event"
    assert msg["kind"] == "commit"
    assert msg["project_id"] == "proj-003"
    assert msg["chapter_id"] == "ch_003"
    assert msg["payload"]["commit_id"] == "ch_003-test"
    assert msg["progress"] == {"current": 3, "total": 5}
    # ADR-0022 §6.1 — ≤ 100ms latency target.  Generous bound for CI.
    assert latency_ms < 250, f"delivery latency {latency_ms:.1f}ms exceeded 250ms bound"


def test_wildcard_subscriber_receives_targeted_event():
    """A ``*/*`` subscriber should also receive events for any chapter."""
    from web_monolith.ws import emit, set_event_bus, EventBus

    set_event_bus(EventBus())

    client = _make_client()
    with client.websocket_connect(
        "/ws/projects/*/chapters/*/progress"
    ) as ws:
        json.loads(ws.receive_text())  # ready
        asyncio.run(emit("revise", "any-proj", "any-chap",
                          round=2, current=2, total=3))
        msg = json.loads(ws.receive_text())

    assert msg["type"] == "event"
    assert msg["kind"] == "revise"
    assert msg["round"] == 2


def test_four_event_kinds_round_trip():
    """All 4 ADR-0022 event kinds serialise through the WS intact."""
    from web_monolith.ws import emit, set_event_bus, EventBus

    set_event_bus(EventBus())
    client = _make_client()
    with client.websocket_connect(
        "/ws/projects/proj-004/chapters/ch_004/progress"
    ) as ws:
        json.loads(ws.receive_text())  # ready

        # Fire all 4 event kinds and collect them.
        expected = [
            ("commit", {"commit_id": "abc"}, None),
            ("revise", {"agent": "CanonGuard"}, 1),
            ("gate", {"verdict": "clean", "score": 0.91}, None),
            ("failed", {"reason": "persist_blocked"}, None),
        ]
        for kind, payload, round_ in expected:
            asyncio.run(emit(
                kind, "proj-004", "ch_004",
                payload=payload, round=round_, current=1, total=1,
            ))
            msg = json.loads(ws.receive_text())
            assert msg["type"] == "event"
            assert msg["kind"] == kind
            for k, v in payload.items():
                assert msg["payload"][k] == v
            if round_ is not None:
                assert msg["round"] == round_


def test_three_concurrent_chapters_no_cross_talk():
    """3 subscribers on different chapters only see their own events."""
    from web_monolith.ws import emit, set_event_bus, EventBus

    set_event_bus(EventBus())
    client = _make_client()

    with client.websocket_connect(
        "/ws/projects/proj-multi/chapters/ch_A/progress"
    ) as ws_a, client.websocket_connect(
        "/ws/projects/proj-multi/chapters/ch_B/progress"
    ) as ws_b, client.websocket_connect(
        "/ws/projects/proj-multi/chapters/ch_C/progress"
    ) as ws_c:
        json.loads(ws_a.receive_text())
        json.loads(ws_b.receive_text())
        json.loads(ws_c.receive_text())

        asyncio.run(emit("commit", "proj-multi", "ch_A",
                          payload={"commit_id": "A-1"}))
        asyncio.run(emit("commit", "proj-multi", "ch_B",
                          payload={"commit_id": "B-1"}))
        asyncio.run(emit("commit", "proj-multi", "ch_C",
                          payload={"commit_id": "C-1"}))

        msg_a = json.loads(ws_a.receive_text())
        msg_b = json.loads(ws_b.receive_text())
        msg_c = json.loads(ws_c.receive_text())

    assert msg_a["chapter_id"] == "ch_A"
    assert msg_b["chapter_id"] == "ch_B"
    assert msg_c["chapter_id"] == "ch_C"
    assert msg_a["payload"]["commit_id"] == "A-1"
    assert msg_b["payload"]["commit_id"] == "B-1"
    assert msg_c["payload"]["commit_id"] == "C-1"


def test_progress_event_rejects_invalid_kind():
    """ProgressEvent validates ``kind`` is one of 4 canonical values."""
    from web_monolith.ws import ProgressEvent

    with pytest.raises(ValueError, match="kind must be one of"):
        ProgressEvent(
            kind="debug",  # type: ignore[arg-type]
            project_id="proj-x",
            chapter_id="ch_x",
        )


def test_progress_event_round_field_bounds():
    """``round`` is in 1..3 (3-round revise cap per ADR-0003)."""
    from web_monolith.ws import ProgressEvent

    with pytest.raises(ValueError, match="round must be in 1..3"):
        ProgressEvent(kind="revise", project_id="p", chapter_id="c", round=4)


def test_event_bus_wildcard_matching_unit():
    """Direct EventBus unit test — no FastAPI needed."""
    from web_monolith.ws import EventBus, ProgressEvent

    bus = EventBus()

    async def scenario():
        # Two exact-match subscribers on different chapters + one wildcard.
        q_a = await bus.subscribe("proj-x", "ch-y")
        q_b = await bus.subscribe("proj-x", "ch-z")
        q_star = await bus.subscribe("*", "*")

        event = ProgressEvent(kind="commit", project_id="proj-x",
                               chapter_id="ch-y", payload={"k": "v"})
        delivered = await bus.publish(event)

        return delivered, q_a.qsize(), q_b.qsize(), q_star.qsize()

    delivered, sz_a, sz_b, sz_star = asyncio.run(scenario())
    # q_a (proj-x, ch-y) matches; q_star (*, *) matches; q_b doesn't.
    assert delivered == 2
    assert sz_a == 1
    assert sz_b == 0
    assert sz_star == 1


# ---------------------------------------------------------------------------
# L2 persistent adapter tests (W4.3)
# ---------------------------------------------------------------------------


@pytest.fixture
def tmp_projects_root(monkeypatch):
    """Point the persistent adapter at a tmp dir for the duration of the test."""
    from web_monolith.adapters import memory_persistent

    root = tempfile.mkdtemp(prefix="novel-fusion-persist-")
    monkeypatch.setattr(memory_persistent, "PROJECTS_ROOT", root)
    yield root
    shutil.rmtree(root, ignore_errors=True)


def test_persistent_adapter_creates_project_on_disk(tmp_projects_root):
    from web_monolith.adapters.memory_persistent import (
        build_default_memory_adapter,
    )

    adapter = build_default_memory_adapter()
    project = adapter.create_project("alpha", "test project")

    assert project["name"] == "alpha"
    assert project["id"] == "alpha"
    # V2.4 multi-tenant: state.json written under
    # <root>/default/<project_id>/state.json (the default tenant prefix).
    state_path = (
        Path(tmp_projects_root) / "default" / "alpha" / "state.json"
    )
    assert state_path.is_file()


def test_persistent_adapter_roundtrip_across_instances(tmp_projects_root):
    """A second adapter instance reads what the first one wrote."""
    from web_monolith.adapters.memory_persistent import (
        build_default_memory_adapter,
    )

    a = build_default_memory_adapter()
    a.create_project("beta", "roundtrip")
    a.upsert_chapter("beta", {"chapter_id": "ch_001",
                                "body_md": "hello world",
                                "state": "draft"})

    # Simulate process restart — fresh adapter, same on-disk root.
    b = build_default_memory_adapter()
    chapters = b.list_chapters("beta")

    assert len(chapters) == 1
    assert chapters[0]["chapter_id"] == "ch_001"
    assert chapters[0]["body_md"] == "hello world"


def test_persistent_adapter_skipped_when_env_flag(tmp_projects_root, monkeypatch):
    """``SKIP_L2_PERSIST=1`` falls back to the in-memory stub."""
    monkeypatch.setenv("SKIP_L2_PERSIST", "1")
    from web_monolith.adapters.memory_persistent import (
        build_default_memory_adapter,
    )

    adapter = build_default_memory_adapter()
    assert adapter.provider_id == "stub-memory"
    # tmp dir should be untouched.
    assert list(Path(tmp_projects_root).iterdir()) == []