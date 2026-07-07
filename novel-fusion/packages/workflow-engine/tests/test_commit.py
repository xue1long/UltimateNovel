"""Tests for ``workflow_pkg.commit`` (Phase 1 W3).

The CHAPTER_COMMIT protocol is the canonical transition from a pre-commit
state (REVISED or QUALITY_GATED) to COMMITTED. These tests lock in:

* ``ChapterCommit`` rejects ``post_state != COMMITTED`` (commit is a
  one-way trip; redo has its own factory in a future phase)
* ``ChapterCommit`` rejects ``pre_state`` outside ``PRE_COMMIT_STATES``
  (enforces the no-skip doctrine)
* ``build_chapter_commit`` derives a stable, content-addressed
  ``commit_id`` (chapter-id + compact UTC timestamp)
* ``to_dict`` / ``from_dict`` round-trip losslessly
* Coercion: ``pre_state`` / ``post_state`` accept both ``WorkflowState``
  and raw strings on the way in
"""
from __future__ import annotations

import re

import pytest

from workflow_pkg import (
    ChapterCommit,
    PRE_COMMIT_STATES,
    build_chapter_commit,
    from_dict,
    to_dict,
)
from workflow_pkg.state_machine import WorkflowState


# ---------- Test helpers ----------------------------------------------------

def _sample_commit_kwargs(pre_state: WorkflowState = WorkflowState.QUALITY_GATED):
    """Return a baseline kwargs dict for building a commit."""
    return {
        "task_id": "task-001",
        "chapter_id": "ch_005",
        "pre_state": pre_state,
        "delta": {
            "new_files": ["正文/chapters/ch_005.md"],
            "modified_files": ["大纲/pacing.json"],
        },
        "foreshadow_transitions": [
            {"thread_id": "thread-7", "from": "planted", "to": "building"},
        ],
        "lvp_trace": {
            "load": {"bible": "<bible>", "active_foreshadows": [], "outline": "<o>", "voice": "<v>"},
            "verify": {"bible_consistency": True, "foreshadow_consistency": True, "voice_match": True},
            "persist": {"ok": True, "persisted_to": ["state.json", "memory.db"]},
        },
    }


# ---------- Factory + invariants --------------------------------------------

def test_build_chapter_commit_sets_post_state_to_committed() -> None:
    """The factory always produces post_state == COMMITTED."""
    c = build_chapter_commit(**_sample_commit_kwargs())
    assert c.post_state is WorkflowState.COMMITTED


def test_build_chapter_commit_accepts_revised_as_pre_state() -> None:
    """``REVISED`` is a valid pre_state in V1.4 (for degraded commits when devloop
    retries are exhausted and the orchestrator falls back to REVISED -> commit)."""
    c = build_chapter_commit(**_sample_commit_kwargs(pre_state=WorkflowState.REVISED))
    assert c.pre_state is WorkflowState.REVISED


def test_build_chapter_commit_accepts_quality_gated_as_pre_state() -> None:
    """``QUALITY_GATED`` is a valid pre_state (the second pre-commit state)."""
    c = build_chapter_commit(
        **_sample_commit_kwargs(pre_state=WorkflowState.QUALITY_GATED)
    )
    assert c.pre_state is WorkflowState.QUALITY_GATED


def test_build_chapter_commit_rejects_non_pre_commit_state() -> None:
    """``DRAFTED`` is *not* a pre-commit state; factory must reject."""
    with pytest.raises(ValueError):
        build_chapter_commit(**_sample_commit_kwargs(pre_state=WorkflowState.DRAFTED))


def test_build_chapter_commit_rejects_outline_as_pre_state() -> None:
    """``OUTLINE`` is not a pre-commit state; skipping straight to commit
    would violate the no-skip doctrine."""
    with pytest.raises(ValueError):
        build_chapter_commit(**_sample_commit_kwargs(pre_state=WorkflowState.OUTLINE))


def test_build_chapter_commit_chapter_id_in_commit_id() -> None:
    """The commit_id embeds the chapter id for trace uniqueness."""
    c = build_chapter_commit(**_sample_commit_kwargs())
    assert "ch_005" in c.commit_id
    # commit_id has the canonical "chapter-<id>-<ts>" form
    assert re.match(r"^chapter-ch_005-\d{8}T\d{6}Z$", c.commit_id)


def test_build_chapter_commit_created_at_is_compact_iso() -> None:
    """``created_at`` is the same compact ISO used in the commit_id."""
    c = build_chapter_commit(**_sample_commit_kwargs())
    assert re.match(r"^\d{8}T\d{6}Z$", c.created_at)
    # The commit_id and created_at share the same timestamp suffix.
    assert c.commit_id.endswith(c.created_at)


# ---------- Direct ChapterCommit construction --------------------------------

def test_chapter_commit_rejects_non_committed_post_state() -> None:
    """Building a ChapterCommit directly with post_state != COMMITTED raises."""
    with pytest.raises(ValueError) as exc_info:
        ChapterCommit(
            commit_id="x",
            task_id="t",
            chapter_id="ch_005",
            pre_state=WorkflowState.REVISED,
            post_state=WorkflowState.REVISED,  # wrong
            delta={},
            foreshadow_transitions=[],
            load_verify_persist={},
        )
    assert "COMMITTED" in str(exc_info.value)


def test_chapter_commit_rejects_non_pre_commit_pre_state() -> None:
    """Building a ChapterCommit directly with pre_state outside the
    pre-commit set raises (the no-skip doctrine guard)."""
    with pytest.raises(ValueError) as exc_info:
        ChapterCommit(
            commit_id="x",
            task_id="t",
            chapter_id="ch_005",
            pre_state=WorkflowState.DRAFTED,  # not in PRE_COMMIT_STATES
            post_state=WorkflowState.COMMITTED,
            delta={},
            foreshadow_transitions=[],
            load_verify_persist={},
        )
    assert "PRE_COMMIT_STATES" in str(exc_info.value)


def test_chapter_commit_rejects_completed_as_pre_state() -> None:
    """``COMMITTED`` cannot be its own pre_state."""
    assert WorkflowState.COMMITTED not in PRE_COMMIT_STATES
    with pytest.raises(ValueError):
        ChapterCommit(
            commit_id="x",
            task_id="t",
            chapter_id="ch_005",
            pre_state=WorkflowState.COMMITTED,
            post_state=WorkflowState.COMMITTED,
            delta={},
            foreshadow_transitions=[],
            load_verify_persist={},
        )


# ---------- Round-trip serialization -----------------------------------------

def test_to_dict_from_dict_roundtrip() -> None:
    """``to_dict`` → ``from_dict`` is a lossless round-trip."""
    c = build_chapter_commit(**_sample_commit_kwargs())
    d = to_dict(c)
    c2 = from_dict(d)
    d2 = to_dict(c2)
    assert d == d2


def test_to_dict_emits_states_as_strings() -> None:
    """``to_dict`` serializes ``pre_state`` / ``post_state`` as strings
    (for JSON / progress.log compatibility)."""
    c = build_chapter_commit(**_sample_commit_kwargs())
    d = to_dict(c)
    assert d["pre_state"] == "quality_gated"  # V1.4 default pre_state
    assert d["post_state"] == "committed"


def test_from_dict_rejects_invalid_pre_state_string() -> None:
    """A bogus pre_state string must not pass the round-trip."""
    d = to_dict(build_chapter_commit(**_sample_commit_kwargs()))
    d["pre_state"] = "not-a-real-state"
    with pytest.raises(ValueError):
        from_dict(d)


def test_from_dict_rejects_missing_keys() -> None:
    """A dict missing required keys must raise KeyError."""
    d = to_dict(build_chapter_commit(**_sample_commit_kwargs()))
    del d["chapter_id"]
    with pytest.raises(KeyError):
        from_dict(d)


def test_from_dict_accepts_workflow_state_object() -> None:
    """``from_dict`` accepts ``WorkflowState`` instances (not just strings)."""
    c = build_chapter_commit(**_sample_commit_kwargs())
    d = to_dict(c)
    d["pre_state"] = WorkflowState.REVISED  # as object, not string
    d["post_state"] = WorkflowState.COMMITTED
    c2 = from_dict(d)
    assert c2.pre_state is WorkflowState.REVISED
    assert c2.post_state is WorkflowState.COMMITTED
