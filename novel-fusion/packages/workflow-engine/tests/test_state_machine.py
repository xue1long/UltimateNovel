"""Tests for ``workflow_pkg.state_machine`` (Phase 1 W3).

These tests lock in the 11-state contract documented in
``docs/adr/0002-novel-fusion-phase1-implementation.md`` §4 and the public
schema in ``fusion-manifest.json`` (the ``public_api.input_schema.to`` enum
+ ``public_api.error_schema.code`` 'invalid_transition').

Covers:

* 11 states exist with the exact string values declared in the manifest
* The happy path: ``DRAFT -> ... -> COMMITTED -> ARCHIVED``
* No-skip doctrine: e.g. ``DRAFT -> COMMITTED`` is illegal
* No-reverse-rollback doctrine: ``COMMITTED -> DRAFTED`` is illegal
  (only ``REDO`` and ``ARCHIVED`` are valid post-commit targets)
* Terminal states: ``ARCHIVED`` and ``FAILED`` have no outbound edges
* ``REDO`` is the bounded-loop edge (back to ``DRAFTED``, not to earlier)
* ``REVISED`` and ``QUALITY_GATED`` are the only pre-commit states
* ``transition()`` raises ``InvalidTransitionError`` on illegal edges
* ``transition()`` returns the new state on success
"""
from __future__ import annotations

import pytest

from workflow_pkg import (
    LEGAL_TRANSITIONS,
    PRE_COMMIT_STATES,
    InvalidTransitionError,
    WorkflowState,
    can_commit_from,
    is_terminal,
    legal_targets_of,
    transition,
)


# ---------- 11-state contract ------------------------------------------------

def test_eleven_states_exist() -> None:
    """V1.4: The contract declares exactly 13 WorkflowState members
    (11 from Phase 1 W3 + SELF_REVIEW + CRITIC_REVIEW for devloop)."""
    assert len(WorkflowState) == 13


def test_state_string_values_match_fusion_manifest() -> None:
    """State string values MUST match ``fusion-manifest.json`` public_api.to enum."""
    expected = {
        "draft", "outline", "bible", "planted", "drafted", "revised",
        "self_review", "critic_review",  # V1.4 devloop states
        "quality_gated", "committed", "redo", "archived", "failed",
    }
    actual = {s.value for s in WorkflowState}
    assert actual == expected


def test_state_string_inheritance_serialization() -> None:
    """``str(WorkflowState.X)`` round-trips cleanly for log / JSON output."""
    assert WorkflowState.DRAFT == "draft"
    assert WorkflowState.QUALITY_GATED == "quality_gated"
    # str-Enum mixin allows comparison against the raw string
    assert WorkflowState.ARCHIVED in {"archived", "failed"}


# ---------- Happy path -------------------------------------------------------

def test_legal_transitions_full_path() -> None:
    """V1.4: ``DRAFT -> ... -> SELF_REVIEW -> CRITIC_REVIEW -> QUALITY_GATED -> COMMITTED -> ARCHIVED`` is the full happy path."""
    happy_path = [
        WorkflowState.DRAFT,
        WorkflowState.OUTLINE,
        WorkflowState.BIBLE,
        WorkflowState.PLANTED,
        WorkflowState.DRAFTED,
        WorkflowState.REVISED,
        WorkflowState.SELF_REVIEW,
        WorkflowState.CRITIC_REVIEW,
        WorkflowState.QUALITY_GATED,
        WorkflowState.COMMITTED,
        WorkflowState.ARCHIVED,
    ]
    for src, dst in zip(happy_path, happy_path[1:]):
        # Each step is a legal edge
        assert dst in LEGAL_TRANSITIONS[src], (
            f"happy path broken: {src.value} -> {dst.value} not in legal set"
        )
        # And the transition() helper accepts it
        assert transition(src, dst) is dst


def test_transition_returns_new_state() -> None:
    """``transition()`` returns the target state on success."""
    result = transition(WorkflowState.DRAFT, WorkflowState.OUTLINE)
    assert result is WorkflowState.OUTLINE


# ---------- No-skip doctrine -------------------------------------------------

def test_illegal_transition_rejected_skip_states() -> None:
    """Skipping intermediate states is rejected (no-skip doctrine)."""
    # DRAFT -> COMMITTED skips 6 states; must raise.
    with pytest.raises(InvalidTransitionError) as exc_info:
        transition(WorkflowState.DRAFT, WorkflowState.COMMITTED)
    assert exc_info.value.frm is WorkflowState.DRAFT
    assert exc_info.value.to is WorkflowState.COMMITTED


def test_illegal_transition_reversed_completed() -> None:
    """Reverse roll-back from a later state is rejected (no-reverse doctrine)."""
    # COMMITTED -> DRAFTED is reverse; not in legal_targets_of(COMMITTED).
    assert WorkflowState.DRAFTED not in LEGAL_TRANSITIONS[WorkflowState.COMMITTED]
    with pytest.raises(InvalidTransitionError):
        transition(WorkflowState.COMMITTED, WorkflowState.DRAFTED)


def test_illegal_transition_from_terminal() -> None:
    """Terminal states have no outbound edges; any transition raises."""
    for terminal in (WorkflowState.ARCHIVED, WorkflowState.FAILED):
        for target in WorkflowState:
            with pytest.raises(InvalidTransitionError):
                transition(terminal, target)
        assert is_terminal(terminal)
        assert legal_targets_of(terminal) == frozenset()


# ---------- REDO loop boundary ----------------------------------------------

def test_redo_loops_back_to_drafted_not_earlier() -> None:
    """``REDO`` is the bounded loop edge; it MUST go back to DRAFTED, not earlier."""
    assert WorkflowState.DRAFTED in LEGAL_TRANSITIONS[WorkflowState.REDO]
    # And NOT to any state earlier than DRAFTED in the happy path
    earlier = {
        WorkflowState.DRAFT, WorkflowState.OUTLINE, WorkflowState.BIBLE,
        WorkflowState.PLANTED,
    }
    assert not (earlier & LEGAL_TRANSITIONS[WorkflowState.REDO])


def test_revised_can_quality_gate() -> None:
    """``REVISED -> QUALITY_GATED`` is the gate-pass happy path."""
    assert WorkflowState.QUALITY_GATED in LEGAL_TRANSITIONS[WorkflowState.REVISED]


def test_revised_can_redo_for_redo_loop() -> None:
    """``REVISED -> REDO`` allows the bounded redo loop to fire from REVISED."""
    assert WorkflowState.REDO in LEGAL_TRANSITIONS[WorkflowState.REVISED]


# ---------- Pre-commit guard (CHAPTER_COMMIT protocol) -----------------------

def test_only_pre_commit_states_can_reach_committed() -> None:
    """``COMMITTED`` inbound set is exactly ``{REVISED, QUALITY_GATED}``.

    The CHAPTER_COMMIT protocol requires the chapter to be in a pre-commit
    state (REVISED or QUALITY_GATED) before issuing a commit. No earlier
    state — DRAFT, OUTLINE, BIBLE, PLANTED, DRAFTED — has a direct edge to
    COMMITTED; this is the no-skip doctrine guard.
    """
    inbound_to_committed = {
        src for src, targets in LEGAL_TRANSITIONS.items()
        if WorkflowState.COMMITTED in targets
    }
    assert inbound_to_committed == {WorkflowState.REVISED, WorkflowState.CRITIC_REVIEW, WorkflowState.QUALITY_GATED}


def test_pre_commit_states_hold_both_revised_and_quality_gated() -> None:
    """V1.4: ``PRE_COMMIT_STATES`` is ``{QUALITY_GATED, CRITIC_REVIEW, REVISED}``.

    - QUALITY_GATED: normal happy path after passing both reviews.
    - CRITIC_REVIEW: degraded commit when critic_review exhausts retries.
    - REVISED: degraded commit when both review stages exhaust retries
      and the orchestrator falls back through REVISED.
    """
    assert PRE_COMMIT_STATES == frozenset(
        {WorkflowState.QUALITY_GATED, WorkflowState.CRITIC_REVIEW, WorkflowState.REVISED}
    )
    # And the helper agrees
    assert can_commit_from(WorkflowState.QUALITY_GATED) is True
    assert can_commit_from(WorkflowState.CRITIC_REVIEW) is True
    assert can_commit_from(WorkflowState.REVISED) is True
    assert can_commit_from(WorkflowState.DRAFTED) is False
    assert can_commit_from(WorkflowState.OUTLINE) is False
    assert can_commit_from(WorkflowState.SELF_REVIEW) is False


def test_failed_is_terminal() -> None:
    """``FAILED`` is a terminal state; nothing can transition out of it."""
    assert is_terminal(WorkflowState.FAILED)
    assert legal_targets_of(WorkflowState.FAILED) == frozenset()
    for target in WorkflowState:
        with pytest.raises(InvalidTransitionError):
            transition(WorkflowState.FAILED, target)


def test_archived_is_terminal() -> None:
    """``ARCHIVED`` is a terminal state."""
    assert is_terminal(WorkflowState.ARCHIVED)
    assert legal_targets_of(WorkflowState.ARCHIVED) == frozenset()


# ---------- Module surface ---------------------------------------------------

def test_all_workflow_state_members_are_strings() -> None:
    """All states are string-valued enums (for JSON serialization)."""
    for state in WorkflowState:
        assert isinstance(state.value, str)
        # str-Enum mixin: the .value is the canonical string form for JSON.
        assert state.value in {
            "draft", "outline", "bible", "planted", "drafted", "revised",
            "self_review", "critic_review",  # V1.4
            "quality_gated", "committed", "redo", "archived", "failed",
        }
        # The enum member compares equal to its string value (str-mixin).
        assert state == state.value
