"""L3 11-state workflow engine for novel-fusion (Phase 1 W3 implementation).

Layer 3 of the 8-layer novel-fusion architecture.
See ``docs/adr/0002-novel-fusion-phase1-implementation.md`` §4 (L3 Workflow
Engine) and ``docs/adr/0003-novel-fusion-phase1-3-implementation-plan.md``
§3.1 W3 for the W3 task scope.

Phase 1 W3 ships:

* ``state_machine`` — the 11-state machine (no-skip / no-reverse doctrine
  per parent-repo ADR-003).
* ``commit`` — CHAPTER_COMMIT protocol (webnovel-writer style): payload
  dataclass + canonical commit-id builder + JSON (de)serialization.
* ``persist`` — LOAD → VERIFY → PERSIST forced gate (xt-webnovel-writing
  pattern). Three sub-steps must all succeed; missing persisted_to blocks
  the "fake PERSIST" bug.
* ``retry`` — 3-round revise loop with hard cap (per ADR-0002 §4).
* ``dsl`` — a Python-ish DSL *placeholder* for the Phase 2/4 full
  implementation. The Phase 1 surface is intentionally minimal
  (a :func:`workflow` factory returning a :class:`WorkflowSpec`).
* ``orchestrator`` — L4 agent pool scheduler interface. Phase 1 W3 emits
  structured :class:`AgentIntent` events to the L3 state machine; the
  actual L4 agent invocation is Phase 2.

Status
------
* **Phase**: 1 W3
* **Module ID**: ``workflow-engine``
* **Version**: ``0.3.0`` (Phase 1 W3 implementation)
* **License**: MIT
"""
__version__ = "0.3.0"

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
    LEGAL_TRANSITIONS,
    PRE_COMMIT_STATES,
    InvalidTransitionError,
    WorkflowState,
    can_commit_from,
    is_terminal,
    legal_targets_of,
    transition,
)

__all__ = [
    # state_machine
    "WorkflowState",
    "transition",
    "InvalidTransitionError",
    "LEGAL_TRANSITIONS",
    "PRE_COMMIT_STATES",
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