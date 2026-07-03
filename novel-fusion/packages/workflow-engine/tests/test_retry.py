"""Tests for ``workflow_pkg.retry`` (Phase 1 W3).

These tests lock in the 3-round revise hard cap and the loop's
early-exit semantics. The cap is the single most operationally important
number in L3 — exceeding it can blow the per-task cost budget (parent-repo
``cost.budget.per_task_usd_hard_cap``), and an exhausted loop must surface
to the orchestrator as a ``human_review_packet`` escalation (per
ADR-0003 §4.4).

Covers (per current contract: async ``run_revision_loop(chapter_md, gate, *,
max_rounds)``, sync wrapper ``run_revision_loop_sync``,
:class:`RevisionVerdict` enum, :class:`RevisionResult` with
``ok``/``exhausted``/``blocked``/``chapter_md``/``round``/``history``):

* ``MAX_REVISE_ROUNDS == 3`` — the hard cap
* Clean-on-first-try exits the loop on round 1
* Clean-on-later-round exits with the correct round number
* A gate that never returns CLEAN hits the cap and is marked exhausted
* A gate that returns BLOCK exits immediately with ``blocked=True``
* The cap is **hard** — passing ``max_rounds=99`` is clamped to 3
* Bad gate returns (non-tuple, non-RevisionVerdict, non-str) raise TypeError
* Async gates are awaited transparently
* ``run_revision_loop_sync`` is a thin async-run wrapper
* ``max_rounds=0`` raises ``ValueError``
"""
from __future__ import annotations

import asyncio
from typing import List, Tuple

import pytest

from workflow_pkg import (
    MAX_REVISE_ROUNDS,
    RevisionResult,
    RevisionVerdict,
    run_revision_loop,
    run_revision_loop_sync,
)


# ---------- Hard cap constant -----------------------------------------------

def test_max_revise_rounds_is_three() -> None:
    """The hard cap is exactly 3 rounds (per ADR-0002 §4)."""
    assert MAX_REVISE_ROUNDS == 3


# ---------- Clean exits ------------------------------------------------------

def test_retry_loop_exits_early_on_clean() -> None:
    """A CLEAN verdict on the first round exits the loop immediately."""
    def gate(chapter_md: str, round: int) -> Tuple[RevisionVerdict, str]:
        return (RevisionVerdict.CLEAN, chapter_md)

    result = run_revision_loop_sync("initial draft", gate)

    assert result.ok is True
    assert result.exhausted is False
    assert result.blocked is False
    assert result.chapter_md == "initial draft"
    assert result.round == 1


def test_retry_loop_exits_on_clean_later_round() -> None:
    """A CLEAN verdict on round 2 or 3 exits with the correct round number."""
    call_count = {"n": 0}

    def gate(chapter_md: str, round: int) -> Tuple[RevisionVerdict, str]:
        call_count["n"] += 1
        if round == 2:
            return (RevisionVerdict.CLEAN, f"revised-{round}")
        return (RevisionVerdict.REVISE, f"revised-{round}")

    result = run_revision_loop_sync("initial", gate)

    assert result.ok is True
    assert result.exhausted is False
    assert result.round == 2
    assert result.chapter_md == "revised-2"
    assert call_count["n"] == 2


# ---------- Exhausted (cap hit) ----------------------------------------------

def test_retry_loop_exhausted_after_3_rounds() -> None:
    """A gate that never returns CLEAN hits the 3-round cap and is exhausted."""
    calls: List[int] = []

    def gate(chapter_md: str, round: int) -> Tuple[RevisionVerdict, str]:
        calls.append(round)
        return (RevisionVerdict.REVISE, f"draft-r{round}")

    result = run_revision_loop_sync("v0", gate)

    assert result.ok is False
    assert result.exhausted is True
    assert result.blocked is False
    assert result.round == 3
    assert result.chapter_md == "draft-r3"
    # Gate was called exactly MAX_REVISE_ROUNDS times — no more.
    assert calls == [1, 2, 3]


def test_retry_loop_hard_cap_clamps_max_rounds() -> None:
    """``max_rounds=99`` is clamped to 3; the hard cap is non-negotiable."""
    calls: List[int] = []

    def gate(chapter_md: str, round: int) -> Tuple[RevisionVerdict, str]:
        calls.append(round)
        return (RevisionVerdict.REVISE, chapter_md)

    result = run_revision_loop_sync("v0", gate, max_rounds=99)

    assert result.exhausted is True
    assert result.round == MAX_REVISE_ROUNDS
    assert calls == [1, 2, 3]


# ---------- Blocked (hard error) ---------------------------------------------

def test_retry_loop_blocked_exits_immediately() -> None:
    """A BLOCK verdict exits the loop on the spot (no more rounds)."""
    calls: List[int] = []

    def gate(chapter_md: str, round: int) -> Tuple[RevisionVerdict, str]:
        calls.append(round)
        if round == 2:
            return (RevisionVerdict.BLOCK, f"blocked-at-r{round}")
        return (RevisionVerdict.REVISE, f"draft-r{round}")

    result = run_revision_loop_sync("v0", gate)

    assert result.ok is False
    assert result.blocked is True
    assert result.exhausted is False
    assert result.round == 2
    assert result.chapter_md == "blocked-at-r2"
    # BLOCK exits the loop; gate was called exactly twice.
    assert calls == [1, 2]


# ---------- Async gate path --------------------------------------------------

def test_retry_loop_supports_async_gate() -> None:
    """Async gates are awaited transparently (per async protocol)."""
    async def async_gate(chapter_md: str, round: int) -> Tuple[RevisionVerdict, str]:
        await asyncio.sleep(0)  # yield to event loop
        if round == 3:
            return (RevisionVerdict.CLEAN, f"clean-r{round}")
        return (RevisionVerdict.REVISE, f"revised-r{round}")

    result = asyncio.run(run_revision_loop("v0", async_gate))

    assert result.ok is True
    assert result.round == 3
    assert result.chapter_md == "clean-r3"


# ---------- Bad-input guards -------------------------------------------------

def test_retry_loop_rejects_non_tuple_gate_return() -> None:
    """Gate returning a non-tuple is a programming error; raise TypeError."""
    def bad_gate(chapter_md: str, round: int):  # returns a single value, not a tuple
        return RevisionVerdict.CLEAN

    with pytest.raises(TypeError):
        run_revision_loop_sync("v0", bad_gate)


def test_retry_loop_rejects_non_verdict_first_element() -> None:
    """Gate returning a non-RevisionVerdict first element is rejected."""
    def bad_gate(chapter_md: str, round: int):
        return ("not-a-verdict", chapter_md)

    with pytest.raises(TypeError):
        run_revision_loop_sync("v0", bad_gate)


def test_retry_loop_rejects_non_string_second_element() -> None:
    """Gate returning a non-str chapter is rejected."""
    def bad_gate(chapter_md: str, round: int):
        return (RevisionVerdict.CLEAN, 42)  # int, not str

    with pytest.raises(TypeError):
        run_revision_loop_sync("v0", bad_gate)


def test_retry_loop_rejects_zero_max_rounds() -> None:
    """``max_rounds=0`` is a programming error; raise ValueError."""
    def gate(chapter_md: str, round: int):
        return (RevisionVerdict.CLEAN, chapter_md)

    with pytest.raises(ValueError):
        run_revision_loop_sync("v0", gate, max_rounds=0)


def test_retry_loop_rejects_negative_max_rounds() -> None:
    """``max_rounds=-1`` is a programming error; raise ValueError."""
    def gate(chapter_md: str, round: int):
        return (RevisionVerdict.CLEAN, chapter_md)

    with pytest.raises(ValueError):
        run_revision_loop_sync("v0", gate, max_rounds=-1)


# ---------- History tracking -------------------------------------------------

def test_retry_loop_records_full_history() -> None:
    """Every round is logged in ``result.history`` with round + verdict."""
    def gate(chapter_md: str, round: int):
        if round == 2:
            return (RevisionVerdict.BLOCK, "blocked")
        return (RevisionVerdict.REVISE, f"r{round}")

    result = run_revision_loop_sync("v0", gate)

    assert [h["round"] for h in result.history] == [1, 2]
    assert [h["verdict"] for h in result.history] == ["revise", "block"]
