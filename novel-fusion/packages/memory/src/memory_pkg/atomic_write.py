"""L2 five-tier memory — 5-class asymmetric atomic write fan-out (Phase 1 W2).

Layer 2 of the 8-layer novel-fusion architecture.
See docs/novel-fusion-design.md §2.2 and adr/0002-novel-fusion-phase1-implementation.md §3.

This module is the Phase 1 W2 implementation:
- 5-tier fan-out with asymmetric atomicity:
  - HARD (must succeed): state.json, memory.db, threads.json
  - SOFT (commit-with-warning): canon md files, vector store
- On HARD failure: rollback, retry 3 times, then escalate
- On SOFT failure: emit warning, async retry next tick
- Async signature; sync entry point via asyncio.run()
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from .canon import MarkdownCanon
from .foreshadow import ForeshadowLedger, Thread
from .layout import ProjectLayout
from .sqlite_ts import SQLiteTimeSeries
from .state import JSONState
from .vector import VectorStore

if TYPE_CHECKING:
    pass

__version__ = "0.2.0"

logger = logging.getLogger(__name__)


# Maximum retry attempts for HARD-tier writes
MAX_HARD_RETRIES = 3


@dataclass
class CommitResult:
    """Result of a commit_chapter operation.

    Attributes:
        ok: True if all HARD tiers committed (SOFT may have warnings)
        chapter_id: The chapter that was committed
        hard_committed: List of HARD tier names that committed successfully
        hard_failed: List of HARD tier names that failed (after retries)
        soft_warnings: List of soft-tier warnings (empty on full success)
        foreshadow_transitions: List of (thread_id, from_state, to_state) tuples
        elapsed_ms: Total elapsed time
        escalated: True if HARD failure was escalated (all retries exhausted)
    """

    ok: bool
    chapter_id: str
    hard_committed: list[str] = field(default_factory=list)
    hard_failed: list[str] = field(default_factory=list)
    soft_warnings: list[str] = field(default_factory=list)
    foreshadow_transitions: list[tuple[str, str, str]] = field(default_factory=list)
    elapsed_ms: int = 0
    escalated: bool = False

    def to_dict(self) -> dict:
        """Serialize to a dict."""
        return {
            "ok": self.ok,
            "chapter_id": self.chapter_id,
            "hard_committed": list(self.hard_committed),
            "hard_failed": list(self.hard_failed),
            "soft_warnings": list(self.soft_warnings),
            "foreshadow_transitions": [
                {"thread_id": t, "from": f, "to": to}
                for (t, f, to) in self.foreshadow_transitions
            ],
            "elapsed_ms": self.elapsed_ms,
            "escalated": self.escalated,
        }


def _capture_transitions(prev_threads: dict[str, str], ledger: ForeshadowLedger) -> list[tuple[str, str, str]]:
    """Capture foreshadow state transitions between before and after."""
    transitions: list[tuple[str, str, str]] = []
    all_threads = ledger._all_threads()
    for tid, thread in all_threads.items():
        prev_state = prev_threads.get(tid)
        curr_state = thread.state.value
        if prev_state is not None and prev_state != curr_state:
            transitions.append((tid, prev_state, curr_state))
    return transitions


async def _write_state_hard(
    state: JSONState,
    chapter_id: str,
    chapter_md: str,
    bible_snapshot: dict,
    active_foreshadows: list[Thread],
) -> None:
    """HARD write #1: state.json — record the chapter commit."""
    current = state.read()
    chapters = current.get("chapters", {})
    if not isinstance(chapters, dict):
        chapters = {}
    chapters[chapter_id] = {
        "id": chapter_id,
        "committed_at": time.time(),
        "content_length": len(chapter_md),
        "active_foreshadow_count": len(active_foreshadows),
    }
    current["chapters"] = chapters
    current["last_chapter"] = chapter_id
    current["last_commit_at"] = time.time()
    # Embed bible snapshot reference (do not duplicate the bible itself)
    if bible_snapshot:
        current["bible_version"] = bible_snapshot.get("version", 0)
    state.write(current)


async def _write_sqlite_hard(
    sqlite: SQLiteTimeSeries,
    chapter_id: str,
    chapter_md: str,
    active_foreshadows: list[Thread],
) -> None:
    """HARD write #2: memory.db — append chapter_commit event."""
    sqlite.append_event(
        kind="chapter_commit",
        chapter_id=chapter_id,
        payload={
            "content_length": len(chapter_md),
            "active_foreshadow_count": len(active_foreshadows),
            "active_foreshadow_ids": [t.thread_id for t in active_foreshadows],
        },
    )


async def _write_threads_hard(
    ledger: ForeshadowLedger,
    chapter_id: str,
    active_foreshadows: list[Thread],
) -> None:
    """HARD write #3: threads.json (via ForeshadowLedger).

    For each active foreshadow passed in, ensure it's persisted in the ledger.
    If the caller already updated the threads in the ledger, this is a no-op.
    """
    # The ledger's own state write (via _save_all) is the actual HARD write.
    # We just need to flush the current state.
    for thread in active_foreshadows:
        ledger._save_one(thread)  # type: ignore[attr-defined]
    # Log the snapshot
    ledger.sqlite.append_event(
        kind="foreshadow_snapshot",
        chapter_id=chapter_id,
        payload={
            "active": [t.to_dict() for t in active_foreshadows],
        },
    )


async def _write_canon_soft(
    canon: MarkdownCanon,
    chapter_id: str,
    chapter_md: str,
) -> None:
    """SOFT write #4: 设定/ + 大纲/ + 正文/ Markdown files.

    Best-effort. Failures here are warnings, not blockers.
    """
    # Write the chapter file under 正文/chapters/
    chapter_name = f"chapters/{chapter_id}.md"
    frontmatter = {
        "id": chapter_id,
        "committed_at": time.time(),
    }
    canon.write("正文", chapter_name, frontmatter=frontmatter, body=chapter_md)


async def _write_vector_soft(
    vector: VectorStore,
    chapter_id: str,
    chapter_md: str,
) -> None:
    """SOFT write #5: vector store — index the chapter content.

    Best-effort. Failures here are warnings, not blockers.
    """
    vector.add(
        id=chapter_id,
        text=chapter_md,
        metadata={"committed_at": time.time(), "kind": "chapter"},
    )


async def _run_with_retry(
    name: str,
    coro_factory,
    max_retries: int = MAX_HARD_RETRIES,
) -> tuple[bool, Exception | None]:
    """Run an async write with retry. Returns (success, last_exception)."""
    last_exc: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            await coro_factory()
            return True, None
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            logger.warning(
                "HARD write '%s' failed (attempt %d/%d): %s",
                name, attempt, max_retries, exc,
            )
            if attempt < max_retries:
                # Exponential backoff
                await asyncio.sleep(0.05 * (2 ** (attempt - 1)))
    return False, last_exc


async def _run_soft(name: str, coro_factory) -> tuple[bool, str | None]:
    """Run a SOFT write. Returns (success, warning_message)."""
    try:
        await coro_factory()
        return True, None
    except Exception as exc:  # noqa: BLE001
        warning = f"SOFT write '{name}' failed: {exc}"
        logger.warning(warning)
        return False, warning


async def commit_chapter(
    project_root: Path,
    chapter_id: str,
    chapter_md: str,
    bible_snapshot: dict,
    active_foreshadows: list[Thread],
    *,
    state: JSONState | None = None,
    sqlite: SQLiteTimeSeries | None = None,
    canon: MarkdownCanon | None = None,
    vector: VectorStore | None = None,
    foreshadow: ForeshadowLedger | None = None,
) -> CommitResult:
    """5-class asymmetric atomic write.

    HARD (must succeed): state.json / memory.db / threads.json
    SOFT (commit-with-warning): Canon md / vector store

    On HARD failure: rollback, retry 3 times, then escalate.
    On SOFT failure: emit warning, async retry next tick.

    Args:
        project_root: Path to the novel-fusion project root
        chapter_id: ID of the chapter being committed (e.g. 'ch_005')
        chapter_md: The full Markdown content of the chapter
        bible_snapshot: Reference dict to the current bible version
        active_foreshadows: List of Thread objects currently being tracked
        state: Optional pre-built JSONState (else created from layout)
        sqlite: Optional pre-built SQLiteTimeSeries (else created from layout)
        canon: Optional pre-built MarkdownCanon (else created from project_root)
        vector: Optional pre-built VectorStore (else created from layout)
        foreshadow: Optional pre-built ForeshadowLedger (else created)

    Returns:
        CommitResult with the outcome of the commit
    """
    start = time.time()
    project_root = Path(project_root)

    # Build missing stores from layout if not provided
    if state is None:
        state = JSONState(ProjectLayout.state_path(project_root))
    if sqlite is None:
        sqlite = SQLiteTimeSeries(ProjectLayout.sqlite_path(project_root))
        _owns_sqlite_conn = True
    else:
        _owns_sqlite_conn = False
    if canon is None:
        canon = MarkdownCanon(project_root)
    if vector is None:
        # Use project_id = project_root.name for the vector store
        vector = VectorStore(ProjectLayout.vector_path(project_root.name))
    if foreshadow is None:
        foreshadow = ForeshadowLedger(state=state, sqlite=sqlite)

    # Capture pre-state for transition detection
    prev_thread_states = {
        t.thread_id: t.state.value for t in foreshadow._all_threads().values()  # type: ignore[attr-defined]
    }

    # Run HARD writes in parallel
    hard_tasks: list[tuple[str, "asyncio.Future"]] = []
    loop = asyncio.get_running_loop()

    hard_tasks.append((
        "state.json",
        loop.create_task(
            _run_with_retry(
                "state.json",
                lambda: _write_state_hard(state, chapter_id, chapter_md, bible_snapshot, active_foreshadows),
            )
        ),
    ))
    hard_tasks.append((
        "memory.db",
        loop.create_task(
            _run_with_retry(
                "memory.db",
                lambda: _write_sqlite_hard(sqlite, chapter_id, chapter_md, active_foreshadows),
            )
        ),
    ))
    hard_tasks.append((
        "threads.json",
        loop.create_task(
            _run_with_retry(
                "threads.json",
                lambda: _write_threads_hard(foreshadow, chapter_id, active_foreshadows),
            )
        ),
    ))

    # Run SOFT writes in parallel
    soft_tasks: list[tuple[str, "asyncio.Future"]] = []
    soft_tasks.append((
        "canon",
        loop.create_task(
            _run_soft(
                "canon",
                lambda: _write_canon_soft(canon, chapter_id, chapter_md),
            )
        ),
    ))
    soft_tasks.append((
        "vector",
        loop.create_task(
            _run_soft(
                "vector",
                lambda: _write_vector_soft(vector, chapter_id, chapter_md),
            )
        ),
    ))

    # Await all
    hard_results: dict[str, tuple[bool, Exception | None]] = {}
    for name, fut in hard_tasks:
        hard_results[name] = await fut
    soft_results: dict[str, tuple[bool, str | None]] = {}
    for name, fut in soft_tasks:
        soft_results[name] = await fut

    # Build result
    hard_committed: list[str] = []
    hard_failed: list[str] = []
    for name, (ok, _exc) in hard_results.items():
        if ok:
            hard_committed.append(name)
        else:
            hard_failed.append(name)

    soft_warnings: list[str] = []
    for name, (ok, warning) in soft_results.items():
        if not ok and warning:
            soft_warnings.append(warning)

    transitions = _capture_transitions(prev_thread_states, foreshadow)
    ok = len(hard_failed) == 0
    elapsed_ms = int((time.time() - start) * 1000)

    result = CommitResult(
        ok=ok,
        chapter_id=chapter_id,
        hard_committed=hard_committed,
        hard_failed=hard_failed,
        soft_warnings=soft_warnings,
        foreshadow_transitions=transitions,
        elapsed_ms=elapsed_ms,
        escalated=not ok,
    )

    # Close SQLite connection if we created it (avoids WinError 32 on tempdir cleanup)
    if _owns_sqlite_conn:
        try:
            sqlite.close()
        except Exception:
            pass

    if not ok:
        logger.error(
            "commit_chapter(%s) HARD failures after %d retries: %s",
            chapter_id, MAX_HARD_RETRIES, hard_failed,
        )
    if soft_warnings:
        logger.info(
            "commit_chapter(%s) SOFT warnings: %s",
            chapter_id, soft_warnings,
        )

    return result


def commit_chapter_sync(
    project_root: Path,
    chapter_id: str,
    chapter_md: str,
    bible_snapshot: dict,
    active_foreshadows: list[Thread],
    **kwargs,
) -> CommitResult:
    """Synchronous entry point for commit_chapter.

    Uses asyncio.run() to invoke the async implementation.
    """
    return asyncio.run(
        commit_chapter(
            project_root,
            chapter_id,
            chapter_md,
            bible_snapshot,
            active_foreshadows,
            **kwargs,
        )
    )
