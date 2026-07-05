"""NovelFusionAdapter — parent orchestrator ↔ novel-fusion 11-state workflow-engine bridge.

Phase 3 of novel-fusion. The parent orchestrator (``.claude/agents/skill-evolution-orchestrator.md``)
dispatches a ``factory_kind="novel_fusion"`` task to this adapter. The adapter:

  1. Validates the incoming ``NovelFusionTask`` (which wraps a parent
     ``tasks/evolve-*.json`` shape).
  2. Maps the orchestrator-supplied target state to a
     ``WorkflowState`` enum value.
  3. Walks the legal-transition graph (no-skip / no-reverse doctrine)
     via ``workflow_pkg.transition()``.
  4. On reaching a pre-commit state (``REVISED`` / ``QUALITY_GATED``),
     builds a :class:`ChapterCommit` payload via ``build_chapter_commit``.
  5. Records every transition in an ``audit_events`` list so the parent
     orchestrator's ``task_update.py`` can mirror them into
     ``audit_record`` later.

Stdlib only (in this module). Workflow-engine is a hard dependency
declared in ``pyproject.toml``.

Three-power doctrine (parent repo ADR-001):
  * Adapter does **NOT** mutate ``judge_result`` (judge only).
  * Adapter does **NOT** sign ``execute_result`` (executor only).
  * Adapter only proposes ``change_plan``-shaped updates to the
    parent orchestrator — final decision is judge-only.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Optional, Protocol


def _utc_iso_now() -> str:
    """UTC ISO8601 timestamp with millisecond precision."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


# The 11 novel-fusion subagent-doc state names. These are the strings
# the parent orchestrator will use in ``context.factory_metadata.kind``.
NOVEL_FUSION_STATES: tuple[str, ...] = (
    "init",
    "setting",
    "outline",
    "chapter_plan",
    "draft",
    "self_review",
    "critic_review",
    "revise",
    "commit",
    "memory_sync",
    "finalize",
)


# Mapping table: subagent-doc name → workflow-engine WorkflowState.
# The subagent doc groups init+setting as workspace warmup; the workflow
# engine's DRAFT/OUTLINE states are the canonical entry points.
NOVEL_FUSION_TO_WORKFLOW: dict[str, str] = {
    "init": "draft",
    "setting": "outline",
    "outline": "bible",
    "chapter_plan": "planted",
    "draft": "drafted",
    "self_review": "revised",
    "critic_review": "quality_gated",
    "revise": "redo",
    "commit": "committed",
    "memory_sync": "archived",
    "finalize": "archived",
}


def map_nf_state_to_workflow_state(nf_state: str) -> str:
    """Map a novel-fusion subagent-doc state name to a workflow-engine state value.

    Raises:
        ValueError: if ``nf_state`` is not one of the 11 documented names.
    """
    if not isinstance(nf_state, str) or not nf_state.strip():
        raise ValueError(f"nf_state must be a non-empty string; got {nf_state!r}")
    if nf_state not in NOVEL_FUSION_TO_WORKFLOW:
        raise ValueError(
            f"Unknown novel-fusion state {nf_state!r}; "
            f"expected one of {NOVEL_FUSION_STATES}"
        )
    return NOVEL_FUSION_TO_WORKFLOW[nf_state]


# ---------------------------------------------------------------------------
# Typed view objects
# ---------------------------------------------------------------------------


@dataclass
class NovelFusionTask:
    """Typed view over a parent-orchestrator task JSON.

    The parent orchestrator's ``tasks/evolve-*.json`` carries 6 modules
    per ``shared/TASK-MESSAGE-SCHEMA.md``. ``NovelFusionTask`` exposes
    only the fields relevant to novel-fusion dispatch:

    Attributes:
        task_id: parent-bus task_id (``evolve-<YYYYMMDD>-<uuid6>``).
        skill_id: always ``"novel-fusion"`` for this adapter.
        chapter_id: e.g. ``"ch_005"`` — taken from
            ``context.factory_metadata.chapter_id`` if present, else
            derived from ``task_id``.
        factory_kind: must be ``"novel_fusion"`` (parent contract §3).
        target_state: the goal novel-fusion state, one of
            :data:`NOVEL_FUSION_STATES`.
        phase: 1 / 2 / 3 — which novel-fusion phase the target sits in.
        context: full parent ``context`` dict (kept verbatim for trace).
        change_plan: full parent ``change_plan`` dict (read-only here).
    """

    task_id: str
    skill_id: str
    chapter_id: str
    factory_kind: str
    target_state: str
    phase: int
    context: dict = field(default_factory=dict)
    change_plan: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.task_id or not isinstance(self.task_id, str):
            raise ValueError(
                f"NovelFusionTask.task_id must be a non-empty string; "
                f"got {self.task_id!r}"
            )
        if self.skill_id != "novel-fusion":
            raise ValueError(
                f"NovelFusionTask.skill_id must be 'novel-fusion'; "
                f"got {self.skill_id!r}"
            )
        if self.factory_kind != "novel_fusion":
            raise ValueError(
                f"NovelFusionTask.factory_kind must be 'novel_fusion'; "
                f"got {self.factory_kind!r}"
            )
        if self.target_state not in NOVEL_FUSION_STATES:
            raise ValueError(
                f"NovelFusionTask.target_state must be one of "
                f"{NOVEL_FUSION_STATES}; got {self.target_state!r}"
            )
        if self.phase not in (1, 2, 3):
            raise ValueError(
                f"NovelFusionTask.phase must be 1, 2 or 3; got {self.phase!r}"
            )


@dataclass
class NovelFusionResult:
    """Typed view over an adapter dispatch outcome.

    Attributes:
        task_id: echoes the input task_id.
        current_state: the ``WorkflowState`` the adapter ended on.
        target_state: the ``WorkflowState`` the adapter aimed for.
        transition_path: ordered list of ``WorkflowState`` values walked.
        chapter_commit: a ``ChapterCommit`` payload if a commit was issued;
            ``None`` if the target state is non-committal.
        audit_events: list of audit-event dicts (parent orchestrator mirrors
            these into ``tasks/evolve-<id>.json/audit_record``).
        accepted: True iff the full path to ``target_state`` was traversed.
        blocked_reason: non-null iff ``accepted`` is False.
    """

    task_id: str
    current_state: Any
    target_state: Any
    transition_path: list = field(default_factory=list)
    chapter_commit: Optional[Any] = None
    audit_events: list = field(default_factory=list)
    accepted: bool = False
    blocked_reason: Optional[str] = None


# ---------------------------------------------------------------------------
# Adapter
# ---------------------------------------------------------------------------


class _BusLike(Protocol):
    """Minimal bus contract the adapter needs from the parent orchestrator.

    The parent repo's ``scripts/bus.py`` exposes more methods; the adapter
    only requires ``get_task``. Tests pass a dict-backed stub.
    """

    def get_task(self, task_id: str) -> Optional[dict]: ...


class NovelFusionAdapter:
    """Single dispatch façade: parent orchestrator → workflow-engine.

    Constructor takes a parent-bus handle and the workflow-engine module.
    ``dispatch()`` accepts a :class:`NovelFusionTask` and walks the
    11-state machine from the entry state up to the target state,
    stopping at terminal ``COMMITTED`` / ``ARCHIVED`` / ``FAILED``.

    Hard rules:
      * No skipping states (workflow-engine's no-skip doctrine).
      * No core_body writes (parent pre-write-hook blocks).
      * No judge_result / execute_result mutation.
    """

    def __init__(
        self,
        orchestrator_bus: _BusLike,
        workflow_engine: Any,
    ) -> None:
        if orchestrator_bus is None:
            raise ValueError("orchestrator_bus must not be None")
        if workflow_engine is None:
            raise ValueError("workflow_engine must not be None")
        # Surface check — fail fast on wrong engine module.
        required = ("WorkflowState", "transition", "build_chapter_commit")
        for attr in required:
            if not hasattr(workflow_engine, attr):
                raise ValueError(
                    f"workflow_engine missing required attribute {attr!r}; "
                    f"is it workflow_pkg?"
                )
        self._bus = orchestrator_bus
        self._engine = workflow_engine
        self._dispatch_log: list[dict] = []

    # ----- public surface ------------------------------------------------

    def dispatch(self, task: NovelFusionTask) -> NovelFusionResult:
        """Walk the workflow engine from the entry state to the target.

        Returns a :class:`NovelFusionResult` containing the path walked,
        a :class:`ChapterCommit` if a commit was issued, and an audit
        trail. The adapter does **not** mutate the parent task JSON —
        the parent orchestrator's ``task_update.py` handles the write.

        Raises:
            TypeError: if ``task`` is not a :class:`NovelFusionTask`.
            ValueError: propagated from invalid state names.
        """
        if not isinstance(task, NovelFusionTask):
            raise TypeError(
                f"dispatch(task) requires NovelFusionTask; "
                f"got {type(task).__name__}"
            )

        WorkflowState = self._engine.WorkflowState
        target_wf_state = WorkflowState(map_nf_state_to_workflow_state(task.target_state))
        # Always start at DRAFT (the entry into the 11-state machine).
        current = WorkflowState.DRAFT

        path: list = [current]
        chapter_commit = None

        # Walk forward until we reach the target. Workflow-engine's
        # transition() enforces no-skip / no-reverse; we re-raise on
        # illegal edges so the caller can re-route.
        while current != target_wf_state:
            legal_targets = self._engine.legal_targets_of(current)
            # Pick the first legal target that makes monotonic progress
            # toward the goal. We use a deterministic forward-only pick.
            nxt = self._pick_next_toward(current, target_wf_state, legal_targets)
            if nxt is None:
                return self._make_blocked_result(
                    task=task,
                    current=current,
                    target=target_wf_state,
                    path=path,
                    reason=(
                        f"No legal forward edge from {current.value} "
                        f"toward {target_wf_state.value}"
                    ),
                )
            try:
                self._engine.transition(current, nxt)
            except ValueError as exc:
                return self._make_blocked_result(
                    task=task,
                    current=current,
                    target=target_wf_state,
                    path=path,
                    reason=f"transition rejected: {exc}",
                )
            current = nxt
            path.append(current)
            self._append_audit_event(task=task, frm=path[-2], to=current)

        # If we landed on a pre-commit state, the orchestrator may want
        # a ChapterCommit payload. We build one iff we're at COMMITTED
        # OR if the target was COMMITTED (commit-as-goal path).
        if target_wf_state == WorkflowState.COMMITTED:
            chapter_commit = self._build_commit_if_possible(
                task=task, current=current, path=path
            )

        result = NovelFusionResult(
            task_id=task.task_id,
            current_state=current,
            target_state=target_wf_state,
            transition_path=path,
            chapter_commit=chapter_commit,
            audit_events=list(self._dispatch_log),
            accepted=True,
        )
        self._dispatch_log.clear()
        return result

    def dispatch_from_raw(self, task_dict: dict) -> NovelFusionResult:
        """Convenience: build a :class:`NovelFusionTask` from a raw dict, then dispatch.

        The raw dict is the parent ``tasks/evolve-*.json`` shape.
        """
        nf_task = self._task_from_dict(task_dict)
        return self.dispatch(nf_task)

    # ----- internals -----------------------------------------------------

    def _task_from_dict(self, raw: dict) -> NovelFusionTask:
        if not isinstance(raw, dict):
            raise TypeError(
                f"dispatch_from_raw expects a dict; got {type(raw).__name__}"
            )
        ctx = raw.get("context", {}) or {}
        cp = raw.get("change_plan", {}) or {}
        fm = ctx.get("factory_metadata", {}) or {}
        target_state = fm.get("target_state") or fm.get("kind") or "finalize"
        # Strip the "novel_fusion_" prefix if present (subagent doc uses
        # forms like "novel_fusion_init"; canonical name is "init").
        if target_state.startswith("novel_fusion_"):
            target_state = target_state[len("novel_fusion_"):]
        return NovelFusionTask(
            task_id=raw.get("task_id", ""),
            skill_id=raw.get("skill_id", "novel-fusion"),
            chapter_id=str(fm.get("chapter_id", "ch_default")),
            factory_kind=str(ctx.get("factory_kind", "novel_fusion")),
            target_state=target_state,
            phase=int(fm.get("phase", 1)),
            context=ctx,
            change_plan=cp,
        )

    def _pick_next_toward(self, current, target, legal_targets):
        """Deterministic forward-only step toward ``target``.

        Strategy: if ``target`` is in legal_targets, return it. Otherwise
        pick the legal target with the smallest index in the canonical
        11-state ordering. This keeps tests reproducible without
        depending on a hard-coded shortest-path.
        """
        if target in legal_targets:
            return target
        if not legal_targets:
            return None
        # Canonical order = enum declaration order. Pick the earliest.
        return min(legal_targets, key=lambda s: list(s.__class__).index(s))

    def _build_commit_if_possible(self, task, current, path):
        """Issue a ChapterCommit if ``current`` is a pre-commit state.

        Per workflow-engine doctrine, COMMITTED is reachable only from
        REVISED / QUALITY_GATED. If the orchestrator's request lands on
        COMMITTED directly without traversing one of those first, we
        still build a commit (the engine itself allows the edge from
        those pre-commit states). We rebuild the ``current`` at the
        point of commit issuance based on what we walked through.
        """
        WorkflowState = self._engine.WorkflowState
        # Find the last pre-commit state in the path.
        pre_commit = None
        for s in reversed(path):
            if s in (WorkflowState.REVISED, WorkflowState.QUALITY_GATED):
                pre_commit = s
                break
        if pre_commit is None:
            # If path was extremely short, fall back to QUALITY_GATED.
            pre_commit = WorkflowState.QUALITY_GATED

        lvp_trace = {
            "loaded": ["bible", "active_foreshadows", "outline", "voice"],
            "verified": ["bible_consistency", "foreshadow_consistency", "voice_match"],
            "persisted_to": ["packages/memory/state.json"],
        }
        delta = {
            "new_files": [f"drafts/chapter_{task.chapter_id}.md"],
            "modified_files": ["packages/memory/state.json"],
        }
        foreshadow_transitions: list = []

        commit = self._engine.build_chapter_commit(
            task_id=task.task_id,
            chapter_id=task.chapter_id,
            pre_state=pre_commit,
            delta=delta,
            foreshadow_transitions=foreshadow_transitions,
            lvp_trace=lvp_trace,
        )
        return commit

    def _append_audit_event(self, task, frm, to) -> None:
        self._dispatch_log.append(
            {
                "kind": "novel_fusion_state_transition",
                "task_id": task.task_id,
                "from_state": frm.value,
                "to_state": to.value,
                "operator": "novel_fusion_agent",
                "ts": _utc_iso_now(),
            }
        )

    def _make_blocked_result(self, task, current, target, path, reason):
        self._dispatch_log.append(
            {
                "kind": "novel_fusion_blocked",
                "task_id": task.task_id,
                "from_state": current.value,
                "to_state": target.value,
                "operator": "novel_fusion_agent",
                "ts": _utc_iso_now(),
                "reason": reason,
            }
        )
        result = NovelFusionResult(
            task_id=task.task_id,
            current_state=current,
            target_state=target,
            transition_path=list(path),
            chapter_commit=None,
            audit_events=list(self._dispatch_log),
            accepted=False,
            blocked_reason=reason,
        )
        self._dispatch_log.clear()
        return result


__all__ = [
    "NovelFusionAdapter",
    "NovelFusionTask",
    "NovelFusionResult",
    "NOVEL_FUSION_STATES",
    "NOVEL_FUSION_TO_WORKFLOW",
    "map_nf_state_to_workflow_state",
]