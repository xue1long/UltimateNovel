"""Tests for ForeshadowLedger (Phase 1 W2)."""
from __future__ import annotations

from pathlib import Path

import pytest

from memory_pkg import (
    ForeshadowLedger,
    SQLiteTimeSeries,
    ThreadState,
    JSONState,
    Thread,
)


@pytest.fixture
def ledger(tmp_path: Path):
    """A ForeshadowLedger backed by tmp_path."""
    state = JSONState(tmp_path / "state.json")
    sqlite = SQLiteTimeSeries(tmp_path / "memory.db")
    return ForeshadowLedger(state=state, sqlite=sqlite, pain_threshold=0.15)


def test_foreshadow_planted_to_building_to_paid(ledger: ForeshadowLedger):
    """A thread moves through the full lifecycle: planted -> building -> paid."""
    t = ledger.plant("t_001", "ch_001", "神秘老人出现", tags=["character", "mystery"])
    assert t.state == ThreadState.PLANTED
    assert t.chapter_planted == "ch_001"
    assert t.chapter_paid is None
    assert t.tags == ["character", "mystery"]

    # Build
    t = ledger.build("t_001", "ch_003")
    assert t.state == ThreadState.BUILDING
    assert t.chapter_planted == "ch_001"  # unchanged

    # Pay
    t = ledger.pay("t_001", "ch_010")
    assert t.state == ThreadState.PAID
    assert t.chapter_paid == "ch_010"
    assert t.chapter_planted == "ch_001"


def test_foreshadow_plant_rejects_duplicate(ledger: ForeshadowLedger):
    """plant() raises ValueError if thread_id already exists."""
    ledger.plant("t_dup", "ch_001", "first")
    with pytest.raises(ValueError, match="already exists"):
        ledger.plant("t_dup", "ch_002", "second")


def test_foreshadow_pay_in_terminal_state_raises(ledger: ForeshadowLedger):
    """Cannot pay/drop a thread already in a terminal state."""
    ledger.plant("t_x", "ch_001", "x")
    ledger.build("t_x", "ch_002")
    ledger.pay("t_x", "ch_005")

    with pytest.raises(ValueError, match="terminal state"):
        ledger.pay("t_x", "ch_010")
    with pytest.raises(ValueError, match="terminal state"):
        ledger.drop("t_x", "ch_010", "too late")


def test_foreshadow_drop_records_reason(ledger: ForeshadowLedger):
    """drop() records the reason in the event log."""
    ledger.plant("t_drop", "ch_001", "to be dropped")
    ledger.build("t_drop", "ch_002")
    t = ledger.drop("t_drop", "ch_003", "plot changed")
    assert t.state == ThreadState.DROPPED

    # Verify the reason is in the event log
    events = ledger.sqlite.list_events(kind="foreshadow_drop")
    assert len(events) == 1
    assert events[0]["payload"].get("reason") == "plot changed"


def test_foreshadow_list_active_excludes_paid_dropped(ledger: ForeshadowLedger):
    """list_active() returns only non-terminal threads."""
    ledger.plant("t_a", "ch_001", "a")
    ledger.plant("t_b", "ch_001", "b")
    ledger.plant("t_c", "ch_001", "c")

    ledger.pay("t_a", "ch_005")
    ledger.drop("t_b", "ch_005", "abandoned")

    active = ledger.list_active()
    active_ids = {t.thread_id for t in active}
    assert active_ids == {"t_c"}


def test_foreshadow_overdue_detection(ledger: ForeshadowLedger):
    """A thread is overdue if it has been active for more than `window` chapters."""
    # Plant at ch_001
    ledger.plant("t_slow", "ch_001", "slow build")
    ledger.build("t_slow", "ch_002")

    # At ch_020, not overdue yet (window=30, distance=19)
    overdue_20 = ledger.list_overdue("ch_020", window=30, auto_flag=False)
    assert overdue_20 == []

    # At ch_040, distance from planted=39 > window=30, so overdue
    overdue_40 = ledger.list_overdue("ch_040", window=30, auto_flag=True)
    assert len(overdue_40) == 1
    assert overdue_40[0].thread_id == "t_slow"

    # And the thread's state is now OVERDUE
    assert ledger.get("t_slow").state == ThreadState.OVERDUE


def test_foreshadow_paid_threads_not_overdue(ledger: ForeshadowLedger):
    """A paid thread is never overdue, even if it was built for many chapters."""
    ledger.plant("t_paid", "ch_001", "paid off later")
    ledger.build("t_paid", "ch_002")
    ledger.pay("t_paid", "ch_100")

    overdue = ledger.list_overdue("ch_200", window=30, auto_flag=False)
    assert overdue == []


def test_foreshadow_overdue_rate_calculation(ledger: ForeshadowLedger):
    """overdue_rate returns overdue / active in window."""
    # 3 active threads, 2 overdue
    ledger.plant("t_a", "ch_001", "a")
    ledger.build("t_a", "ch_001")
    ledger.plant("t_b", "ch_001", "b")
    ledger.build("t_b", "ch_001")
    ledger.plant("t_c", "ch_001", "c")
    ledger.build("t_c", "ch_001")
    # Pay one to keep it out of overdue
    ledger.pay("t_c", "ch_002")

    # At ch_040, all 3 were planted at ch_001 (distance=39 > window=30)
    # Only t_a and t_b are active, both overdue
    rate = ledger.overdue_rate("ch_040", window=30)
    assert rate == pytest.approx(2 / 2)  # 2 overdue / 2 active = 1.0


def test_foreshadow_overdue_rate_zero_when_no_active(ledger: ForeshadowLedger):
    """overdue_rate is 0.0 if no active threads in the window."""
    rate = ledger.overdue_rate("ch_100", window=30)
    assert rate == 0.0


def test_foreshadow_pain_escalation(ledger: ForeshadowLedger):
    """should_escalate_pain returns True when overdue_rate > threshold."""
    # Set up: 1 active overdue thread out of 1 active = 1.0 > 0.15
    ledger.plant("t_urgent", "ch_001", "urgent")
    ledger.build("t_urgent", "ch_001")

    assert ledger.should_escalate_pain("ch_040", window=30) is True


def test_foreshadow_pain_no_escalation_when_below_threshold(ledger: ForeshadowLedger):
    """should_escalate_pain returns False when rate is below threshold.

    10 active threads: 9 recently planted (distance 20 < window 30, not overdue)
    and 1 long-planted (distance 39 > window 30, overdue). Rate = 1/10 = 0.1 < 0.15.
    """
    # Plant 9 at ch_020 (distance 20 from ch_040, within window)
    for i in range(9):
        ledger.plant(f"t_recent_{i}", "ch_020", f"recent {i}")
    # Plant 1 at ch_001 (distance 39, overdue)
    ledger.plant("t_old", "ch_001", "old one")

    # 1 overdue / 10 active = 0.1 < 0.15 → no escalation
    assert ledger.should_escalate_pain("ch_040", window=30) is False


def test_foreshadow_thread_dataclass_serialization():
    """Thread.to_dict / from_dict roundtrip works."""
    t = Thread(
        thread_id="t_test",
        state=ThreadState.BUILDING,
        chapter_planted="ch_005",
        chapter_paid=None,
        chapter_due="ch_020",
        excerpt="test excerpt",
        tags=["a", "b"],
    )
    d = t.to_dict()
    assert d["state"] == "building"
    t2 = Thread.from_dict(d)
    assert t2.state == ThreadState.BUILDING
    assert t2.chapter_due == "ch_020"
    assert t2.tags == ["a", "b"]


def test_foreshadow_get_returns_none_for_missing(ledger: ForeshadowLedger):
    """get() returns None for an unknown thread_id."""
    assert ledger.get("nonexistent") is None
