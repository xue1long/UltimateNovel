"""Tests for SQLiteTimeSeries (Phase 1 W2)."""
from __future__ import annotations

import time
from pathlib import Path

import pytest

from memory_pkg import SQLiteTimeSeries


def test_sqlite_append_event_and_list(tmp_path: Path):
    """append_event stores an event, list_events retrieves it."""
    db_path = tmp_path / "memory.db"
    ts = SQLiteTimeSeries(db_path)

    eid = ts.append_event(
        kind="chapter_commit",
        chapter_id="ch_001",
        payload={"length": 1234, "title": "第一章"},
    )
    assert isinstance(eid, int) and eid > 0

    events = ts.list_events()
    assert len(events) == 1
    assert events[0]["kind"] == "chapter_commit"
    assert events[0]["chapter_id"] == "ch_001"
    assert events[0]["payload"] == {"length": 1234, "title": "第一章"}


def test_sqlite_list_events_filtered_by_chapter(tmp_path: Path):
    """list_events(chapter_id=...) filters correctly."""
    ts = SQLiteTimeSeries(tmp_path / "memory.db")
    ts.append_event("chapter_commit", "ch_001", {"v": 1})
    ts.append_event("chapter_commit", "ch_002", {"v": 2})
    ts.append_event("chapter_commit", "ch_002", {"v": 3})

    ch1 = ts.list_events(chapter_id="ch_001")
    ch2 = ts.list_events(chapter_id="ch_002")
    assert len(ch1) == 1
    assert len(ch2) == 2
    assert all(e["chapter_id"] == "ch_002" for e in ch2)


def test_sqlite_list_events_filtered_by_kind(tmp_path: Path):
    """list_events(kind=...) filters correctly."""
    ts = SQLiteTimeSeries(tmp_path / "memory.db")
    ts.append_event("chapter_commit", "ch_001", {})
    ts.append_event("foreshadow_plant", "ch_001", {"tid": "t1"})
    ts.append_event("foreshadow_pay", "ch_005", {"tid": "t1"})

    plants = ts.list_events(kind="foreshadow_plant")
    assert len(plants) == 1
    assert plants[0]["payload"]["tid"] == "t1"


def test_sqlite_upsert_and_list_threads(tmp_path: Path):
    """upsert_thread + list_threads work together."""
    ts = SQLiteTimeSeries(tmp_path / "memory.db")
    ts.upsert_thread("t_001", "planted", "ch_001")
    ts.upsert_thread("t_002", "building", "ch_002")

    threads = ts.list_threads()
    assert len(threads) == 2
    ids = {t["thread_id"] for t in threads}
    assert ids == {"t_001", "t_002"}


def test_sqlite_upsert_updates_existing(tmp_path: Path):
    """upsert_thread updates an existing thread's state."""
    ts = SQLiteTimeSeries(tmp_path / "memory.db")
    ts.upsert_thread("t_001", "planted", "ch_001")
    ts.upsert_thread("t_001", "building", "ch_002")
    ts.upsert_thread("t_001", "paid", "ch_005")

    threads = ts.list_threads(state="paid")
    assert len(threads) == 1
    assert threads[0]["thread_id"] == "t_001"
    assert threads[0]["chapter_id"] == "ch_005"


def test_sqlite_list_threads_filtered_by_state(tmp_path: Path):
    """list_threads(state=...) filters correctly."""
    ts = SQLiteTimeSeries(tmp_path / "memory.db")
    ts.upsert_thread("t_a", "planted", "ch_001")
    ts.upsert_thread("t_b", "building", "ch_002")
    ts.upsert_thread("t_c", "paid", "ch_005")

    paid = ts.list_threads(state="paid")
    assert len(paid) == 1
    assert paid[0]["thread_id"] == "t_c"


def test_sqlite_persistence_across_instances(tmp_path: Path):
    """Data persists when we open a new SQLiteTimeSeries instance."""
    db_path = tmp_path / "memory.db"
    ts1 = SQLiteTimeSeries(db_path)
    ts1.append_event("chapter_commit", "ch_001", {"v": 1})

    # Reopen
    ts2 = SQLiteTimeSeries(db_path)
    events = ts2.list_events()
    assert len(events) == 1
    assert events[0]["chapter_id"] == "ch_001"


def test_sqlite_get_thread_and_delete(tmp_path: Path):
    """get_thread returns single thread; delete_thread removes it."""
    ts = SQLiteTimeSeries(tmp_path / "memory.db")
    ts.upsert_thread("t_001", "planted", "ch_001")
    assert ts.get_thread("t_001") is not None
    assert ts.get_thread("nonexistent") is None

    deleted = ts.delete_thread("t_001")
    assert deleted is True
    assert ts.get_thread("t_001") is None

    # Deleting again returns False
    assert ts.delete_thread("t_001") is False
