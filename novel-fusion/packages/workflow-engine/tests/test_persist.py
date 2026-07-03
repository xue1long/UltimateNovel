"""Tests for ``workflow_pkg.persist`` (Phase 1 W3).

The LOAD → VERIFY → PERSIST gate is the structural defense against the
"fake PERSIST" bug: a commit that reports success but did not actually
write anything. These tests verify:

* The required segments / verifications lists are present and stable
* The happy path: all 3 sub-steps pass → ``ok=True`` with non-empty
  ``persisted_to``
* A missing segment blocks the gate at LOAD
* A failing verification blocks the gate at VERIFY
* A PERSIST that does not report ``persisted_to`` is treated as a
  fake PERSIST and blocked (this is the headline guarantee)
* Exceptions in any of the 3 sub-steps block the gate (rather than
  propagating, so a flaky writer does not crash the orchestrator)
* ``PersistResult.to_dict()`` round-trips cleanly for embedding in
  :class:`ChapterCommit.load_verify_persist`
"""
from __future__ import annotations

import pytest

from workflow_pkg import (
    REQUIRED_SEGMENTS,
    REQUIRED_VERIFICATIONS,
    PersistResult,
    commit_chapter_with_gate,
)


# ---------- Required-set surface --------------------------------------------

def test_required_segments_include_bible_outline_voice_foreshadow() -> None:
    """The required LOAD segments match the L2 memory contract."""
    assert set(REQUIRED_SEGMENTS) == {
        "bible",
        "active_foreshadows",
        "outline",
        "voice",
    }


def test_required_verifications_are_the_three_consistency_checks() -> None:
    """The required VERIFY checks cover bible / foreshadow / voice."""
    assert set(REQUIRED_VERIFICATIONS) == {
        "bible_consistency",
        "foreshadow_consistency",
        "voice_match",
    }


# ---------- Happy path -------------------------------------------------------

def _good_load(segs=None):
    if segs is None:
        segs = list(REQUIRED_SEGMENTS)
    return {seg: f"<{seg}>" for seg in segs}


def _good_verify(_loaded):
    return {v: True for v in REQUIRED_VERIFICATIONS}


def _good_persist(_ctx):
    return PersistResult(ok=True, persisted_to=["state.json", "memory.db"])


def test_persist_gate_happy_path() -> None:
    """All three sub-steps pass → ok=True with all 4 segments + 3 verifications logged."""
    ok, result = commit_chapter_with_gate(
        "chapter md",
        load_fn=_good_load,
        verify_fn=_good_verify,
        persist_fn=_good_persist,
    )
    assert ok is True
    assert result.ok is True
    assert set(result.loaded) == set(REQUIRED_SEGMENTS)
    assert set(result.verified) == set(REQUIRED_VERIFICATIONS)
    assert set(result.persisted_to) == {"state.json", "memory.db"}
    assert result.blocked_reason is None


# ---------- LOAD failure modes ----------------------------------------------

def test_persist_gate_blocks_when_segment_missing() -> None:
    """LOAD missing a required segment → blocked at step 1."""
    def load_fn(segs):
        # Drop the "voice" segment
        return {seg: f"<{seg}>" for seg in segs if seg != "voice"}

    ok, result = commit_chapter_with_gate(
        "md", load_fn=load_fn, verify_fn=_good_verify, persist_fn=_good_persist,
    )
    assert ok is False
    assert result.ok is False
    assert "LOAD" in (result.blocked_reason or "")
    assert "voice" in (result.blocked_reason or "")
    # The downstream steps never ran.
    assert result.persisted_to == []


def test_persist_gate_blocks_when_load_returns_non_dict() -> None:
    """LOAD must return a dict; anything else is blocked."""
    ok, result = commit_chapter_with_gate(
        "md", load_fn=lambda segs: "not a dict", verify_fn=_good_verify, persist_fn=_good_persist,
    )
    assert ok is False
    assert "LOAD" in (result.blocked_reason or "")


def test_persist_gate_blocks_when_load_raises() -> None:
    """LOAD raising an exception is caught and reported, not propagated."""
    def load_fn(segs):
        raise RuntimeError("disk on fire")

    ok, result = commit_chapter_with_gate(
        "md", load_fn=load_fn, verify_fn=_good_verify, persist_fn=_good_persist,
    )
    assert ok is False
    assert "LOAD raised" in (result.blocked_reason or "")
    assert "RuntimeError" in (result.blocked_reason or "")


# ---------- VERIFY failure modes --------------------------------------------

def test_persist_gate_blocks_when_verification_fails() -> None:
    """A failing verification blocks the gate at step 2."""
    def verify_fn(loaded):
        out = {v: True for v in REQUIRED_VERIFICATIONS}
        out["voice_match"] = False
        return out

    ok, result = commit_chapter_with_gate(
        "md", load_fn=_good_load, verify_fn=verify_fn, persist_fn=_good_persist,
    )
    assert ok is False
    assert "VERIFY" in (result.blocked_reason or "")
    assert "voice_match" in (result.blocked_reason or "")
    # LOAD already succeeded, so its log is present.
    assert set(result.loaded) == set(REQUIRED_SEGMENTS)


def test_persist_gate_blocks_when_verify_returns_non_dict() -> None:
    """VERIFY must return a dict."""
    ok, result = commit_chapter_with_gate(
        "md", load_fn=_good_load, verify_fn=lambda ctx: None, persist_fn=_good_persist,
    )
    assert ok is False
    assert "VERIFY" in (result.blocked_reason or "")


def test_persist_gate_blocks_when_verify_raises() -> None:
    """VERIFY raising an exception is caught and reported, not propagated."""
    def verify_fn(loaded):
        raise ValueError("schema mismatch")

    ok, result = commit_chapter_with_gate(
        "md", load_fn=_good_load, verify_fn=verify_fn, persist_fn=_good_persist,
    )
    assert ok is False
    assert "VERIFY raised" in (result.blocked_reason or "")


# ---------- PERSIST failure modes (the headline guarantee) -------------------

def test_persist_gate_blocks_when_persisted_to_empty() -> None:
    """THE fake PERSIST guard: ok=True with empty ``persisted_to`` is blocked."""
    def persist_fn(ctx):
        return PersistResult(ok=True, persisted_to=[])

    ok, result = commit_chapter_with_gate(
        "md", load_fn=_good_load, verify_fn=_good_verify, persist_fn=persist_fn,
    )
    assert ok is False
    assert "fake PERSIST" in (result.blocked_reason or "")


def test_persist_gate_blocks_when_persist_returns_falsy() -> None:
    """A falsy persist_fn return value is treated as failure."""
    ok, result = commit_chapter_with_gate(
        "md", load_fn=_good_load, verify_fn=_good_verify, persist_fn=lambda ctx: False,
    )
    assert ok is False
    # The blocked_reason is the literal "persist_fn returned falsy".
    assert "persist_fn returned falsy" in (result.blocked_reason or "")


def test_persist_gate_accepts_dict_return_from_persist() -> None:
    """persist_fn may return a dict (coerced into PersistResult)."""
    def persist_fn(ctx):
        return {"ok": True, "persisted_to": ["state.json"]}

    ok, result = commit_chapter_with_gate(
        "md", load_fn=_good_load, verify_fn=_good_verify, persist_fn=persist_fn,
    )
    assert ok is True
    assert result.persisted_to == ["state.json"]


def test_persist_gate_blocks_when_persist_raises() -> None:
    """PERSIST raising an exception is caught and reported, not propagated."""
    def persist_fn(ctx):
        raise OSError("EIO")

    ok, result = commit_chapter_with_gate(
        "md", load_fn=_good_load, verify_fn=_good_verify, persist_fn=persist_fn,
    )
    assert ok is False
    assert "PERSIST raised" in (result.blocked_reason or "")
    assert "OSError" in (result.blocked_reason or "")


# ---------- PersistResult surface -------------------------------------------

def test_persist_result_to_dict_roundtrip() -> None:
    """``PersistResult.to_dict()`` is JSON-friendly."""
    r = PersistResult(
        ok=True,
        loaded=["bible", "outline"],
        verified=["bible_consistency"],
        persisted_to=["state.json"],
    )
    d = r.to_dict()
    assert d == {
        "ok": True,
        "loaded": ["bible", "outline"],
        "verified": ["bible_consistency"],
        "persisted_to": ["state.json"],
        "blocked_reason": None,
    }
