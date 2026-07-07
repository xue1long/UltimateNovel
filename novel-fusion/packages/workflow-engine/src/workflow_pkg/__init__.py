"""L3 13-state workflow engine for novel-fusion (Phase 1 W3 + V1.4 devloop).

Layer 3 of the 8-layer novel-fusion architecture.
See ``docs/adr/0002-novel-fusion-phase1-implementation.md`` §4 (L3 Workflow
Engine) and ``docs/adr/0003-novel-fusion-phase1-3-implementation-plan.md``
§3.1 W3 for the W3 task scope.

Phase 1 W3 ships:

* ``state_machine`` — the 13-state machine (no-skip / no-reverse doctrine
  per parent-repo ADR-003). V1.4 adds SELF_REVIEW and CRITIC_REVIEW states.
* ``commit`` — CHAPTER_COMMIT protocol (webnovel-writer style): payload
  dataclass + canonical commit-id builder + JSON (de)serialization.
  V1.4 adds ``critique_score`` and ``devloop_summary`` fields.
* ``persist`` — LOAD → VERIFY → PERSIST forced gate (xt-webnovel-writing
  pattern). Three sub-steps must all succeed; missing persisted_to blocks
  the "fake PERSIST" bug.
* ``retry`` — 3-round revise loop with hard cap (per ADR-0002 §4).
* ``devloop`` — V1.4: self_review / critic_review devloop tracker with
  retry counts, score threshold, and degraded-commit bookkeeping.
* ``dsl`` — a Python-ish DSL *placeholder* for the Phase 2/4 full
  implementation. The Phase 1 surface is intentionally minimal
  (a :func:`workflow` factory returning a :class:`WorkflowSpec`).
* ``orchestrator`` — L4 agent pool scheduler interface. Phase 1 W3 emits
  structured :class:`AgentIntent` events to the L3 state machine; the
  actual L4 agent invocation is Phase 2.

Status
------
* **Phase**: 1 W3 + V1.4 devloop
* **Module ID**: ``workflow-engine``
* **Version**: ``1.4.0`` (V1.4 devloop extension)
* **License**: MIT
"""
__version__ = "1.4.0"

from .commit import (
    ChapterCommit,
    build_chapter_commit,
    from_dict,
    to_dict,
)
from .dsl import WorkflowSpec, workflow
from .orchestrator import (
    AgentIntent,
    emit_intent,
    emit_intent_safe,
    get_intent_log,
)
from .persist import (
    REQUIRED_SEGMENTS,
    REQUIRED_VERIFICATIONS,
    PersistResult,
    commit_chapter_with_gate,
)
from .retry import (
    MAX_REVISE_ROUNDS,
    RevisionResult,
    RevisionVerdict,
    run_revision_loop,
    run_revision_loop_sync,
)
from .state_machine import (
    DEVLOOP_STATES,
    LEGAL_TRANSITIONS,
    PRE_COMMIT_STATES,
    InvalidTransitionError,
    WorkflowState,
    can_commit_from,
    is_terminal,
    legal_targets_of,
    transition,
)
from .devloop import (
    SELF_REVIEW_MAX_RETRIES,
    CRITIC_REVIEW_MAX_RETRIES,
    DEFAULT_SCORE_THRESHOLD,
    DevloopState,
    ReviewVerdict,
    DevloopStatus,
    create_devloop_tracker,
    review_stage_to_devloop_state,
    score_review,
    reset_devloop_for_commit,
    devloop_summary,
)

__all__ = [
    # state_machine
    "WorkflowState",
    "transition",
    "InvalidTransitionError",
    "LEGAL_TRANSITIONS",
    "PRE_COMMIT_STATES",
    "DEVLOOP_STATES",
    "can_commit_from",
    "legal_targets_of",
    "is_terminal",
    # commit
    "ChapterCommit",
    "build_chapter_commit",
    "to_dict",
    "from_dict",
    # persist gate
    "PersistResult",
    "REQUIRED_SEGMENTS",
    "REQUIRED_VERIFICATIONS",
    "commit_chapter_with_gate",
    # revise loop
    "MAX_REVISE_ROUNDS",
    "RevisionVerdict",
    "RevisionResult",
    "run_revision_loop",
    "run_revision_loop_sync",
    # devloop (V1.4)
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
    # dsl (Phase 2 placeholder)
    "WorkflowSpec",
    "workflow",
    # orchestrator (Phase 1 W3 stub for L4 agent pool)
    "AgentIntent",
    "emit_intent",
    "emit_intent_safe",
    "get_intent_log",
    # version
    "__version__",
]