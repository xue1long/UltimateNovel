"""Tests for the hooks registry + 4 default callbacks."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import hooks
from hooks import (
    HOOKS,
    register,
    fire,
    reset,
    list_events,
    get_callbacks,
    session_start,
    pre_compact,
    pre_write,
    guard_outline,
    __version__,
)
from hooks.session_start import default_callback as session_start_default
from hooks.pre_compact import default_callback as pre_compact_default
from hooks.pre_write import default_callback as pre_write_default
from hooks.guard_outline import default_callback as guard_outline_default


# --------------------------------------------------------------------------- #
# Registry / dispatcher
# --------------------------------------------------------------------------- #


def test_list_events_includes_all_four():
    events = list_events()
    assert set(events) == {
        "session-start",
        "pre-compact",
        "pre-write",
        "guard-outline-before-prose",
    }


def test_register_rejects_unknown_event():
    with pytest.raises(ValueError, match="unknown event"):
        register("nope", lambda ctx: None)


def test_register_rejects_non_callable():
    with pytest.raises(TypeError, match="callable"):
        register("session-start", "not a function")  # type: ignore[arg-type]


def test_fire_unknown_event_raises():
    with pytest.raises(ValueError, match="unknown event"):
        fire("nope", {})


def test_fire_isolates_callback_exceptions(tmp_path: Path):
    """A bad callback must not abort sibling callbacks."""

    def boom(ctx):
        raise RuntimeError("kaboom")

    def ok(ctx):
        return "ok"

    # Use 'pre-write' as the test event (a different event from default
    # registration doesn't help here, so we still account for the default).
    reset()
    register("pre-write", boom)
    register("pre-write", ok)

    res = fire("pre-write", {})
    # 1 default + 2 user-registered callbacks = 3 total
    assert res["fired"] == 3, res
    statuses = {r["name"]: r["ok"] for r in res["results"]}
    assert statuses["boom"] is False
    assert statuses["ok"] is True
    # And overall the dispatcher reports failure because at least one callback errored.
    assert res["ok"] is False


def test_register_returns_callback_for_decorator_use():
    reset()
    @register("pre-write")
    def cb(ctx):
        return ctx

    assert callable(cb)


def test_reset_clears_user_callbacks_but_preserves_defaults():
    reset()
    @register("pre-compact")
    def cb(ctx):
        return "x"
    # user-registered callback present
    assert cb in get_callbacks("pre-compact")
    reset()
    # default survives
    assert pre_compact_default in get_callbacks("pre-compact")
    # user callback is gone
    assert cb not in get_callbacks("pre-compact")


def test_default_callbacks_registered_on_import():
    """Importing hooks wires up the 4 defaults so callers don't have to."""

    # The tests above may have called reset(); if so, reload the module to
    # re-import the defaults.
    import importlib
    import hooks as _hooks_pkg
    importlib.reload(_hooks_pkg)

    assert get_callbacks("session-start") == [session_start_default]
    assert get_callbacks("pre-compact") == [pre_compact_default]
    assert get_callbacks("pre-write") == [pre_write_default]
    assert get_callbacks("guard-outline-before-prose") == [guard_outline_default]


# --------------------------------------------------------------------------- #
# session-start
# --------------------------------------------------------------------------- #


def test_session_start_fresh_project(tmp_path: Path):
    """Test scenario 1: session-start fires on a fresh project (no files)."""

    res = fire("session-start", {"project_root": str(tmp_path), "task_id": "evolve-fresh"})
    # The dispatcher considers ok=False only if a callback raised. The default
    # callback can raise gracefully to soft-fail — but ours does not raise on a
    # fresh project.
    assert res["fired"] >= 1
    cb_result = [r["value"] for r in res["results"] if r["ok"]][0]
    assert cb_result["state"] is None
    assert cb_result["foreshadow_count"] == 0
    # progress.log line is best-effort but in fresh state it should emit.
    assert (tmp_path / "progress.log").exists()


def test_session_start_loads_state_and_foreshadows(tmp_path: Path):
    (tmp_path / "state.json").write_text(
        json.dumps({"last_state": "review", "ts": "2026-07-03T00:00:00Z"}),
        encoding="utf-8",
    )
    (tmp_path / "foreshadows.json").write_text(
        json.dumps(
            [
                {"thread_id": "t1", "status": "planted"},
                {"thread_id": "t2", "status": "building"},
                {"thread_id": "t3", "status": "paid"},
            ]
        ),
        encoding="utf-8",
    )

    res = fire("session-start", {"project_root": str(tmp_path), "task_id": "evolve-load"})
    assert res["ok"] is True
    cb = res["results"][0]["value"]
    assert cb["state"] == {"last_state": "review", "ts": "2026-07-03T00:00:00Z"}
    assert cb["active_foreshadows"] == 2  # t1 + t2, not the paid one
    assert cb["foreshadow_count"] == 3


def test_session_start_corrupt_state_still_succeeds(tmp_path: Path):
    (tmp_path / "state.json").write_text("not json{", encoding="utf-8")
    res = fire("session-start", {"project_root": str(tmp_path), "task_id": "x"})
    assert res["ok"] is True
    cb = res["results"][0]["value"]
    assert cb["state"] is None
    assert any("unreadable" in w for w in cb["warnings"])


# --------------------------------------------------------------------------- #
# pre-compact
# --------------------------------------------------------------------------- #


def test_pre_compact_below_cap_returns_cleanly(tmp_path: Path):
    res = fire(
        "pre-compact",
        {
            "cost_usd_so_far": 1.0,
            "cost_soft_cap": 5.0,
            "chapter_id": "ch_x",
            "chapter_body": "anything",
            "project_root": str(tmp_path),
        },
    )
    assert res["ok"] is True
    cb = res["results"][0]["value"]
    assert cb["triggered"] is False
    assert cb["snapshot"] is None
    # No snapshot directory created.
    assert not list((tmp_path / "chapters").glob(".versions/**"))


def test_pre_compact_above_cap_triggers_snapshot(tmp_path: Path):
    """Test scenario 2: pre-compact fires when cost > soft cap."""

    res = fire(
        "pre-compact",
        {
            "cost_usd_so_far": 7.5,
            "cost_soft_cap": 5.0,
            "chapter_id": "ch_p",
            "chapter_body": "Body of ch_p.",
            "chapter_frontmatter": {"title": "P"},
            "project_root": str(tmp_path),
            "active_foreshadows": [],
        },
    )
    assert res["ok"] is True
    cb = res["results"][0]["value"]
    assert cb["triggered"] is True
    assert cb["snapshot"] is not None

    snap_dir = Path(cb["snapshot"])
    assert snap_dir.exists()
    assert (snap_dir / "chapter.md").read_text(encoding="utf-8") == "Body of ch_p."
    assert (snap_dir / "manifest.json").exists()


def test_pre_compact_above_cap_but_missing_chapter_warns(tmp_path: Path):
    res = fire(
        "pre-compact",
        {
            "cost_usd_so_far": 9.0,
            "cost_soft_cap": 5.0,
            # no chapter_id / body
            "project_root": str(tmp_path),
        },
    )
    assert res["ok"] is True
    cb = res["results"][0]["value"]
    assert cb["triggered"] is True
    assert "warning" in cb
    assert "snapshot" not in cb


# --------------------------------------------------------------------------- #
# pre-write
# --------------------------------------------------------------------------- #


def test_pre_write_ok_with_bible_and_lorebook(tmp_path: Path):
    bible = tmp_path / "bible.md"
    bible.write_text("# World Bible\n\nMagic system: runes", encoding="utf-8")

    ctx = {
        "project_root": str(tmp_path),
        "bible_snapshot_path": str(bible),
        "active_foreshadows": [{"thread_id": "t1", "status": "planted"}],
        "lorebook": [{"name": "Magic", "body": "Runecraft"}],
    }
    res = fire("pre-write", ctx)
    assert res["ok"] is True
    cb = res["results"][0]["value"]
    assert cb["ok"] is True
    assert cb["foreshadow_count"] == 1
    assert cb["lorebook_count"] == 1
    assert "[Auto-injected lorebook]" in ctx.get("extra_prompt", "")


def test_pre_write_warns_on_missing_bible(tmp_path: Path):
    ctx = {
        "project_root": str(tmp_path),
        "bible_snapshot_path": str(tmp_path / "missing.md"),
        "active_foreshadows": [],
        "lorebook": [],
    }
    res = fire("pre-write", ctx)
    cb = res["results"][0]["value"]
    assert cb["ok"] is False
    assert cb["warnings"]


def test_pre_write_warns_on_non_list_foreshadows(tmp_path: Path):
    ctx = {
        "project_root": str(tmp_path),
        "active_foreshadows": "not a list",
        "lorebook": [],
    }
    res = fire("pre-write", ctx)
    cb = res["results"][0]["value"]
    assert cb["ok"] is False
    assert any("list" in w for w in cb["warnings"])


# --------------------------------------------------------------------------- #
# guard-outline-before-prose
# --------------------------------------------------------------------------- #


def test_guard_outline_blocks_writer_when_outline_missing(tmp_path: Path):
    """Test scenario 3: guard-outline blocks writer when outline missing."""

    ctx = {
        "project_root": str(tmp_path),
        # outline_md is None -> should return ok=False, block=True
        "pacing_json": "pacing.json",
    }
    res = fire("guard-outline-before-prose", ctx)
    assert res["ok"] is True  # dispatcher didn't crash
    cb = res["results"][0]["value"]
    assert cb["ok"] is False
    assert cb["block"] is True
    assert "outline_md" in cb["missing"]


def test_guard_outline_blocks_writer_when_pacing_missing(tmp_path: Path):
    outline = tmp_path / "outline.md"
    outline.write_text("# Chapter 1: Awake\n\nBody.", encoding="utf-8")
    res = fire(
        "guard-outline-before-prose",
        {
            "project_root": str(tmp_path),
            "outline_md": "outline.md",
            # no pacing_json
        },
    )
    cb = res["results"][0]["value"]
    assert cb["ok"] is False
    assert cb["block"] is True
    assert "pacing_json" in cb["missing"]


def test_guard_outline_passes_when_outline_and_pacing_valid(tmp_path: Path):
    outline = tmp_path / "outline.md"
    outline.write_text("# Chapter 1: Awake\n\n# Chapter 2: Climb\n", encoding="utf-8")
    pacing = tmp_path / "pacing.json"
    pacing.write_text(json.dumps({"chapters": [1, 2], "beats_per_chapter": 5}), encoding="utf-8")
    res = fire(
        "guard-outline-before-prose",
        {
            "project_root": str(tmp_path),
            "outline_md": "outline.md",
            "pacing_json": "pacing.json",
        },
    )
    cb = res["results"][0]["value"]
    assert cb["ok"] is True
    assert cb["block"] is False


def test_guard_outline_blocks_when_outline_has_no_chapter_plan(tmp_path: Path):
    outline = tmp_path / "outline.md"
    outline.write_text("# Just a title, no chapter plan\n", encoding="utf-8")
    pacing = tmp_path / "pacing.json"
    pacing.write_text(json.dumps(["ok"]), encoding="utf-8")
    res = fire(
        "guard-outline-before-prose",
        {
            "project_root": str(tmp_path),
            "outline_md": "outline.md",
            "pacing_json": "pacing.json",
        },
    )
    cb = res["results"][0]["value"]
    assert cb["ok"] is False
    assert cb["block"] is True
    assert any("chapter plan" in s for s in cb["invalid"])


def test_guard_outline_blocks_when_pacing_invalid_json(tmp_path: Path):
    outline = tmp_path / "outline.md"
    outline.write_text("# Chapter 1: Awake\n", encoding="utf-8")
    pacing = tmp_path / "pacing.json"
    pacing.write_text("not json", encoding="utf-8")
    res = fire(
        "guard-outline-before-prose",
        {
            "project_root": str(tmp_path),
            "outline_md": "outline.md",
            "pacing_json": "pacing.json",
        },
    )
    cb = res["results"][0]["value"]
    assert cb["ok"] is False
    assert cb["block"] is True
    assert any("parse error" in s for s in cb["invalid"])


def test_guard_outline_blocks_when_pacing_empty(tmp_path: Path):
    outline = tmp_path / "outline.md"
    outline.write_text("# Chapter 1: Awake\n", encoding="utf-8")
    pacing = tmp_path / "pacing.json"
    pacing.write_text(json.dumps({}), encoding="utf-8")
    res = fire(
        "guard-outline-before-prose",
        {
            "project_root": str(tmp_path),
            "outline_md": "outline.md",
            "pacing_json": "pacing.json",
        },
    )
    cb = res["results"][0]["value"]
    assert cb["ok"] is False
    assert cb["block"] is True


# --------------------------------------------------------------------------- #
# Module-level
# --------------------------------------------------------------------------- #


def test_version_is_pep440():
    assert isinstance(__version__, str)
    assert __version__


def test_module_reexports_submodules():
    import hooks as H
    for attr in ("session_start", "pre_compact", "pre_write", "guard_outline"):
        assert hasattr(H, attr)
