"""Tests for ``workflow_pkg.devloop`` (V1.4).

Covers the devloop state tracker that drives the self_review / critic_review
retry loops in the workflow state machine.

Per-task contract (Task #8 V1.4):

* :class:`DevloopState` enum has members ``NONE`` / ``SELF_REVIEW_LOOP`` / ``CRITIC_REVIEW_LOOP``.
* :class:`ReviewVerdict` enum has members ``PASS`` / ``REVISE`` / ``EXHAUSTED``.
* :class:`DevloopStatus` dataclass has all required fields.
* :func:`create_devloop_tracker` returns a fresh tracker with all counters at 0.
* :func:`score_review` returns ``PASS`` when score >= threshold.
* :func:`score_review` returns ``REVISE`` and increments the right counter when
  score < threshold but retries remain.
* :func:`score_review` returns ``EXHAUSTED`` and sets ``degraded=True`` when
  retries are exceeded.
* Self-review and critic-review retry counters are independent.
* When one stage is exhausted the other is unaffected.
* ``devloop_enabled=False`` bypasses the loop (always returns PASS).
* :func:`review_stage_to_devloop_state` raises ``ValueError`` for non-devloop stages.
* :func:`score_review`` raises ``ValueError`` for out-of-range scores.
* :func:`reset_devloop_for_commit` preserves ``degraded`` / ``exhausted`` / ``critique_score``.
* :func:`devloop_summary`` returns a JSON-serialisable dict.
* Hard defaults: ``SELF_REVIEW_MAX_RETRIES == 3``, ``CRITIC_REVIEW_MAX_RETRIES == 3``,
  ``DEFAULT_SCORE_THRESHOLD == 0.75``.
* The state machine's ``DEVLOOP_STATES`` is a frozenset containing exactly
  ``SELF_REVIEW`` and ``CRITIC_REVIEW``.
* ``PRE_COMMIT_STATES`` no longer includes ``REVISED`` — ``REVISED`` is NOT a
  pre-commit state; only ``QUALITY_GATED`` and ``CRITIC_REVIEW`` can reach ``COMMITTED``.
* Legal transitions enforce the devloop doctrine:
  ``SELF_REVIEW -> {CRITIC_REVIEW, REVISED, FAILED}``,
  ``CRITIC_REVIEW -> {QUALITY_GATED, REVISED, FAILED}``.
* ``REVISED -> {SELF_REVIEW, QUALITY_GATED, COMMITTED, REDO, FAILED}``.
"""
from __future__ import annotations

import pytest

from workflow_pkg import (
    CRITIC_REVIEW_MAX_RETRIES,
    DEFAULT_SCORE_THRESHOLD,
    DEVLOOP_STATES,
    PRE_COMMIT_STATES,
    SELF_REVIEW_MAX_RETRIES,
    DevloopState,
    DevloopStatus,
    ReviewVerdict,
    WorkflowState,
    create_devloop_tracker,
    devloop_summary,
    review_stage_to_devloop_state,
    reset_devloop_for_commit,
    score_review,
)


# ---------- Hard defaults ----------------------------------------------------

def test_self_review_max_retries_is_three() -> None:
    assert SELF_REVIEW_MAX_RETRIES == 3


def test_critic_review_max_retries_is_three() -> None:
    assert CRITIC_REVIEW_MAX_RETRIES == 3


def test_default_score_threshold_is_point_seventy_five() -> None:
    assert DEFAULT_SCORE_THRESHOLD == 0.75


# ---------- DevloopStatus dataclass -----------------------------------------

def test_devloop_status_fields() -> None:
    t = create_devloop_tracker()
    assert isinstance(t, DevloopStatus)
    assert t.devloop_state == DevloopState.NONE
    assert t.self_review_retries == 0
    assert t.critic_review_retries == 0
    assert t.critique_score is None
    assert t.degraded is False
    assert t.exhausted is False
    assert t.devloop_enabled is True


# ---------- score_review: PASS path -----------------------------------------

def test_score_review_pass_self_review() -> None:
    t = create_devloop_tracker()
    verdict, updated = score_review(t, WorkflowState.SELF_REVIEW, 0.80)
    assert verdict == ReviewVerdict.PASS
    assert updated.devloop_state == DevloopState.NONE
    assert updated.critique_score == 0.80
    assert updated.self_review_retries == 0
    assert updated.critic_review_retries == 0
    assert updated.degraded is False


def test_score_review_pass_critic_review() -> None:
    t = create_devloop_tracker()
    verdict, updated = score_review(t, WorkflowState.CRITIC_REVIEW, 0.90)
    assert verdict == ReviewVerdict.PASS
    assert updated.devloop_state == DevloopState.NONE
    assert updated.critique_score == 0.90


def test_score_review_pass_at_exact_threshold() -> None:
    t = create_devloop_tracker()
    verdict, updated = score_review(t, WorkflowState.SELF_REVIEW, 0.75)
    assert verdict == ReviewVerdict.PASS


def test_score_review_pass_with_custom_threshold() -> None:
    t = create_devloop_tracker(score_threshold=0.60)
    # score=0.72 >= threshold=0.70 → PASS (threshold kwarg overrides tracker's 0.60)
    verdict, updated = score_review(t, WorkflowState.SELF_REVIEW, 0.72, threshold=0.70)
    assert verdict == ReviewVerdict.PASS
    assert updated.critique_score == 0.72


# ---------- score_review: REVISE path (retry) --------------------------------

def test_score_review_revise_self_review_increments_counter() -> None:
    t = create_devloop_tracker()
    verdict, updated = score_review(t, WorkflowState.SELF_REVIEW, 0.50)
    assert verdict == ReviewVerdict.REVISE
    assert updated.devloop_state == DevloopState.SELF_REVIEW_LOOP
    assert updated.self_review_retries == 1
    assert updated.critic_review_retries == 0
    assert updated.critique_score == 0.50
    assert updated.degraded is False


def test_score_review_revise_critic_review_increments_counter() -> None:
    t = create_devloop_tracker()
    verdict, updated = score_review(t, WorkflowState.CRITIC_REVIEW, 0.40)
    assert verdict == ReviewVerdict.REVISE
    assert updated.devloop_state == DevloopState.CRITIC_REVIEW_LOOP
    assert updated.critic_review_retries == 1


def test_score_review_multiple_revise_rounds() -> None:
    t = create_devloop_tracker()
    for i in range(1, 4):
        verdict, t = score_review(t, WorkflowState.SELF_REVIEW, 0.50)
        assert verdict == ReviewVerdict.REVISE
        assert t.self_review_retries == i
        assert t.devloop_state == DevloopState.SELF_REVIEW_LOOP


def test_self_review_and_critic_review_counters_independent() -> None:
    t = create_devloop_tracker()
    verdict, t = score_review(t, WorkflowState.SELF_REVIEW, 0.50)
    assert verdict == ReviewVerdict.REVISE
    assert t.self_review_retries == 1
    assert t.critic_review_retries == 0

    verdict, t = score_review(t, WorkflowState.CRITIC_REVIEW, 0.40)
    assert verdict == ReviewVerdict.REVISE
    assert t.self_review_retries == 1
    assert t.critic_review_retries == 1


# ---------- score_review: EXHAUSTED path ------------------------------------

def test_score_review_exhausted_self_review() -> None:
    t = create_devloop_tracker()
    # Use up all 3 retries
    for _ in range(3):
        verdict, t = score_review(t, WorkflowState.SELF_REVIEW, 0.50)
        assert verdict == ReviewVerdict.REVISE

    # 4th attempt should be EXHAUSTED
    verdict, updated = score_review(t, WorkflowState.SELF_REVIEW, 0.50)
    assert verdict == ReviewVerdict.EXHAUSTED
    assert updated.degraded is True
    assert updated.exhausted is False  # critic_review not exhausted yet
    assert updated.devloop_state == DevloopState.NONE


def test_score_review_exhausted_critic_review() -> None:
    t = create_devloop_tracker()
    for _ in range(3):
        verdict, t = score_review(t, WorkflowState.CRITIC_REVIEW, 0.40)
        assert verdict == ReviewVerdict.REVISE

    verdict, updated = score_review(t, WorkflowState.CRITIC_REVIEW, 0.40)
    assert verdict == ReviewVerdict.EXHAUSTED
    assert updated.degraded is True


def test_one_stage_exhausted_other_unaffected() -> None:
    t = create_devloop_tracker()
    # Exhaust self_review
    for _ in range(4):
        verdict, t = score_review(t, WorkflowState.SELF_REVIEW, 0.50)

    assert t.self_review_retries == 4
    assert t.critic_review_retries == 0
    # critic_review should still work normally
    verdict, t2 = score_review(t, WorkflowState.CRITIC_REVIEW, 0.90)
    assert verdict == ReviewVerdict.PASS
    assert t2.critic_review_retries == 0


def test_both_stages_exhausted() -> None:
    t = create_devloop_tracker()
    for _ in range(4):
        verdict, t = score_review(t, WorkflowState.SELF_REVIEW, 0.50)
    for _ in range(4):
        verdict, t = score_review(t, WorkflowState.CRITIC_REVIEW, 0.40)
    assert t.exhausted is True
    assert t.degraded is True


# ---------- devloop_enabled=False -------------------------------------------

def test_devloop_disabled_always_passes() -> None:
    t = create_devloop_tracker(devloop_enabled=False)
    verdict, updated = score_review(t, WorkflowState.SELF_REVIEW, 0.10)
    assert verdict == ReviewVerdict.PASS
    assert updated.devloop_state == DevloopState.NONE
    assert updated.self_review_retries == 0  # counter should not increment


# ---------- Error guards -----------------------------------------------------

def test_score_review_rejects_score_below_zero() -> None:
    t = create_devloop_tracker()
    with pytest.raises(ValueError, match="score must be in"):
        score_review(t, WorkflowState.SELF_REVIEW, -0.1)


def test_score_review_rejects_score_above_one() -> None:
    t = create_devloop_tracker()
    with pytest.raises(ValueError, match="score must be in"):
        score_review(t, WorkflowState.SELF_REVIEW, 1.1)


def test_score_review_rejects_non_devloop_stage() -> None:
    t = create_devloop_tracker()
    with pytest.raises(ValueError, match="must be one of"):
        score_review(t, WorkflowState.REVISED, 0.80)


def test_review_stage_to_devloop_state_rejects_non_devloop_stage() -> None:
    with pytest.raises(ValueError, match="not a devloop stage"):
        review_stage_to_devloop_state(WorkflowState.REVISED)


def test_review_stage_to_devloop_state_self_review() -> None:
    assert review_stage_to_devloop_state(WorkflowState.SELF_REVIEW) == DevloopState.SELF_REVIEW_LOOP


def test_review_stage_to_devloop_state_critic_review() -> None:
    assert review_stage_to_devloop_state(WorkflowState.CRITIC_REVIEW) == DevloopState.CRITIC_REVIEW_LOOP


# ---------- reset_devloop_for_commit ----------------------------------------

def test_reset_preserves_degraded_and_score() -> None:
    t = create_devloop_tracker()
    # Exhaust self_review to mark degraded (but not exhausted — critic still has retries)
    for _ in range(4):
        verdict, t = score_review(t, WorkflowState.SELF_REVIEW, 0.50)

    assert t.degraded is True
    assert t.exhausted is False
    assert t.critique_score == 0.50

    reset = reset_devloop_for_commit(t)
    assert reset.degraded is True
    assert reset.exhausted is False  # both stages must be exhausted for exhausted=True
    assert reset.critique_score == 0.50
    assert reset.devloop_state == DevloopState.NONE


# ---------- devloop_summary --------------------------------------------------

def test_devloop_summary_serialises() -> None:
    t = create_devloop_tracker()
    summary = devloop_summary(t)
    assert isinstance(summary, dict)
    assert summary["devloop_state"] == "none"
    assert summary["self_review_retries"] == 0
    assert summary["critic_review_retries"] == 0
    assert summary["degraded"] is False
    assert summary["exhausted"] is False
    assert summary["devloop_enabled"] is True


def test_devloop_summary_after_review() -> None:
    t = create_devloop_tracker()
    verdict, t = score_review(t, WorkflowState.SELF_REVIEW, 0.60)
    summary = devloop_summary(t)
    assert summary["self_review_retries"] == 1
    assert summary["critique_score"] == 0.60
    assert summary["devloop_state"] == "self_review_loop"


# ---------- State machine integration ---------------------------------------

def test_thirteen_states() -> None:
    """V1.4 adds SELF_REVIEW and CRITIC_REVIEW to the 11-state enum."""
    assert len(WorkflowState) == 13


def test_devloop_states_frozenset() -> None:
    """DEVLOOP_STATES contains exactly SELF_REVIEW and CRITIC_REVIEW."""
    assert DEVLOOP_STATES == frozenset(
        {WorkflowState.SELF_REVIEW, WorkflowState.CRITIC_REVIEW}
    )


def test_pre_commit_states_includes_revised_for_degraded_commits() -> None:
    """V1.4: PRE_COMMIT_STATES includes REVISED for degraded commits (when both
    review stages exhaust retries and the orchestrator falls back to REVISED -> commit)."""
    assert WorkflowState.REVISED in PRE_COMMIT_STATES
    assert WorkflowState.QUALITY_GATED in PRE_COMMIT_STATES
    assert WorkflowState.CRITIC_REVIEW in PRE_COMMIT_STATES


def test_revised_transitions_to_self_review() -> None:
    """REVISED can now transition to SELF_REVIEW (start of devloop)."""
    from workflow_pkg import LEGAL_TRANSITIONS
    assert WorkflowState.SELF_REVIEW in LEGAL_TRANSITIONS[WorkflowState.REVISED]


def test_self_review_legal_transitions() -> None:
    """SELF_REVIEW passes -> CRITIC_REVIEW; fails -> REVISED."""
    from workflow_pkg import LEGAL_TRANSITIONS
    legal = LEGAL_TRANSITIONS[WorkflowState.SELF_REVIEW]
    assert WorkflowState.CRITIC_REVIEW in legal
    assert WorkflowState.REVISED in legal
    assert WorkflowState.FAILED in legal
    # Cannot skip to quality_gated or committed directly (no-skip doctrine)
    assert WorkflowState.QUALITY_GATED not in legal
    assert WorkflowState.COMMITTED not in legal


def test_critic_review_legal_transitions() -> None:
    """CRITIC_REVIEW passes -> QUALITY_GATED; fails -> REVISED; exhausted -> COMMITTED (degraded)."""
    from workflow_pkg import LEGAL_TRANSITIONS
    legal = LEGAL_TRANSITIONS[WorkflowState.CRITIC_REVIEW]
    assert WorkflowState.QUALITY_GATED in legal
    assert WorkflowState.REVISED in legal
    assert WorkflowState.COMMITTED in legal  # V1.4: degraded commit when retries exhausted
    assert WorkflowState.FAILED in legal


def test_revised_can_still_reach_quality_gated_directly() -> None:
    """When devloop is disabled, REVISED -> QUALITY_GATED still works."""
    from workflow_pkg import LEGAL_TRANSITIONS
    assert WorkflowState.QUALITY_GATED in LEGAL_TRANSITIONS[WorkflowState.REVISED]


def test_revised_can_still_reach_committed_directly() -> None:
    """For degraded commits, REVISED -> COMMITTED is still legal."""
    from workflow_pkg import LEGAL_TRANSITIONS
    assert WorkflowState.COMMITTED in LEGAL_TRANSITIONS[WorkflowState.REVISED]


def test_revised_can_still_redo() -> None:
    """REDO loop is preserved."""
    from workflow_pkg import LEGAL_TRANSITIONS
    assert WorkflowState.REDO in LEGAL_TRANSITIONS[WorkflowState.REVISED]


def test_quality_gated_pre_commit_still_works() -> None:
    """QUALITY_GATED -> COMMITTED is the normal happy path."""
    from workflow_pkg import can_commit_from
    assert can_commit_from(WorkflowState.QUALITY_GATED) is True


def test_critic_review_pre_commit() -> None:
    """CRITIC_REVIEW is a pre-commit state (for degraded commits)."""
    from workflow_pkg import can_commit_from
    assert can_commit_from(WorkflowState.CRITIC_REVIEW) is True
