"""Tests for ``publishing_cover_scheduler.daily_commit`` (V1.7 W8 — real L3 gate)."""
from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from publishing_cover_scheduler.daily_commit import (
    PersistBlockedError,
    _build_load_fn,
    _build_persist_fn,
    _build_verify_fn,
    commit_one_chapter,
)


# ---------------------------------------------------------------------------
# W1 contract — preserved (stub shape)
# ---------------------------------------------------------------------------


def test_commit_one_chapter_returns_committed_dict(tmp_path: Path) -> None:
    """W1 contract: real impl also returns a dict with state-shaped keys.

    The W1 stub returned ``{"commit_id": "...", "state": "committed", ...}``.
    The W8 real impl returns ``{"status": "commit", "commit_id": "...",
    ...}`` but should still surface ``commit_id`` + ``chapter_id`` +
    ``blocked_reason`` so callers can downgrade gracefully.
    """
    # Create the chapter file so LOAD succeeds.
    chapters = tmp_path / "chapters"
    chapters.mkdir()
    (chapters / "ch-001.md").write_text("# Chapter 1\nThe lantern flickers.", encoding="utf-8")
    result = commit_one_chapter(tmp_path, chapter_id="ch-001")
    assert isinstance(result, dict)
    # W8 happy path.
    assert result["status"] == "commit"
    assert result["chapter_id"] == "ch-001"
    assert isinstance(result["commit_id"], str) and result["commit_id"]


def test_commit_one_chapter_is_idempotent_shape(tmp_path: Path) -> None:
    """W1: Two calls yield the same shape (commit_id itself may differ)."""
    chapters = tmp_path / "chapters"
    chapters.mkdir()
    (chapters / "ch-002.md").write_text("# Chapter 2\nThe mirror clears.", encoding="utf-8")
    a = commit_one_chapter(tmp_path, "ch-002")
    b = commit_one_chapter(tmp_path, "ch-002")
    assert set(a.keys()) == set(b.keys())
    assert a["status"] == b["status"] == "commit"
    assert a["chapter_id"] == b["chapter_id"]
    # commit_ids may differ (UUID-derived) — but each is a non-empty string.
    assert isinstance(a["commit_id"], str) and a["commit_id"]
    assert isinstance(b["commit_id"], str) and b["commit_id"]


# ---------------------------------------------------------------------------
# W8-3: L3 commit gate integration
# ---------------------------------------------------------------------------


def test_daily_commit_calls_l3_gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``commit_one_chapter`` calls ``workflow_pkg.persist.commit_chapter_with_gate``.

    We patch the gate to return a controlled ``(ok, PersistResult)`` pair and
    assert that ``commit_one_chapter`` surfaces the gate's output with
    ``status='commit'`` and a populated ``commit_id``.
    """
    chapters = tmp_path / "chapters"
    chapters.mkdir()
    (chapters / "ch-001.md").write_text("# Chapter 1", encoding="utf-8")

    captured: dict[str, object] = {}

    class _FakeResult:
        def __init__(self, ok: bool, persisted_to: list[str], blocked_reason: str | None) -> None:
            self.ok = ok
            self.persisted_to = persisted_to
            self.blocked_reason = blocked_reason

    def fake_gate(chapter_md, load_fn, verify_fn, persist_fn):
        captured["chapter_md"] = chapter_md
        captured["load_fn"] = load_fn
        captured["verify_fn"] = verify_fn
        captured["persist_fn"] = persist_fn
        return True, _FakeResult(True, ["state.json", "memory.db"], None)

    fake_pkg = MagicMock()
    fake_pkg.commit_chapter_with_gate = fake_gate
    monkeypatch.setitem(
        __import__("sys").modules,
        "workflow_pkg",
        MagicMock(persist=MagicMock(commit_chapter_with_gate=fake_gate)),
    )
    monkeypatch.setitem(
        __import__("sys").modules,
        "workflow_pkg.persist",
        MagicMock(commit_chapter_with_gate=fake_gate),
    )

    result = commit_one_chapter(tmp_path, chapter_id="ch-001", project_id="proj-x")
    assert result["status"] == "commit"
    assert result["chapter_id"] == "ch-001"
    # L3 gate was called with chapter_md, load_fn, verify_fn, persist_fn
    assert captured["chapter_md"] == ""
    assert callable(captured["load_fn"])
    assert callable(captured["verify_fn"])
    assert callable(captured["persist_fn"])


def test_daily_commit_emits_ws_event_on_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On success, ``commit_one_chapter`` emits a ``commit`` event via web_monolith.ws.

    The WS layer is mocked; we verify:
    * ``emit`` is imported and called.
    * The kind is ``commit`` and the payload includes ``commit_id``.
    """
    chapters = tmp_path / "chapters"
    chapters.mkdir()
    (chapters / "ch-001.md").write_text("# Chapter 1", encoding="utf-8")

    captured: dict[str, object] = {}

    async def fake_emit(kind, project_id, chapter_id, *, payload=None, **_):
        captured["kind"] = kind
        captured["project_id"] = project_id
        captured["chapter_id"] = chapter_id
        captured["payload"] = payload
        return 1

    fake_ws_module = MagicMock()
    fake_ws_module.emit = fake_emit

    # Patch the WS module so the daily_commit's import resolves.
    monkeypatch.setitem(
        __import__("sys").modules,
        "web_monolith.ws",
        fake_ws_module,
    )

    # Also patch the L3 gate so the call returns a controlled success.
    class _FakeResult:
        ok = True
        persisted_to = ["state.json"]
        blocked_reason = None

    def fake_gate(chapter_md, load_fn, verify_fn, persist_fn):
        return True, _FakeResult()

    monkeypatch.setitem(
        __import__("sys").modules,
        "workflow_pkg",
        MagicMock(persist=MagicMock(commit_chapter_with_gate=fake_gate)),
    )
    monkeypatch.setitem(
        __import__("sys").modules,
        "workflow_pkg.persist",
        MagicMock(commit_chapter_with_gate=fake_gate),
    )

    result = commit_one_chapter(tmp_path, chapter_id="ch-001", project_id="proj-y")
    assert result["status"] == "commit"
    assert captured["kind"] == "commit"
    assert captured["chapter_id"] == "ch-001"
    assert captured["project_id"] == "proj-y"
    assert (captured["payload"] or {}).get("commit_id") == result["commit_id"]


def test_daily_commit_emits_failed_event_on_block(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When the gate blocks, ``commit_one_chapter`` emits a ``failed`` event.

    We force ``verify_fail=True`` so the L3 gate returns ``ok=False`` at the
    VERIFY step; the function must surface ``status='block'`` and emit the
    WS ``failed`` event before returning.
    """
    chapters = tmp_path / "chapters"
    chapters.mkdir()
    (chapters / "ch-001.md").write_text("# Chapter 1", encoding="utf-8")

    captured: dict[str, object] = {}

    async def fake_emit(kind, project_id, chapter_id, *, payload=None, **_):
        captured["kind"] = kind
        captured["chapter_id"] = chapter_id
        captured["payload"] = payload
        return 1

    fake_ws_module = MagicMock()
    fake_ws_module.emit = fake_emit
    monkeypatch.setitem(__import__("sys").modules, "web_monolith.ws", fake_ws_module)

    result = commit_one_chapter(
        tmp_path, chapter_id="ch-001", project_id="proj-z", verify_fail=True
    )
    assert result["status"] == "block"
    assert result["commit_id"] is None
    assert isinstance(result["blocked_reason"], str) and result["blocked_reason"]
    # WS event kind must be ``failed``.
    assert captured["kind"] == "failed"
    assert captured["chapter_id"] == "ch-001"
    assert (captured["payload"] or {}).get("blocked_reason")


def test_daily_commit_handles_missing_chapter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When the chapter file is absent, the L3 gate blocks + we emit ``failed``.

    Builds a project_root with no chapters/ directory at all and asserts the
    function returns ``status='block'`` with a populated ``blocked_reason``.
    """
    # Deliberately do *not* create chapters/ — so the default loader returns
    # missing=True and the load_fn synthesises a missing ``bible`` segment.
    captured: dict[str, object] = {}

    async def fake_emit(kind, project_id, chapter_id, *, payload=None, **_):
        captured["kind"] = kind
        captured["chapter_id"] = chapter_id
        captured["payload"] = payload
        return 1

    monkeypatch.setitem(
        __import__("sys").modules,
        "web_monolith.ws",
        MagicMock(emit=fake_emit),
    )

    result = commit_one_chapter(tmp_path, chapter_id="ghost-chapter")
    assert result["status"] == "block"
    assert result["commit_id"] is None
    assert "LOAD" in (result["blocked_reason"] or "") or "missing" in (result["blocked_reason"] or "")
    # WS event was emitted (kind=failed).
    assert captured["kind"] == "failed"
    assert captured["chapter_id"] == "ghost-chapter"


# ---------------------------------------------------------------------------
# Helpers — exercise the internal builders directly to lock their shape
# ---------------------------------------------------------------------------


def test_build_load_fn_returns_required_segments(tmp_path: Path) -> None:
    """``_build_load_fn`` produces a loader returning all 4 required segments."""
    chapters = tmp_path / "chapters"
    chapters.mkdir()
    (chapters / "ch-x.md").write_text("# X\nThe chapter body.", encoding="utf-8")
    load = _build_load_fn(tmp_path, "ch-x")
    loaded = load(["bible", "active_foreshadows", "outline", "voice"])
    assert set(loaded.keys()) == {"bible", "active_foreshadows", "outline", "voice"}
    # All non-null values.
    assert all(v is not None for v in loaded.values())


def test_build_verify_fn_passes_and_can_fail() -> None:
    """``_build_verify_fn(False)`` reports all checks truthy; ``(True)`` fails voice_match."""
    pass_v = _build_verify_fn(force_verify_fail=False)({})
    fail_v = _build_verify_fn(force_verify_fail=True)({})
    assert pass_v == {
        "bible_consistency": True,
        "foreshadow_consistency": True,
        "voice_match": True,
    }
    assert fail_v["voice_match"] is False


def test_build_persist_fn_returns_persist_result_dict() -> None:
    """``_build_persist_fn`` returns a dict shaped like ``PersistResult.ok=True``."""
    persist = _build_persist_fn()
    out = persist({"chapter_md": "x"})
    assert isinstance(out, dict)
    assert out["ok"] is True
    assert isinstance(out["persisted_to"], list) and out["persisted_to"]
    assert isinstance(out["commit_id"], str) and out["commit_id"].startswith("commit-")


def test_persist_blocked_error_is_subclass_of_runtime_error() -> None:
    """``PersistBlockedError`` is a ``RuntimeError``, not a ``ValueError``.

    Distinct from :class:`MissingApiKeyError` (a ``ValueError``) so callers
    can tell misconfiguration apart from policy blocks.
    """
    err = PersistBlockedError("LOAD missing required segments: ['bible']")
    assert isinstance(err, RuntimeError)
    assert not isinstance(err, ValueError)
    assert "LOAD missing required segments" in str(err)
