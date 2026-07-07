"""V1.4 devloop state tracker — critique loops back to revise.

This module provides the stateful bookkeeping for the self_review / critic_review
devloop (Task #8). When a review stage returns a score below threshold, the
workflow loops back to REVISED instead of proceeding to commit.

The two retry counters (self_review / critic_review) live here as dataclass
fields so the orchestrator can carry them across state transitions.

API contract (locked by ``tests/test_devloop.py``):

* :class:`DevloopState` enum: ``SELF_REVIEW_LOOP`` / ``CRITIC_REVIEW_LOOP`` / ``NONE``.
* :class:`DevloopStatus` dataclass: ``devloop_state`` / ``self_review_retries`` /
  ``critic_review_retries`` / ``critique_score`` / ``degraded`` / ``exhausted``.
* :func:`create_devloop_tracker() -> DevloopStatus`` — initialise fresh tracker.
* :func:`score_review(tracker, stage, score, threshold)`` — evaluate a review score
  and update the tracker. Returns ``(verdict, updated_tracker)``.
  ``verdict`` is ``ReviewVerdict.PASS`` when score >= threshold,
  ``ReviewVerdict.REVISE`` when score < threshold but retries remain,
  ``ReviewVerdict.EXHAUSTED`` when retries are exhausted.
* :func:`review_stage_to_devloop_state(stage) -> DevloopState`` — maps a
  WorkflowState (SELF_REVIEW / CRITIC_REVIEW) to its DevloopState.
* :func:`reset_devloop_for_commit(tracker) -> DevloopStatus`` — call before
  a successful commit to clear devloop state (commit is terminal for devloop).

V1.4 config defaults (can be overridden per-project):

* ``self_review_max_retries = 3``
* ``critic_review_max_retries = 3``
* ``score_threshold = 0.75``
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Tuple

from .state_machine import DEVLOOP_STATES, WorkflowState

__version__ = "1.4.0"


# V1.4 defaults (may be overridden per-project via config)
SELF_REVIEW_MAX_RETRIES: int = 3
CRITIC_REVIEW_MAX_RETRIES: int = 3
DEFAULT_SCORE_THRESHOLD: float = 0.75


class DevloopState(str, Enum):
    """Which review stage is currently in a devloop.

    ``NONE`` means the workflow is not in any devloop — either because
    devloop is disabled or because no failed review has occurred yet.
    """

    NONE = "none"
    SELF_REVIEW_LOOP = "self_review_loop"   # self_review failed, looping back to revise
    CRITIC_REVIEW_LOOP = "critic_review_loop"  # critic_review failed, looping back to revise


class ReviewVerdict(str, Enum):
    """Verdict after evaluating a review score against the threshold."""

    PASS = "pass"       # score >= threshold; advance to next stage
    REVISE = "revise"   # score < threshold; loop back to revise
    EXHAUSTED = "exhausted"  # retries exhausted; degrade and proceed


@dataclass
class DevloopStatus:
    """Bookkeeping for the devloop across a chapter's lifecycle.

    Attributes:
        devloop_state: Which loop the workflow is currently in (NONE if not in loop).
        self_review_retries: Number of self_review failures so far (0–max_retries).
        critic_review_retries: Number of critic_review failures so far (0–max_retries).
        critique_score: The most recent critique/composite score (0.0–1.0). None before
            any review has run.
        degraded: True iff at least one review stage exhausted its retries.
            A degraded commit is allowed but should be flagged in the audit trail.
        exhausted: True iff both review stages have exhausted their retries.
        self_review_max_retries: Per-project cap for self_review retries.
        critic_review_max_retries: Per-project cap for critic_review retries.
        score_threshold: Minimum score to pass a review (0.0–1.0).
        devloop_enabled: Whether the devloop is active for this chapter.
    """

    devloop_state: DevloopState = DevloopState.NONE
    self_review_retries: int = 0
    critic_review_retries: int = 0
    critique_score: Optional[float] = None
    degraded: bool = False
    exhausted: bool = False
    self_review_max_retries: int = SELF_REVIEW_MAX_RETRIES
    critic_review_max_retries: int = CRITIC_REVIEW_MAX_RETRIES
    score_threshold: float = DEFAULT_SCORE_THRESHOLD
    devloop_enabled: bool = True

    # Internal: track which stage we're coming from for audit
    _last_review_stage: Optional[str] = field(default=None, repr=False)


def create_devloop_tracker(
    *,
    self_review_max_retries: int = SELF_REVIEW_MAX_RETRIES,
    critic_review_max_retries: int = CRITIC_REVIEW_MAX_RETRIES,
    score_threshold: float = DEFAULT_SCORE_THRESHOLD,
    devloop_enabled: bool = True,
) -> DevloopStatus:
    """Return a fresh DevloopStatus with all counters at zero."""
    return DevloopStatus(
        self_review_retries=0,
        critic_review_retries=0,
        self_review_max_retries=self_review_max_retries,
        critic_review_max_retries=critic_review_max_retries,
        score_threshold=score_threshold,
        devloop_enabled=devloop_enabled,
    )


def review_stage_to_devloop_state(stage: WorkflowState) -> DevloopState:
    """Map a WorkflowState review stage to its DevloopState.

    Args:
        stage: Must be ``WorkflowState.SELF_REVIEW`` or ``WorkflowState.CRITIC_REVIEW``.

    Returns:
        ``DevloopState.SELF_REVIEW_LOOP`` or ``DevloopState.CRITIC_REVIEW_LOOP``.

    Raises:
        ValueError: if ``stage`` is not a devloop state.
    """
    if stage == WorkflowState.SELF_REVIEW:
        return DevloopState.SELF_REVIEW_LOOP
    if stage == WorkflowState.CRITIC_REVIEW:
        return DevloopState.CRITIC_REVIEW_LOOP
    raise ValueError(
        f"review_stage_to_devloop_state: {stage.value!r} is not a devloop stage; "
        f"expected one of {[s.value for s in DEVLOOP_STATES]}"
    )


def score_review(
    tracker: DevloopStatus,
    stage: WorkflowState,
    score: float,
    *,
    threshold: Optional[float] = None,
) -> Tuple[ReviewVerdict, DevloopStatus]:
    """Evaluate a review score and update the devloop tracker.

    Args:
        tracker: Current DevloopStatus.
        stage: The review stage that produced the score (``SELF_REVIEW`` or ``CRITIC_REVIEW``).
        score: The critique/composite score from the review (0.0–1.0).
        threshold: Override the tracker's ``score_threshold``. ``None`` uses the
            tracker's built-in value.

    Returns:
        ``(verdict, updated_tracker)``. The ``verdict`` determines the state
        machine transition:

        * ``PASS``: score >= threshold → advance to next review stage or quality_gated
        * ``REVISE``: score < threshold but retries remain → loop back to revise
        * ``EXHAUSTED``: retries exhausted → degrade and proceed (set ``tracker.degraded=True``)

    Raises:
        ValueError: if ``stage`` is not a devloop state or ``score`` is out of [0, 1].
    """
    if stage not in DEVLOOP_STATES:
        raise ValueError(
            f"score_review: stage must be one of {[s.value for s in DEVLOOP_STATES]}; "
            f"got {stage.value!r}"
        )
    if not (0.0 <= score <= 1.0):
        raise ValueError(f"score_review: score must be in [0.0, 1.0]; got {score}")

    if not tracker.devloop_enabled:
        # Devloop disabled: treat as always-pass so the caller uses the linear path.
        return ReviewVerdict.PASS, tracker

    effective_threshold = threshold if threshold is not None else tracker.score_threshold

    if score >= effective_threshold:
        # Pass: clear the devloop state and proceed.
        updated = DevloopStatus(
            devloop_state=DevloopState.NONE,
            self_review_retries=tracker.self_review_retries,
            critic_review_retries=tracker.critic_review_retries,
            critique_score=score,
            degraded=tracker.degraded,
            exhausted=tracker.exhausted,
            self_review_max_retries=tracker.self_review_max_retries,
            critic_review_max_retries=tracker.critic_review_max_retries,
            score_threshold=tracker.score_threshold,
            devloop_enabled=tracker.devloop_enabled,
            _last_review_stage=stage.value,
        )
        return ReviewVerdict.PASS, updated

    # Score below threshold: check which stage and increment the appropriate counter.
    if stage == WorkflowState.SELF_REVIEW:
        new_retries = tracker.self_review_retries + 1
        max_retries = tracker.self_review_max_retries
        if new_retries > max_retries:
            verdict = ReviewVerdict.EXHAUSTED
            degraded = True
            devloop_state = DevloopState.NONE
            # Mark exhausted only when BOTH stages are now exhausted
            both_exhausted = (
                new_retries > max_retries
                and tracker.critic_review_retries > tracker.critic_review_max_retries
            )
            exhausted = both_exhausted
        else:
            verdict = ReviewVerdict.REVISE
            degraded = tracker.degraded
            devloop_state = DevloopState.SELF_REVIEW_LOOP
            exhausted = tracker.exhausted
        updated = DevloopStatus(
            devloop_state=devloop_state,
            self_review_retries=new_retries,
            critic_review_retries=tracker.critic_review_retries,
            critique_score=score,
            degraded=degraded,
            exhausted=exhausted,
            self_review_max_retries=tracker.self_review_max_retries,
            critic_review_max_retries=tracker.critic_review_max_retries,
            score_threshold=tracker.score_threshold,
            devloop_enabled=tracker.devloop_enabled,
            _last_review_stage=stage.value,
        )
        return verdict, updated

    if stage == WorkflowState.CRITIC_REVIEW:
        new_retries = tracker.critic_review_retries + 1
        max_retries = tracker.critic_review_max_retries
        if new_retries > max_retries:
            verdict = ReviewVerdict.EXHAUSTED
            degraded = True
            devloop_state = DevloopState.NONE
            # Mark exhausted only when BOTH stages are now exhausted
            both_exhausted = (
                tracker.self_review_retries > tracker.self_review_max_retries
                and new_retries > max_retries
            )
            exhausted = both_exhausted
        else:
            verdict = ReviewVerdict.REVISE
            degraded = tracker.degraded
            devloop_state = DevloopState.CRITIC_REVIEW_LOOP
            exhausted = tracker.exhausted
        updated = DevloopStatus(
            devloop_state=devloop_state,
            self_review_retries=tracker.self_review_retries,
            critic_review_retries=new_retries,
            critique_score=score,
            degraded=degraded,
            exhausted=exhausted,
            self_review_max_retries=tracker.self_review_max_retries,
            critic_review_max_retries=tracker.critic_review_max_retries,
            score_threshold=tracker.score_threshold,
            devloop_enabled=tracker.devloop_enabled,
            _last_review_stage=stage.value,
        )
        return verdict, updated

    # Should never reach here (covered by the stage not-in-DEVLOOP_STATES check above).
    raise ValueError(f"score_review: unhandled stage {stage.value!r}")


def reset_devloop_for_commit(tracker: DevloopStatus) -> DevloopStatus:
    """Clear devloop state on a successful (or degraded) commit.

    Call this before finalising a commit so the audit record reflects a
    clean transition. The ``degraded`` and ``exhausted`` flags are preserved
    for the commit record; everything else is reset to NONE/zero.
    """
    return DevloopStatus(
        devloop_state=DevloopState.NONE,
        self_review_retries=tracker.self_review_retries,
        critic_review_retries=tracker.critic_review_retries,
        critique_score=tracker.critique_score,
        degraded=tracker.degraded,
        exhausted=tracker.exhausted,
        self_review_max_retries=tracker.self_review_max_retries,
        critic_review_max_retries=tracker.critic_review_max_retries,
        score_threshold=tracker.score_threshold,
        devloop_enabled=tracker.devloop_enabled,
        _last_review_stage=tracker._last_review_stage,
    )


def devloop_summary(tracker: DevloopStatus) -> dict:
    """Return a JSON-serialisable summary of the devloop status.

    Useful for embedding in the ``ChapterCommit.foreshadow_transitions`` or
    audit log so operators can see how many retry rounds were used.
    """
    return {
        "devloop_state": tracker.devloop_state.value,
        "self_review_retries": tracker.self_review_retries,
        "critic_review_retries": tracker.critic_review_retries,
        "critique_score": tracker.critique_score,
        "degraded": tracker.degraded,
        "exhausted": tracker.exhausted,
        "devloop_enabled": tracker.devloop_enabled,
        "last_review_stage": tracker._last_review_stage,
    }


__all__ = [
    "SELF_REVIEW_MAX_RETRIES",
    "CRITIC_REVIEW_MAX_RETRIES",
    "DEFAULT_SCORE_THRESHOLD",
    "DevloopState",
    "ReviewVerdict",
    "DevloopStatus",
    "create_devloop_tracker",
    "review_stage_to_devloop_state",
    "score_review",
    "reset_devloop_for_commit",
    "devloop_summary",
]
