"""CHAPTER_COMMIT protocol (webnovel-writer style).

A commit is the canonical transition from a pre-commit state (REVISED or
QUALITY_GATED) to the COMMITTED state. It bundles the artifacts required
to reconstruct what changed and why:

- pre_state: previous WorkflowState
- post_state: next WorkflowState (always COMMITTED for commit)
- delta: list of file changes (new / modified)
- foreshadow_transitions: list of thread_id + state changes
- load_verify_persist: gate trace (3 sub-steps)

The commit_id encodes the chapter id + UTC timestamp for trace uniqueness.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from .state_machine import PRE_COMMIT_STATES, WorkflowState, can_commit_from

__version__ = "1.0.0"


def _utc_now_compact() -> str:
    """UTC timestamp in compact ISO form: 20260703T043500Z."""
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _coerce_workflow_state(value: Any) -> WorkflowState:
    """Accept a WorkflowState or its string value; return WorkflowState."""
    if isinstance(value, WorkflowState):
        return value
    if isinstance(value, str):
        return WorkflowState(value)
    raise TypeError(f"Expected WorkflowState or str, got {type(value).__name__}")


@dataclass
class ChapterCommit:
    """The CHAPTER_COMMIT protocol's canonical payload."""

    commit_id: str  # e.g. "chapter-005-20260703T043500Z"
    task_id: str  # orchestrator's task_id
    chapter_id: str  # e.g. "ch_005"
    pre_state: WorkflowState
    post_state: WorkflowState
    delta: dict  # {"new_files": [...], "modified_files": [...]}
    foreshadow_transitions: list  # [{"thread_id": str, "from": str, "to": str}]
    load_verify_persist: dict  # trace of L3 persist gate
    # V1.4 devloop audit fields
    critique_score: Optional[float] = None  # most recent composite score, or None
    devloop_summary: dict = field(default_factory=dict)  # devloop replay for audit
    created_at: str = field(default_factory=_utc_now_compact)

    def __post_init__(self) -> None:
        # Enforce that post_state is always COMMITTED for a commit protocol.
        if self.post_state != WorkflowState.COMMITTED:
            raise ValueError(
                f"ChapterCommit.post_state must be COMMITTED, "
                f"got {self.post_state.value}"
            )
        # Enforce pre-state is in the pre-commit set (per no-skip doctrine).
        if not can_commit_from(self.pre_state):
            raise ValueError(
                f"ChapterCommit.pre_state must be in PRE_COMMIT_STATES "
                f"({sorted(s.value for s in PRE_COMMIT_STATES)}), "
                f"got {self.pre_state.value}"
            )


def build_chapter_commit(
    task_id: str,
    chapter_id: str,
    pre_state: WorkflowState,
    delta: dict,
    foreshadow_transitions: list,
    lvp_trace: dict,
    *,
    critique_score: Optional[float] = None,
    devloop_summary: Optional[dict] = None,
    now: datetime | None = None,
) -> ChapterCommit:
    """Build a ChapterCommit with a canonical commit_id.

    Args:
        task_id: Orchestrator's task identifier.
        chapter_id: Chapter identifier (e.g. "ch_005").
        pre_state: WorkflowState the chapter is leaving (must be in PRE_COMMIT_STATES).
        delta: Dict with keys "new_files" and "modified_files" (lists).
        foreshadow_transitions: List of {"thread_id", "from", "to"} dicts.
        lvp_trace: Trace dict from the L3 persist gate (LOAD -> VERIFY -> PERSIST).
        critique_score: V1.4 — most recent composite score from the devloop review
            stage, or None if no review was run.
        devloop_summary: V1.4 — JSON-serialisable devloop replay dict (from
            :func:`devloop_summary`). Empty dict if devloop was never entered.
        now: Optional datetime override (UTC). Defaults to datetime.now(UTC).

    Returns:
        ChapterCommit ready to be persisted / serialized.

    Raises:
        ValueError: if pre_state is not in PRE_COMMIT_STATES.
    """
    if not can_commit_from(pre_state):
        raise ValueError(
            f"pre_state {pre_state.value!r} not in PRE_COMMIT_STATES "
            f"({sorted(s.value for s in PRE_COMMIT_STATES)})"
        )
    ts = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    commit_id = f"chapter-{chapter_id}-{ts}"
    return ChapterCommit(
        commit_id=commit_id,
        task_id=task_id,
        chapter_id=chapter_id,
        pre_state=pre_state,
        post_state=WorkflowState.COMMITTED,
        delta=dict(delta),
        foreshadow_transitions=list(foreshadow_transitions),
        load_verify_persist=dict(lvp_trace),
        critique_score=critique_score,
        devloop_summary=dict(devloop_summary) if devloop_summary else {},
        created_at=ts,
    )


def to_dict(commit: ChapterCommit) -> dict:
    """Serialize a ChapterCommit to a JSON-friendly dict."""
    return {
        "commit_id": commit.commit_id,
        "task_id": commit.task_id,
        "chapter_id": commit.chapter_id,
        "pre_state": commit.pre_state.value,
        "post_state": commit.post_state.value,
        "delta": {
            "new_files": list(commit.delta.get("new_files", [])),
            "modified_files": list(commit.delta.get("modified_files", [])),
        },
        "foreshadow_transitions": [
            {
                "thread_id": str(t["thread_id"]),
                "from": str(t["from"]),
                "to": str(t["to"]),
            }
            for t in commit.foreshadow_transitions
        ],
        "load_verify_persist": dict(commit.load_verify_persist),
        # V1.4 devloop fields
        "critique_score": commit.critique_score,
        "devloop_summary": dict(commit.devloop_summary),
        "created_at": commit.created_at,
    }


def from_dict(d: dict) -> ChapterCommit:
    """Deserialize a ChapterCommit from a dict produced by to_dict().

    Round-trip safe: to_dict(from_dict(to_dict(c))) == to_dict(c).

    Raises:
        KeyError: if required keys are missing.
        ValueError: if pre_state / post_state are not valid WorkflowState values.
    """
    required = {
        "commit_id",
        "task_id",
        "chapter_id",
        "pre_state",
        "post_state",
        "delta",
        "foreshadow_transitions",
        "load_verify_persist",
    }
    missing = required - d.keys()
    if missing:
        raise KeyError(f"ChapterCommit dict missing keys: {sorted(missing)}")

    pre = _coerce_workflow_state(d["pre_state"])
    post = _coerce_workflow_state(d["post_state"])

    return ChapterCommit(
        commit_id=d["commit_id"],
        task_id=d["task_id"],
        chapter_id=d["chapter_id"],
        pre_state=pre,
        post_state=post,
        delta=dict(d["delta"]),
        foreshadow_transitions=list(d["foreshadow_transitions"]),
        load_verify_persist=dict(d["load_verify_persist"]),
        # V1.4 devloop fields (None / {} if not present in pre-V1.4 records)
        critique_score=d.get("critique_score"),
        devloop_summary=dict(d.get("devloop_summary", {})),
        created_at=d.get("created_at", _utc_now_compact()),
    )


__all__ = [
    "ChapterCommit",
    "build_chapter_commit",
    "to_dict",
    "from_dict",
]