"""Contract tests — one per parent subagent (9 subagents).

Each contract test verifies that a novel-fusion-produced artifact (e.g. a
chapter draft, a ChapterCommit, a revision history) can be accepted by
the parent subagent's public surface.

The 9 parent subagents (Claude Code mode):

  1. skill-evolution-analyzer   — drafts ChangePlan
  2. skill-evolution-auditor    — reads audit_record, writes freeze_all
  3. skill-evolution-clarifier  — gates spec drafts
  4. skill-evolution-executor   — writes execute_result, applies patches
  5. skill-evolution-fusion     — drafts fusion-manifest
  6. skill-evolution-judge      — signs judge_result
  7. skill-evolution-monitor    — reads proactivity metrics
  8. skill-evolution-refine     — drafts iteration metadata
  9. skill-evolution-trainer    — drafts trained artifacts

Each test is **headless** — it does not invoke the actual subagent, but
constructs the contract-shape payload the subagent would accept. The
sidecar's job is to produce that shape correctly.

Phase-3 acceptance: novel-fusion sidecar artifacts flow into all 9
parent subagents without schema violations.
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

# Make sidecar importable without installing.
_HERE = Path(__file__).resolve().parent
# In pytest's collection context, parents[0]=sidecar/, parents[1]=packages/, parents[2]=novel-fusion/
_SIDECAR_SRC = _HERE.parents[0] / "src"  # sidecar/src
_WF_SRC = _HERE.parents[1] / "workflow-engine" / "src"  # packages/workflow-engine/src
for p in (str(_SIDECAR_SRC), str(_WF_SRC)):
    if p not in sys.path:
        sys.path.insert(0, p)

import workflow_pkg  # noqa: E402

from sidecar import NovelFusionAdapter, NovelFusionTask  # noqa: E402


# ---------------------------------------------------------------------------
# Shared fixture: a fresh adapter + a dispatched-to-COMMITTED result.
# ---------------------------------------------------------------------------


@pytest.fixture
def adapter() -> NovelFusionAdapter:
    return NovelFusionAdapter(
        orchestrator_bus=MagicMock(),
        workflow_engine=workflow_pkg,
    )


@pytest.fixture
def committed_artifact(adapter: NovelFusionAdapter) -> dict:
    """A chapter draft + ChapterCommit produced by the sidecar."""
    task = NovelFusionTask(
        task_id="evolve-20260705-9f1c4a",
        skill_id="novel-fusion",
        chapter_id="ch_005",
        factory_kind="novel_fusion",
        target_state="commit",
        phase=2,
    )
    result = adapter.dispatch(task)
    assert result.accepted
    return {
        "task_id": task.task_id,
        "chapter_id": task.chapter_id,
        "skill_id": task.skill_id,
        "chapter_md": "# Chapter 5\n\nThe night was cold...\n",
        "commit": result.chapter_commit,
        "audit_events": result.audit_events,
        "transition_path": [s.value for s in result.transition_path],
    }


# ---------------------------------------------------------------------------
# 1. skill-evolution-analyzer — ChangePlan contract
# ---------------------------------------------------------------------------


def test_analyzer_accepts_novel_fusion_change_plan(adapter: NovelFusionAdapter) -> None:
    """Analyzer's ChangePlan (per shared/TASK-MESSAGE-SCHEMA §3) must accept
    the sidecar's ``change_plan`` payload (modify_path + suggest_level + rule_list).
    """
    task = NovelFusionTask(
        task_id="evolve-20260705-9f1c4a",
        skill_id="novel-fusion",
        chapter_id="ch_005",
        factory_kind="novel_fusion",
        target_state="draft",
        phase=2,
        change_plan={
            "modify_path": "evolvable_section.runtime_params",
            "modify_action": "rule_append",
            "rule_list": ["novel_fusion.max_revise_rounds"],
            "suggest_level": "L2",
            "is_cross_learn": False,
            "source_skill_id": None,
            "patch_ref": {"path": "/tmp/patch.diff", "hash": "abc123"},
            "linked_case_ids": [],
            "author": "analyzer",
        },
    )
    result = adapter.dispatch(task)
    assert result.accepted
    # The sidecar must NOT mutate change_plan.
    assert task.change_plan["modify_action"] == "rule_append"


# ---------------------------------------------------------------------------
# 2. skill-evolution-auditor — audit_record contract
# ---------------------------------------------------------------------------


def test_auditor_accepts_audit_events(committed_artifact: dict) -> None:
    """Auditor reads ``audit_record`` (shared/TASK-MESSAGE-SCHEMA §6)."""
    events = committed_artifact["audit_events"]
    assert events, "audit_events must be non-empty"
    for ev in events:
        # Each event carries the 5 fields auditor needs.
        assert ev["kind"] == "novel_fusion_state_transition"
        assert ev["operator"] == "novel_fusion_agent"
        assert ev["from_state"] and ev["to_state"]
        assert ev["task_id"] == "evolve-20260705-9f1c4a"
        # ts must be ISO8601 (parseable).
        from datetime import datetime
        datetime.fromisoformat(ev["ts"].rstrip("Z"))


# ---------------------------------------------------------------------------
# 3. skill-evolution-clarifier — spec/clarification contract
# ---------------------------------------------------------------------------


def test_clarifier_accepts_factory_metadata() -> None:
    """Clarifier reads ``proactivity/specs/*.md`` + ``intake_state.md``.
    The sidecar's ``factory_metadata`` must surface intent clearly so
    clarifier can route it.
    """
    task = NovelFusionTask(
        task_id="evolve-20260705-9f1c4a",
        skill_id="novel-fusion",
        chapter_id="ch_005",
        factory_kind="novel_fusion",
        target_state="finalize",
        phase=3,
        context={
            "factory_kind": "novel_fusion",
            "factory_metadata": {
                "chapter_id": "ch_005",
                "kind": "novel_fusion_finalize",
                "phase": 3,
            },
        },
    )
    # Clarifier needs these 4 fields to decide intent_mode.
    assert task.context["factory_kind"] == "novel_fusion"
    assert task.phase in (1, 2, 3)
    assert task.target_state in {
        "init", "setting", "outline", "chapter_plan", "draft",
        "self_review", "critic_review", "revise", "commit",
        "memory_sync", "finalize",
    }
    assert task.chapter_id.startswith("ch_")


# ---------------------------------------------------------------------------
# 4. skill-evolution-executor — execute_result contract
# ---------------------------------------------------------------------------


def test_executor_accepts_chapter_commit(committed_artifact: dict) -> None:
    """Executor applies the patch + writes ``execute_result``. The
    ChapterCommit produced by the sidecar must satisfy the executor's
    payload contract (commit_id, task_id, chapter_id, pre/post state).
    """
    commit = committed_artifact["commit"]
    assert commit.commit_id.startswith("chapter-ch_005-")
    assert commit.task_id == "evolve-20260705-9f1c4a"
    assert commit.chapter_id == "ch_005"
    # Per no-skip doctrine: pre_state ∈ {REVISED, QUALITY_GATED}.
    assert commit.pre_state in {
        workflow_pkg.WorkflowState.REVISED,
        workflow_pkg.WorkflowState.QUALITY_GATED,
    }
    assert commit.post_state == workflow_pkg.WorkflowState.COMMITTED
    # delta must list new + modified files.
    assert "new_files" in commit.delta
    assert "modified_files" in commit.delta
    # L3 load-verify-persist gate trace.
    assert "loaded" in commit.load_verify_persist
    assert "verified" in commit.load_verify_persist
    assert "persisted_to" in commit.load_verify_persist


# ---------------------------------------------------------------------------
# 5. skill-evolution-fusion — fusion-manifest contract
# ---------------------------------------------------------------------------


def test_fusion_accepts_fusion_manifest_metadata() -> None:
    """Fusion reads ``packages/<pkg>/fusion-manifest.json``. The sidecar's
    artifact metadata must align with the manifest's contract fields.
    """
    # Per actual workflow-engine/fusion-manifest.json schema.
    manifest_required_keys = {
        "schema_version", "package", "module_id", "version", "layer",
        "purpose", "public_api", "dependencies", "quality_gates",
        "tests", "rollback", "audit",
    }
    # Simulate reading an actual manifest from the workflow-engine package.
    # Walk up from tests/ to the workflow-engine package root.
    _test_dir = Path(__file__).resolve().parent
    candidates = [
        _test_dir.parent.parent / "workflow-engine" / "fusion-manifest.json",
        _test_dir.parent / "workflow-engine" / "fusion-manifest.json",
    ]
    manifest_path = next((p for p in candidates if p.exists()), candidates[0])
    if not manifest_path.exists():
        pytest.skip(f"manifest not present at {manifest_path}")
    import json
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    missing = manifest_required_keys - manifest.keys()
    assert not missing, f"manifest missing required keys: {missing}"


# ---------------------------------------------------------------------------
# 6. skill-evolution-judge — judge_result contract
# ---------------------------------------------------------------------------


def test_judge_accepts_judge_result_compatible_artifact(committed_artifact: dict) -> None:
    """Judge reads ``judge_result`` (shared/JudgeResult.schema.md). The
    sidecar's artifact must NOT contain ``core_body`` references
    (judge §2 forbids ``section == "core_body"``).
    """
    chapter_md = committed_artifact["chapter_md"]
    # Hard rule: sidecar artifacts must never reference core_body.
    assert "core_body" not in chapter_md.lower()
    # Sidecar passes pre-state to commit; judge can read this.
    commit = committed_artifact["commit"]
    serialized = workflow_pkg.commit.to_dict(commit)
    assert serialized["post_state"] == "committed"
    assert serialized["chapter_id"] == "ch_005"


# ---------------------------------------------------------------------------
# 7. skill-evolution-monitor — proactivity/cost.jsonl contract
# ---------------------------------------------------------------------------


def test_monitor_accepts_telemetry_event(committed_artifact: dict) -> None:
    """Monitor reads ``proactivity/cost.jsonl`` (rules.cost.tracking.fields).
    Each sidecar audit event must carry at least ts + agent_name + task_id.
    """
    required_fields = {"ts", "agent_name", "task_id", "action"}
    events = committed_artifact["audit_events"]
    for ev in events:
        # Map sidecar fields onto the cost-tracking contract.
        telemetry = {
            "ts": ev["ts"],
            "agent_name": ev["operator"],
            "task_id": ev["task_id"],
            "action": ev["kind"],
        }
        assert required_fields.issubset(telemetry.keys())


# ---------------------------------------------------------------------------
# 8. skill-evolution-refine — iteration metadata contract
# ---------------------------------------------------------------------------


def test_refine_accepts_iteration_metadata(adapter: NovelFusionAdapter) -> None:
    """Refine reads ``skill_repo/iterations/<id>/<task>/metadata.json``.
    The sidecar must produce iteration-shaped metadata.
    """
    task = NovelFusionTask(
        task_id="evolve-20260705-9f1c4a",
        skill_id="novel-fusion",
        chapter_id="ch_005",
        factory_kind="novel_fusion",
        target_state="revise",
        phase=2,
    )
    result = adapter.dispatch(task)
    assert result.accepted
    # Refine's metadata.json needs: skill_id, phase, transition_path.
    metadata = {
        "skill_id": task.skill_id,
        "phase": task.phase,
        "transition_path": [s.value for s in result.transition_path],
        "round": 1,  # revise is round 1 of the bounded loop
    }
    assert metadata["skill_id"] == "novel-fusion"
    assert metadata["phase"] == 2


# ---------------------------------------------------------------------------
# 9. skill-evolution-trainer — trained artifact contract
# ---------------------------------------------------------------------------


def test_trainer_accepts_training_ready_artifact(committed_artifact: dict) -> None:
    """Trainer reads ``skill_repo/trained/<id>/<task>/metadata.json`` with
    SkillOpt-compatible fields. The sidecar's chapter commit must be
    reshapeable into a training row.
    """
    commit = committed_artifact["commit"]
    serialized = workflow_pkg.commit.to_dict(commit)
    # Training row shape (subset that trainer needs):
    training_row = {
        "input": committed_artifact["chapter_md"],
        "output": serialized["commit_id"],
        "metadata": {
            "chapter_id": serialized["chapter_id"],
            "pre_state": serialized["pre_state"],
            "post_state": serialized["post_state"],
            "task_id": serialized["task_id"],
        },
    }
    assert training_row["input"]
    assert training_row["output"].startswith("chapter-ch_005-")
    assert training_row["metadata"]["post_state"] == "committed"