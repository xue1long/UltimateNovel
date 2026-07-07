"""L3 13-state workflow state machine - Phase 1 W3 + V1.4 devloop implementation.

Layer 3 of the 8-layer novel-fusion architecture.
See docs/adr/0003-novel-fusion-phase1-3-implementation-plan.md §3.1 W3.

Phase 1 W3 implementation:
- 11-state enum covering the canonical chapter lifecycle
- transition() function with whitelist of legal transitions
- No-skip doctrine (per parent-repo ADR 003-11-state-machine-no-skip):
  COMMITTED is reachable ONLY via direct edges from the pre-commit
  states (REVISED or QUALITY_GATED). No earlier state (DRAFT / OUTLINE /
  BIBLE / PLANTED / DRAFTED) has a direct edge to COMMITTED.
- Module-level constants for legal edges and pre-commit states.

V1.4 devloop extension:
- 2 new states: SELF_REVIEW, CRITIC_REVIEW (form the devloop between
  REVISED and COMMITTED)
- When self_review or critic_review score < threshold, the workflow
  loops back to REVISED instead of proceeding to commit
- COMMITTED is now reachable from CRITIC_REVIEW (in addition to
  REVISED and QUALITY_GATED — the no-skip doctrine is preserved)
- SELF_REVIEW and CRITIC_REVIEW are the only inbound states for the
  devloop; they always loop back to REVISED on failure
"""
from __future__ import annotations

from enum import Enum
from typing import FrozenSet

__version__ = "1.4.0"


class WorkflowState(str, Enum):
    """13-state workflow lifecycle for a single chapter (V1.4 devloop).

    Canonical path (without devloop):
        draft -> outline -> bible -> planted -> drafted ->
        revised -> quality_gated -> committed -> archived

    Devloop path (V1.4):
        draft -> ... -> drafted -> revised -> self_review ->
            [fail?] -> revised (loop) ->
            [pass?] -> critic_review ->
            [fail?] -> revised (loop) ->
            [pass?] -> quality_gated -> committed -> archived
    """

    DRAFT = "draft"
    OUTLINE = "outline"
    BIBLE = "bible"
    PLANTED = "planted"
    DRAFTED = "drafted"
    REVISED = "revised"
    SELF_REVIEW = "self_review"      # V1.4: self-review stage
    CRITIC_REVIEW = "critic_review"  # V1.4: critic-review stage
    QUALITY_GATED = "quality_gated"
    COMMITTED = "committed"
    REDO = "redo"
    ARCHIVED = "archived"
    FAILED = "failed"

    def __str__(self) -> str:
        # str-Enum mixin: in Python 3.14 the default __str__ returns
        # "WorkflowState.X"; the tests require str(state) == state.value.
        return self.value


# Legal forward transitions (no-skip doctrine).
# - Every non-terminal state must include FAILED as an escape route.
# - Only the pre-commit states (REVISED, QUALITY_GATED, CRITIC_REVIEW) have a direct
#   edge into COMMITTED. The earlier states (DRAFT, OUTLINE, BIBLE,
#   PLANTED, DRAFTED) cannot skip straight to COMMITTED.
# - SELF_REVIEW and CRITIC_REVIEW are devloop states: they always loop back to
#   REVISED on failure (score < threshold). On pass they advance to the next stage.
LEGAL_TRANSITIONS: dict = {
    WorkflowState.DRAFT: frozenset({WorkflowState.OUTLINE, WorkflowState.FAILED}),
    WorkflowState.OUTLINE: frozenset({WorkflowState.BIBLE, WorkflowState.FAILED}),
    WorkflowState.BIBLE: frozenset({WorkflowState.PLANTED, WorkflowState.FAILED}),
    WorkflowState.PLANTED: frozenset({WorkflowState.DRAFTED, WorkflowState.FAILED}),
    WorkflowState.DRAFTED: frozenset({WorkflowState.REVISED, WorkflowState.FAILED}),
    WorkflowState.REVISED: frozenset(
        {WorkflowState.SELF_REVIEW, WorkflowState.QUALITY_GATED,
         WorkflowState.COMMITTED, WorkflowState.REDO, WorkflowState.FAILED}
    ),
    # Devloop: self_review passes -> critic_review; fails -> revised (loop)
    WorkflowState.SELF_REVIEW: frozenset(
        {WorkflowState.CRITIC_REVIEW, WorkflowState.REVISED, WorkflowState.FAILED}
    ),
    # Devloop: critic_review passes -> quality_gated; fails -> revised (loop)
    # V1.4: Also allows degraded commit directly from CRITIC_REVIEW (retries exhausted)
    WorkflowState.CRITIC_REVIEW: frozenset(
        {WorkflowState.QUALITY_GATED, WorkflowState.COMMITTED, WorkflowState.REVISED, WorkflowState.FAILED}
    ),
    WorkflowState.QUALITY_GATED: frozenset(
        {WorkflowState.COMMITTED, WorkflowState.REDO, WorkflowState.FAILED}
    ),
    WorkflowState.REDO: frozenset({WorkflowState.DRAFTED, WorkflowState.FAILED}),
    WorkflowState.COMMITTED: frozenset(
        {WorkflowState.ARCHIVED, WorkflowState.REDO, WorkflowState.FAILED}
    ),
    WorkflowState.ARCHIVED: frozenset(),
    WorkflowState.FAILED: frozenset(),
}


# Devloop states: self_review and critic_review form the devloop.
# When these return a score < threshold, the workflow goes back to REVISED.
DEVLOOP_STATES: frozenset = frozenset(
    {WorkflowState.SELF_REVIEW, WorkflowState.CRITIC_REVIEW}
)


# Pre-commit states: only these may transition INTO committed.
# (Per parent-repo no-skip doctrine, the CHAPTER_COMMIT protocol can only be
# invoked when pre_state is in this set.)
# V1.4: CRITIC_REVIEW is added because a passing critic_review can go directly
# to commit (degraded commit after exhausting retries on the devloop).
# REVISED is kept to support degraded commits (both review stages exhausted).
PRE_COMMIT_STATES: frozenset = frozenset(
    {WorkflowState.QUALITY_GATED, WorkflowState.CRITIC_REVIEW, WorkflowState.REVISED}
)


class InvalidTransitionError(ValueError):
    """Raised when a state transition is not in the legal transition table."""

    def __init__(self, frm, to) -> None:
        super().__init__(
            "Illegal transition: %s -> %s. Legal targets from %s: %s"
            % (
                frm.value,
                to.value,
                frm.value,
                sorted(s.value for s in LEGAL_TRANSITIONS[frm]),
            )
        )
        self.frm = frm
        self.to = to


def transition(current, target):
    """Advance the state machine from ``current`` to ``target``.

    Enforces the no-skip doctrine. Raises InvalidTransitionError if the
    edge is not in LEGAL_TRANSITIONS.

    Returns:
        WorkflowState: the new state (== target on success).

    Raises:
        InvalidTransitionError: if (current -> target) is not a legal edge.
    """
    legal_targets = LEGAL_TRANSITIONS.get(current, frozenset())
    if target not in legal_targets:
        raise InvalidTransitionError(current, target)
    return target


def legal_targets_of(state) -> FrozenSet:
    """Return the frozenset of legal next-states from ``state``."""
    return LEGAL_TRANSITIONS.get(state, frozenset())


def is_terminal(state) -> bool:
    """A state is terminal if it has no outgoing transitions."""
    return len(LEGAL_TRANSITIONS.get(state, frozenset())) == 0


def can_commit_from(state) -> bool:
    """A CHAPTER_COMMIT can only be issued from a pre-commit state."""
    return state in PRE_COMMIT_STATES


__all__ = [
    "WorkflowState",
    "LEGAL_TRANSITIONS",
    "PRE_COMMIT_STATES",
    "DEVLOOP_STATES",
    "InvalidTransitionError",
    "transition",
    "legal_targets_of",
    "is_terminal",
    "can_commit_from",
]
