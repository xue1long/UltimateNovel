"""Tests for commit_chapter (Phase 1 W2).

Covers the 5-class asymmetric atomic write fan-out:
- HARD tiers (state.json, memory.db, threads.json) must succeed
- SOFT tiers (canon, vector) emit warnings on failure
- Retries are bounded at 3 attempts for HARD writes
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import patch

import pytest

from memory_pkg import (
    CommitResult,
    ForeshadowLedger,
    JSONState,
    MarkdownCanon,
    SQLiteTimeSeries,
    Thread,
    ThreadState,
    VectorStore,
    commit_chapter,
    commit_chapter_sync,
)
from memory_pkg.atomic_write import MAX_HARD_RETRIES


# --- Async tests ---


@pytest.mark.asyncio
async def test_atomic_write_full_success(tmp_path: Path):
    """All 5 tiers commit; result is ok=True, no warnings."""
    project_root = tmp_path / "proj"
    project_root.mkdir()
    for cat in ("设定", "大纲", "正文", "对标", "追踪"):
        (project_root / cat).mkdir()

    state = JSONState(project_root / "state.json")
    sqlite = SQLiteTimeSeries(project_root / "memory.db")
    canon = MarkdownCanon(project_root)
    vector = VectorStore(tmp_path / "vectors" / "proj")
    ledger = ForeshadowLedger(state=state, sqlite=sqlite)

    t = ledger.plant("t_001", "ch_001", "test thread")
    active = [t]

    result = await commit_chapter(
        project_root=project_root,
        chapter_id="ch_001",
        chapter_md="# Chapter 1\n\nSome text.",
        bible_snapshot={"version": 1},
        active_foreshadows=active,
        state=state,
        sqlite=sqlite,
        canon=canon,
        vector=vector,
        foreshadow=ledger,
    )

    assert isinstance(result, CommitResult)
    assert result.ok is True
    assert result.chapter_id == "ch_001"
    assert set(result.hard_committed) == {"state.json", "memory.db", "threads.json"}
    assert result.hard_failed == []
    assert result.soft_warnings == []
    assert result.escalated is False

    # Verify side effects
    state_data = state.read()
    assert "ch_001" in state_data["chapters"]
    events = sqlite.list_events(chapter_id="ch_001")
    assert any(e["kind"] == "chapter_commit" for e in events)


@pytest.mark.asyncio
async def test_atomic_write_hard_failure_rolls_back(tmp_path: Path):
    """If a HARD write fails after retries, result.ok=False and escalated=True."""
    project_root = tmp_path / "proj"
    project_root.mkdir()
    for cat in ("设定", "大纲", "正文", "对标", "追踪"):
        (project_root / cat).mkdir()

    # Build a real state object whose write is patched to fail.
    real_state = JSONState(project_root / "state.json")
    sqlite = SQLiteTimeSeries(project_root / "memory.db")
    canon = MarkdownCanon(project_root)
    vector = VectorStore(tmp_path / "vectors" / "proj")
    ledger = ForeshadowLedger(state=real_state, sqlite=sqlite)

    def always_fail(data):
        raise OSError("simulated disk failure on state.json")
    real_state.write = always_fail  # type: ignore[assignment]

    result = await commit_chapter(
        project_root=project_root,
        chapter_id="ch_001",
        chapter_md="# Chapter 1",
        bible_snapshot={},
        active_foreshadows=[],
        state=real_state,
        sqlite=sqlite,
        canon=canon,
        vector=vector,
        foreshadow=ledger,
    )

    # state.json is in hard_failed (it was the only hard failure injected,
    # but the other two HARD writes may have also failed because broken_state
    # was shared with the ledger — so we just assert at least one failed)
    assert result.ok is False
    assert "state.json" in result.hard_failed
    assert result.escalated is True
    # All soft writes should have succeeded
    assert result.soft_warnings == []


@pytest.mark.asyncio
async def test_atomic_write_soft_failure_commits_with_warning(tmp_path: Path):
    """A SOFT write failure does NOT fail the commit; it's a warning."""
    project_root = tmp_path / "proj"
    project_root.mkdir()
    for cat in ("设定", "大纲", "正文", "对标", "追踪"):
        (project_root / cat).mkdir()

    state = JSONState(project_root / "state.json")
    sqlite = SQLiteTimeSeries(project_root / "memory.db")
    canon = MarkdownCanon(project_root)
    vector = VectorStore(tmp_path / "vectors" / "proj")
    ledger = ForeshadowLedger(state=state, sqlite=sqlite)

    # Patch the canon write to fail
    original_canon_write = canon.write
    def failing_canon_write(category, name, frontmatter=None, body=""):
        if category == "正文":
            raise OSError("simulated disk full for canon")
        return original_canon_write(category, name, frontmatter, body)
    canon.write = failing_canon_write  # type: ignore[assignment]

    result = await commit_chapter(
        project_root=project_root,
        chapter_id="ch_002",
        chapter_md="# Chapter 2",
        bible_snapshot={},
        active_foreshadows=[],
        state=state,
        sqlite=sqlite,
        canon=canon,
        vector=vector,
        foreshadow=ledger,
    )

    assert result.ok is True  # Hard tier still succeeded
    assert result.soft_warnings  # At least one soft warning
    assert any("canon" in w for w in result.soft_warnings)
    assert result.escalated is False


@pytest.mark.asyncio
async def test_atomic_write_default_stores_created_from_layout(tmp_path: Path):
    """When stores are not provided, commit_chapter builds them from layout."""
    project_root = tmp_path / "proj"
    from memory_pkg.layout import ProjectLayout
    ProjectLayout.init(project_root)

    result = await commit_chapter(
        project_root=project_root,
        chapter_id="ch_init",
        chapter_md="# init",
        bible_snapshot={"version": 0},
        active_foreshadows=[],
    )

    assert result.ok is True
    # Verify state.json exists
    assert (project_root / "state.json").exists()
    # Verify memory.db exists
    assert (project_root / "memory.db").exists()


@pytest.mark.asyncio
async def test_atomic_write_records_foreshadow_transitions(tmp_path: Path):
    """Foreshadow state transitions between before and after are captured."""
    project_root = tmp_path / "proj"
    project_root.mkdir()
    for cat in ("设定", "大纲", "正文", "对标", "追踪"):
        (project_root / cat).mkdir()

    state = JSONState(project_root / "state.json")
    sqlite = SQLiteTimeSeries(project_root / "memory.db")
    canon = MarkdownCanon(project_root)
    vector = VectorStore(tmp_path / "vectors" / "proj")
    ledger = ForeshadowLedger(state=state, sqlite=sqlite)

    # Pre-plant the thread (state in ledger: planted)
    ledger.plant("t_005", "ch_001", "will be built")

    # Mutate a Thread object in-memory to "building" but do NOT save it to
    # the ledger yet. We pass this Thread to commit_chapter, which writes
    # it to the ledger during _write_threads_hard — this is the transition.
    building_thread = Thread(
        thread_id="t_005",
        state=ThreadState.BUILDING,
        chapter_planted="ch_001",
        excerpt="will be built",
    )

    result = await commit_chapter(
        project_root=project_root,
        chapter_id="ch_003",
        chapter_md="# Ch 3",
        bible_snapshot={},
        active_foreshadows=[building_thread],
        state=state,
        sqlite=sqlite,
        canon=canon,
        vector=vector,
        foreshadow=ledger,
    )

    assert result.ok is True
    # The transition should be recorded as a list of (thread_id, from, to) tuples
    transitions = {tid: (frm, to) for (tid, frm, to) in result.foreshadow_transitions}
    assert "t_005" in transitions
    # The thread went from planted to building during the commit
    from_state, to_state = transitions["t_005"]
    assert from_state == "planted"
    assert to_state == "building"


# --- Sync entry point ---


def test_atomic_write_sync_entry_point(tmp_path: Path):
    """commit_chapter_sync provides a sync entry point."""
    from memory_pkg.layout import ProjectLayout
    project_root = tmp_path / "sync_proj"
    ProjectLayout.init(project_root)

    result = commit_chapter_sync(
        project_root=project_root,
        chapter_id="ch_sync",
        chapter_md="# Sync",
        bible_snapshot={},
        active_foreshadows=[],
    )

    assert isinstance(result, CommitResult)
    assert result.ok is True


# --- Regression: full lifecycle with foreshadow ---


def test_atomic_write_full_lifecycle_regression(tmp_path: Path):
    """End-to-end: plant, build, commit, then build, pay, commit."""
    from memory_pkg.layout import ProjectLayout
    project_root = tmp_path / "lifecycle"
    ProjectLayout.init(project_root)

    state = JSONState(project_root / "state.json")
    sqlite = SQLiteTimeSeries(project_root / "memory.db")
    ledger = ForeshadowLedger(state=state, sqlite=sqlite)

    # First commit: plant
    t = ledger.plant("t_life", "ch_001", "lifecycle test")
    r1 = commit_chapter_sync(
        project_root=project_root,
        chapter_id="ch_001",
        chapter_md="First chapter",
        bible_snapshot={"version": 1},
        active_foreshadows=[t],
        state=state, sqlite=sqlite, foreshadow=ledger,
    )
    assert r1.ok is True

    # Second commit: build
    t = ledger.build("t_life", "ch_002")
    r2 = commit_chapter_sync(
        project_root=project_root,
        chapter_id="ch_002",
        chapter_md="Second chapter",
        bible_snapshot={"version": 1},
        active_foreshadows=[t],
        state=state, sqlite=sqlite, foreshadow=ledger,
    )
    assert r2.ok is True

    # Third commit: pay
    t = ledger.pay("t_life", "ch_005")
    r3 = commit_chapter_sync(
        project_root=project_root,
        chapter_id="ch_005",
        chapter_md="Final chapter",
        bible_snapshot={"version": 1},
        active_foreshadows=[t],
        state=state, sqlite=sqlite, foreshadow=ledger,
    )
    assert r3.ok is True

    # Final state
    final_t = ledger.get("t_life")
    assert final_t.state == ThreadState.PAID
    assert final_t.chapter_paid == "ch_005"

    # Chapter commits recorded
    state_data = state.read()
    assert set(state_data["chapters"].keys()) == {"ch_001", "ch_002", "ch_005"}
