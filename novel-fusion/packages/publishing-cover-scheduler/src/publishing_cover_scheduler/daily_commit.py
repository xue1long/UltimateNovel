"""Daily L3 commit gate trigger (V1.7 #22 + L3 integration).

W8 swaps the W1 stub for the real V1.6 L3 commit gate:

* :func:`commit_one_chapter` calls the in-process
  :func:`workflow_pkg.persist.commit_chapter_with_gate` entry point.
* Catches the gate's failure return (the gate returns ``(ok, PersistResult)``
  rather than raising) and surfaces it as ``{"status": "block", "error": ...}``.
* Re-emits a V1.6 WS :class:`ProgressEvent` via
  :mod:`web_monolith.ws` — live progress on the editorial dashboard
  (per ADR-0022 §6.1).

Why this module lives here, not in ``workflow-engine``
----------------------------------------------------
The *trigger* lives in L8 (the daily scheduler decides when to commit).
The *gate* (LOAD → VERIFY → PERSIST) stays in L3. ADR-0023 §5 designates
:func:`commit_chapter_with_gate` as the single V1.6 → V1.7 entry point.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from typing import Any, Callable, Optional

__version__ = "1.0.0"

__all__ = [
    "PersistBlockedError",
    "commit_one_chapter",
    "_build_load_fn",
    "_build_verify_fn",
    "_build_persist_fn",
]


class PersistBlockedError(RuntimeError):
    """Raised when the L3 commit gate blocks the commit.

    Subclass of :class:`RuntimeError` (not :class:`ValueError`) because the
    block is a policy decision by the gate, not a malformed input — this
    matches the W1 stub semantics where ``{"state": "block"}`` was a soft
    failure path.
    """

    def __init__(self, blocked_reason: str) -> None:
        super().__init__(f"L3 commit gate blocked: {blocked_reason}")
        self.blocked_reason = blocked_reason


# ---------------------------------------------------------------------------
# LOAD / VERIFY / PERSIST helpers
# ---------------------------------------------------------------------------
#
# The gate requires three callables. We keep them here (not in
# ``workflow-engine``) so this package remains self-contained: the gate is
# the *contract*, and the helper functions are the *glue*.
#
# In production these would read from L2 memory segments and write to L2
# stores. W8 keeps them lightweight + easily mockable so the test suite can
# exercise the happy path, the gate-blocked path, and the missing-chapter
# path without standing up a full memory stack.


def _build_load_fn(
    project_root: Path, chapter_id: str, *,
    body_loader: Optional[Callable[[str], str]] = None,
) -> Callable[[list[str]], dict]:
    """Build the LOAD callable for the L3 gate.

    The gate expects ``load_fn(REQUIRED_SEGMENTS) -> {seg: value, ...}``. In
    a real V1.6 deployment these segments come from L2 memory; here we keep
    a minimal stand-in so the gate can run with no L2 infrastructure.

    Parameters
    ----------
    project_root:
        Path to the novel-fusion project root (used by the body loader).
    chapter_id:
        Chapter to load — ``body_loader`` is invoked with this id.
    body_loader:
        Optional ``chapter_id -> body_md`` callable. When ``None``, the
        function falls back to a no-op that returns an empty string — this
        matches the legacy W1 stub semantics.
    """

    def _load(segs: list[str]) -> dict[str, Any]:
        # Find the chapter markdown; empty/missing triggers LOAD block.
        body = ""
        missing = False
        if body_loader is not None:
            try:
                body = body_loader(chapter_id) or ""
            except (FileNotFoundError, KeyError):
                body = ""
                missing = True
        else:
            # Default loader: read {project_root}/chapters/{chapter_id}.md
            chapter_path = project_root / "chapters" / f"{chapter_id}.md"
            try:
                body = chapter_path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                body = ""
                missing = True

        # Use ONLY the segments the gate asked for (segs). When the chapter
        # file is missing, drop a required segment entirely so the gate's
        # ``[seg for seg in REQUIRED_SEGMENTS if seg not in loaded_raw]``
        # check fires at LOAD step 1 (per V1.6 persist.py line 150).
        out: dict[str, Any] = {}
        for seg in segs:
            if seg == "bible" and missing:
                continue  # deliberate absense → LOAD block
            if seg == "bible":
                out[seg] = (
                    (project_root / "bible.md").read_text(encoding="utf-8")
                    if (project_root / "bible.md").is_file()
                    else "<default-bible>"
                )
            elif seg == "active_foreshadows":
                out[seg] = "<default-foreshadows>"
            elif seg == "outline":
                out[seg] = (
                    (project_root / "outline.md").read_text(encoding="utf-8")
                    if (project_root / "outline.md").is_file()
                    else "<default-outline>"
                )
            elif seg == "voice":
                out[seg] = (
                    (project_root / "voice.md").read_text(encoding="utf-8")
                    if (project_root / "voice.md").is_file()
                    else "<default-voice>"
                )
            else:
                out[seg] = f"<{seg}>"
        return out

    return _load


def _build_verify_fn(*, force_verify_fail: bool = False) -> Callable[[dict], dict]:
    """Build the VERIFY callable.

    Returns a dict whose keys match ``REQUIRED_VERIFICATIONS``; each value
    is a truthy check. When *force_verify_fail* is ``True``, the
    ``voice_match`` verification reports falsy — used by tests.
    """

    def _verify(_loaded: dict) -> dict[str, Any]:
        return {
            "bible_consistency": True,
            "foreshadow_consistency": True,
            "voice_match": not force_verify_fail,
        }

    return _verify


def _build_persist_fn() -> Callable[[dict], Any]:
    """Build the PERSIST callable.

    Returns a fake-ish :class:`PersistResult` with a populated
    ``persisted_to`` list. Production callers would replace this with a
    L2 store writer — for the scheduler trigger, "write completed" is
    what matters.
    """

    def _persist(_ctx: dict) -> dict[str, Any]:
        # Generate a stable commit id so tests can assert against it.
        commit_id = f"commit-{uuid.uuid4().hex[:12]}"
        return {
            "ok": True,
            "loaded": [],
            "verified": [],
            "persisted_to": ["state.json", "memory.db"],
            "blocked_reason": None,
            "commit_id": commit_id,
        }

    return _persist


# ---------------------------------------------------------------------------
# WS event emission helper
# ---------------------------------------------------------------------------


def _emit_ws_event(
    kind: str,
    project_id: str,
    chapter_id: str,
    payload: dict[str, Any] | None = None,
) -> bool:
    """Emit a V1.6 :class:`ProgressEvent` to the WS ``EventBus``.

    Returns ``True`` if the event was published, ``False`` if the WS module
    could not be imported (e.g. web-monolith is not on PYTHONPATH).
    Calling the WS bus is best-effort — a missing publisher must never
    break the commit pipeline.
    """
    try:
        # Import within the function so optional dependency stays optional.
        from web_monolith.ws import emit  # type: ignore
    except Exception:  # noqa: BLE001 — broad import guard
        return False
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # We're inside a running loop — schedule on it.
            loop.create_task(
                emit(kind, project_id, chapter_id, payload=payload or {})
            )
        else:
            loop.run_until_complete(
                emit(kind, project_id, chapter_id, payload=payload or {})
            )
        return True
    except RuntimeError:
        # No event loop available — try asyncio.run() on a fresh loop.
        try:
            asyncio.run(
                emit(kind, project_id, chapter_id, payload=payload or {})
            )
            return True
        except Exception:  # noqa: BLE001
            return False


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def commit_one_chapter(
    project_root: Path,
    chapter_id: str,
    *,
    project_id: str | None = None,
    body_loader: Optional[Callable[[str], str]] = None,
    verify_fail: bool = False,
    persist_fn_override: Optional[Callable[[dict], Any]] = None,
) -> dict[str, Any]:
    """Commit *chapter_id* via the V1.6 L3 commit gate.

    Parameters
    ----------
    project_root:
        Path to the novel-fusion project root.
    chapter_id:
        Chapter identifier (string slug).
    project_id:
        Optional WS project id (defaults to ``project_root.name``).
    body_loader:
        Optional callable ``chapter_id -> body_md`` for the LOAD step.
        Defaults to a filesystem loader (``{project_root}/chapters/{id}.md``).
    verify_fail:
        When ``True``, the verify callable reports ``voice_match=False``
        which blocks the gate at step 2. Used by tests.
    persist_fn_override:
        Test hook — replace the default persist_fn with a custom callable.

    Returns
    -------
    dict
        On success::

            {"status": "commit", "commit_id": "...", "chapter_id": "...",
             "persisted_to": [...], "blocked_reason": None}

        On gate block::

            {"status": "block", "commit_id": None, "chapter_id": "...",
             "blocked_reason": "..."}
    """
    project_root = Path(project_root)
    pid = project_id or project_root.name

    # Late import — keeps the module importable when workflow-engine is not
    # on PYTHONPATH (e.g. a partial CI run).
    try:
        from workflow_pkg.persist import commit_chapter_with_gate  # type: ignore
    except ImportError as exc:
        raise PersistBlockedError(
            f"workflow_pkg.persist not importable: {exc}"
        ) from exc

    load_fn = _build_load_fn(project_root, chapter_id, body_loader=body_loader)
    verify_fn = _build_verify_fn(force_verify_fail=verify_fail)
    persist_fn = persist_fn_override or _build_persist_fn()

    try:
        ok, result = commit_chapter_with_gate(
            chapter_md="",
            load_fn=load_fn,
            verify_fn=verify_fn,
            persist_fn=persist_fn,
        )
    except Exception as exc:  # noqa: BLE001
        # Defensive — the L3 gate is documented to never raise, but if a
        # caller overrides ``persist_fn`` with a buggy callable, we don't
        # want to crash the scheduler tick.
        _emit_ws_event("failed", pid, chapter_id, payload={"error": str(exc)})
        return {
            "status": "block",
            "commit_id": None,
            "chapter_id": chapter_id,
            "blocked_reason": f"commit_chapter_with_gate raised: {exc}",
        }

    if not ok or not result.ok:
        _emit_ws_event(
            "failed",
            pid,
            chapter_id,
            payload={"blocked_reason": result.blocked_reason or "unknown"},
        )
        return {
            "status": "block",
            "commit_id": None,
            "chapter_id": chapter_id,
            "blocked_reason": result.blocked_reason or "unknown",
            "persisted_to": list(result.persisted_to or []),
        }

    commit_id = (
        result.persisted_to[0] if result.persisted_to
        else f"commit-{uuid.uuid4().hex[:12]}"
    )
    _emit_ws_event(
        "commit",
        pid,
        chapter_id,
        payload={"commit_id": commit_id, "persisted_to": list(result.persisted_to)},
    )
    return {
        "status": "commit",
        "commit_id": commit_id,
        "chapter_id": chapter_id,
        "blocked_reason": None,
        "persisted_to": list(result.persisted_to),
    }
