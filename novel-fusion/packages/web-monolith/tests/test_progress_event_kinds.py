"""V1.8 / ADR-0024 §6 — ProgressEvent new kinds validation.

The V1.7 four-kind contract is preserved unchanged (commit/revise/gate/failed).
V1.8 adds six ADDITIVE publishing-pipeline kinds (chapter-rendered, pdf-exported,
epub-built, mp3-synthesized, cover-fetched, scheduler-tick).  The round bound
(1..3) only applies to revise events.

These tests are stdlib-only — they exercise the dataclass + helper without
spinning up FastAPI or a real EventBus.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_PKG_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_PKG_ROOT / "src"))


def test_progress_event_accepts_v17_kinds():
    """V1.7 contract — the 4 canonical kinds still validate."""
    from web_monolith.ws import ProgressEvent

    for kind in ("commit", "revise", "gate", "failed"):
        ev = ProgressEvent(kind=kind, project_id="proj-001", chapter_id="ch_005")
        assert ev.kind == kind
        # Round is None by default — fine for non-revise kinds.
        assert ev.round is None


def test_progress_event_revise_round_bound_1_to_3():
    """V1.7 contract — ``revise`` enforces the 1..3 round cap from ADR-0003."""
    from web_monolith.ws import ProgressEvent

    # Valid
    for r in (1, 2, 3):
        ev = ProgressEvent(kind="revise", project_id="proj-001",
                           chapter_id="ch_005", round=r)
        assert ev.round == r

    # Out-of-range — must raise.
    with pytest.raises(ValueError, match="round must be in 1..3"):
        ProgressEvent(kind="revise", project_id="proj-001",
                      chapter_id="ch_005", round=0)
    with pytest.raises(ValueError, match="round must be in 1..3"):
        ProgressEvent(kind="revise", project_id="proj-001",
                      chapter_id="ch_005", round=4)


def test_progress_event_round_rejected_for_commit_kind():
    """V1.7 contract — ``round`` only allowed on ``revise``."""
    from web_monolith.ws import ProgressEvent

    with pytest.raises(ValueError, match="may only be set when kind == 'revise'"):
        ProgressEvent(kind="commit", project_id="proj-001",
                      chapter_id="ch_005", round=1)


def test_progress_event_accepts_v18_publishing_kinds():
    """V1.8 / ADR-0024 §6 — 6 new publishing kinds validate."""
    from web_monolith.ws import ProgressEvent

    new_kinds = (
        "chapter-rendered",
        "pdf-exported",
        "epub-built",
        "mp3-synthesized",
        "cover-fetched",
        "scheduler-tick",
    )
    for kind in new_kinds:
        ev = ProgressEvent(
            kind=kind, project_id="proj-001", chapter_id="*",
            payload={"test": True},
        )
        assert ev.kind == kind
        assert ev.payload == {"test": True}
        # Publishing kinds never carry ``round`` — set to None silently.
        assert ev.round is None


def test_progress_event_v18_round_arg_silently_dropped():
    """V1.8 / ADR-0024 §6 — round passed for publishing kinds is ignored.

    Permissive design: keeps call sites from needing kind-specific branches.
    """
    from web_monolith.ws import ProgressEvent

    ev = ProgressEvent(
        kind="pdf-exported", project_id="p", chapter_id="c",
        payload={"x": 1}, round=2,
    )
    assert ev.round is None  # silently normalised to None


def test_progress_event_rejects_unknown_kind():
    """V1.7+V1.8 — unknown kinds raise ValueError with the full allow-list."""
    from web_monolith.ws import ProgressEvent

    with pytest.raises(ValueError, match="must be one of"):
        ProgressEvent(kind="nonsense", project_id="p", chapter_id="c")


def test_emit_publishing_event_logs_and_returns_zero_when_bus_unreachable(monkeypatch, caplog):
    """V1.8 — emit_publishing_event MUST NOT raise when web_monolith is
    unreachable (publishing package used standalone)."""
    import logging

    from web_monolith.ws import emit_publishing_event

    # Force the inner helper to fail by making get_event_bus raise.
    import web_monolith.ws.progress as progress_mod
    monkeypatch.setattr(progress_mod, "get_event_bus",
                        lambda: (_ for _ in ()).throw(RuntimeError("no bus")))

    # Function should swallow the error and return 0.
    result = emit_publishing_event(
        "pdf-exported", "proj-001", "ch_005",
        payload={"volume_count": 1, "output_dir": "/tmp/out", "total_chapters": 5},
    )
    assert result == 0


def test_emit_publishing_event_rejects_unknown_kind(monkeypatch, caplog):
    """V1.8 — emit_publishing_event logs + returns 0 on unknown kind."""
    import logging

    from web_monolith.ws import emit_publishing_event

    with caplog.at_level(logging.WARNING, logger="web_monolith.ws.progress"):
        result = emit_publishing_event("garbage-kind", "p", "c", payload={})
    assert result == 0
    assert any("rejected event kind" in rec.message for rec in caplog.records)


def test_emit_publishing_event_round_trips_via_inproc_bus(monkeypatch):
    """V1.8 — happy path: emit_publishing_event builds a ProgressEvent
    and pushes it through a real in-process EventBus."""
    import asyncio

    from web_monolith.ws import ProgressEvent, emit_publishing_event, get_event_bus
    from web_monolith.ws.progress import EventBus

    # Swap the singleton with a fresh in-memory bus for hermetic assertions.
    bus = EventBus()
    monkeypatch.setattr("web_monolith.ws.progress._BUS", bus)
    # Also patch the public getter so _publish_publishing_sync uses our bus.
    monkeypatch.setattr("web_monolith.ws.progress.get_event_bus", lambda: bus)

    received: list[ProgressEvent] = []

    async def _subscribe_then_publish():
        q = await bus.subscribe("proj-001", "*")
        # emit_publishing_event runs sync — call it directly, then drain.
        emit_publishing_event(
            "pdf-exported", "proj-001", "*",
            payload={"volume_count": 1, "output_dir": "/x", "total_chapters": 3},
        )
        # Give the sync publish path a moment to land in the queue.
        try:
            ev = await asyncio.wait_for(q.get(), timeout=1.0)
            received.append(ev)
        finally:
            await bus.unsubscribe("proj-001", "*", q)

    asyncio.run(_subscribe_then_publish())

    assert len(received) == 1
    assert received[0].kind == "pdf-exported"
    assert received[0].project_id == "proj-001"
    assert received[0].chapter_id == "*"
    assert received[0].payload["volume_count"] == 1
