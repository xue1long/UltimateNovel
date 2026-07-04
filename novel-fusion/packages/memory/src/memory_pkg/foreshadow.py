"""L2 five-tier memory — Foreshadow Ledger (Phase 1 W2).

Layer 2 of the 8-layer novel-fusion architecture.
See docs/novel-fusion-design.md §2.2 and adr/0002-novel-fusion-phase1-implementation.md §3.

This module is the Phase 1 W2 implementation:
- Lifecycle: planted -> building -> paid | dropped | overdue
- overdue triggers pain_grade escalation (rules.json:pain.failure_rate_threshold)
- State stored in JSONState; events in SQLiteTimeSeries
- Re-chapter-distance logic: a thread is overdue if it's been building for
  more than `window` chapters without being paid
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING

from .sqlite_ts import SQLiteTimeSeries
from .state import JSONState
from .rules import load_threshold

if TYPE_CHECKING:
    pass

__version__ = "1.0.0"


# Pain-Grade failure-rate threshold — read from rules.json with the
# documented default of 0.15 (overdue thread ratio that escalates pain
# to Grade A). Lives at module import so ``ForeshadowLedger.__init__``
# can still accept an explicit override for tests.
_PAIN_FAILURE_RATE_THRESHOLD = load_threshold(
    "evolution_factory.novel_fusion.pain.failure_rate_threshold",
    default=0.15,
)


class ThreadState(str, Enum):
    """Lifecycle states for a foreshadow thread."""

    PLANTED = "planted"
    BUILDING = "building"
    PAID = "paid"
    DROPPED = "dropped"
    OVERDUE = "overdue"


# Regex to strip "ch_" prefix and extract chapter number
_CHAPTER_NUM_RE = re.compile(r"ch[_]?(\d+)", re.IGNORECASE)
_CHAPTER_NUM_TRAILING_RE = re.compile(r"(\d+)$")


def _chapter_to_int(chapter: str) -> int:
    """Extract an integer chapter number from a string.

    Supports: 'ch_001', 'ch001', 'ch-1', 'chapter_42', '042', '42'.

    Args:
        chapter: Chapter id string

    Returns:
        int: The chapter number, or 0 if unparseable
    """
    if not chapter:
        return 0
    m = _CHAPTER_NUM_RE.search(chapter)
    if m:
        return int(m.group(1))
    m = _CHAPTER_NUM_TRAILING_RE.search(chapter)
    if m:
        return int(m.group(1))
    return 0


@dataclass
class Thread:
    """A foreshadow thread in the ledger."""

    thread_id: str
    state: ThreadState
    chapter_planted: str
    chapter_paid: str | None = None
    chapter_due: str | None = None
    excerpt: str = ""
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Serialize to a dict for JSON storage."""
        return {
            "thread_id": self.thread_id,
            "state": self.state.value if isinstance(self.state, ThreadState) else self.state,
            "chapter_planted": self.chapter_planted,
            "chapter_paid": self.chapter_paid,
            "chapter_due": self.chapter_due,
            "excerpt": self.excerpt,
            "tags": list(self.tags),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Thread":
        """Deserialize from a dict."""
        state_val = data.get("state", "planted")
        if isinstance(state_val, ThreadState):
            state = state_val
        else:
            state = ThreadState(state_val)
        return cls(
            thread_id=data["thread_id"],
            state=state,
            chapter_planted=data.get("chapter_planted", ""),
            chapter_paid=data.get("chapter_paid"),
            chapter_due=data.get("chapter_due"),
            excerpt=data.get("excerpt", ""),
            tags=list(data.get("tags", [])),
        )


class ForeshadowLedger:
    """Foreshadow Ledger: lifecycle: planted -> building -> paid | dropped | overdue.

    The ledger stores Thread objects in a JSONState (under 'threads' key).
    All state transitions are also logged to SQLiteTimeSeries as events.

    overdue triggers pain_grade escalation (from rules.json:pain.failure_rate_threshold).

    Attributes:
        state: JSON state backend
        sqlite: SQLite time-series backend
        pain_threshold: Rate threshold for overdue threads (default 0.15)
    """

    def __init__(
        self,
        state: JSONState,
        sqlite: SQLiteTimeSeries,
        pain_threshold: float = _PAIN_FAILURE_RATE_THRESHOLD,
    ) -> None:
        self.state = state
        self.sqlite = sqlite
        self.pain_threshold = pain_threshold

    # --- internal helpers ---

    def _all_threads(self) -> dict[str, Thread]:
        """Load all threads from the state backend."""
        data = self.state.read()
        raw = data.get("threads", {})
        if not isinstance(raw, dict):
            return {}
        return {tid: Thread.from_dict(t) for tid, t in raw.items()}

    def _save_all(self, threads: dict[str, Thread]) -> None:
        """Persist all threads to the state backend."""
        data = self.state.read()
        data["threads"] = {tid: t.to_dict() for tid, t in threads.items()}
        self.state.write(data)

    def _save_one(self, thread: Thread) -> None:
        """Persist a single thread to the state backend."""
        threads = self._all_threads()
        threads[thread.thread_id] = thread
        self._save_all(threads)

    def _log_event(
        self,
        thread: Thread,
        kind: str,
        chapter: str,
        extra: dict | None = None,
    ) -> int:
        """Append an event to the time-series."""
        payload = {
            "thread_id": thread.thread_id,
            "state": thread.state.value,
            "chapter": chapter,
        }
        if extra:
            payload.update(extra)
        return self.sqlite.append_event(kind, chapter, payload)

    # --- lifecycle operations ---

    def plant(
        self,
        thread_id: str,
        chapter: str,
        excerpt: str,
        tags: list[str] | None = None,
    ) -> Thread:
        """Plant a new foreshadow thread.

        Args:
            thread_id: Unique thread identifier
            chapter: Chapter where the thread is planted
            excerpt: Text excerpt of the planting moment
            tags: Optional list of tags

        Returns:
            Thread: The newly planted thread

        Raises:
            ValueError: If thread_id already exists
        """
        threads = self._all_threads()
        if thread_id in threads:
            raise ValueError(f"Thread '{thread_id}' already exists")
        thread = Thread(
            thread_id=thread_id,
            state=ThreadState.PLANTED,
            chapter_planted=chapter,
            chapter_paid=None,
            chapter_due=None,
            excerpt=excerpt,
            tags=list(tags or []),
        )
        self._save_one(thread)
        self.sqlite.upsert_thread(thread_id, thread.state.value, chapter)
        self._log_event(thread, "foreshadow_plant", chapter)
        return thread

    def build(self, thread_id: str, chapter: str) -> Thread:
        """Move a thread to BUILDING state.

        Args:
            thread_id: Thread identifier
            chapter: Chapter where the thread is being built

        Returns:
            Thread: The updated thread

        Raises:
            KeyError: If thread not found
            ValueError: If thread is not in PLANTED state
        """
        threads = self._all_threads()
        if thread_id not in threads:
            raise KeyError(f"Thread '{thread_id}' not found")
        thread = threads[thread_id]
        if thread.state not in (ThreadState.PLANTED, ThreadState.BUILDING, ThreadState.OVERDUE):
            raise ValueError(
                f"Cannot build thread in state '{thread.state.value}'"
            )
        prev = thread.state
        thread.state = ThreadState.BUILDING
        self._save_one(thread)
        self.sqlite.upsert_thread(thread_id, thread.state.value, chapter)
        self._log_event(thread, "foreshadow_build", chapter, {"prev": prev.value})
        return thread

    def pay(self, thread_id: str, chapter: str) -> Thread:
        """Pay off a thread (mark as fulfilled).

        Args:
            thread_id: Thread identifier
            chapter: Chapter where the thread is paid off

        Returns:
            Thread: The updated thread

        Raises:
            KeyError: If thread not found
            ValueError: If thread is already paid or dropped
        """
        threads = self._all_threads()
        if thread_id not in threads:
            raise KeyError(f"Thread '{thread_id}' not found")
        thread = threads[thread_id]
        if thread.state in (ThreadState.PAID, ThreadState.DROPPED):
            raise ValueError(
                f"Cannot pay thread in terminal state '{thread.state.value}'"
            )
        prev = thread.state
        thread.state = ThreadState.PAID
        thread.chapter_paid = chapter
        self._save_one(thread)
        self.sqlite.upsert_thread(thread_id, thread.state.value, chapter)
        self._log_event(thread, "foreshadow_pay", chapter, {"prev": prev.value})
        return thread

    def drop(self, thread_id: str, chapter: str, reason: str) -> Thread:
        """Drop a thread (abandon without paying off).

        Args:
            thread_id: Thread identifier
            chapter: Chapter where the thread is dropped
            reason: Reason for dropping (stored in event log)

        Returns:
            Thread: The updated thread

        Raises:
            KeyError: If thread not found
            ValueError: If thread is already paid or dropped
        """
        threads = self._all_threads()
        if thread_id not in threads:
            raise KeyError(f"Thread '{thread_id}' not found")
        thread = threads[thread_id]
        if thread.state in (ThreadState.PAID, ThreadState.DROPPED):
            raise ValueError(
                f"Cannot drop thread in terminal state '{thread.state.value}'"
            )
        prev = thread.state
        thread.state = ThreadState.DROPPED
        self._save_one(thread)
        self.sqlite.upsert_thread(thread_id, thread.state.value, chapter)
        self._log_event(thread, "foreshadow_drop", chapter, {"prev": prev.value, "reason": reason})
        return thread

    # --- query operations ---

    def list_active(self) -> list[Thread]:
        """List all active threads (not paid, not dropped).

        Returns:
            list[Thread]: Active threads
        """
        return [
            t for t in self._all_threads().values()
            if t.state not in (ThreadState.PAID, ThreadState.DROPPED)
        ]

    def list_by_state(self, state: ThreadState) -> list[Thread]:
        """List threads in a given state.

        Args:
            state: ThreadState to filter by

        Returns:
            list[Thread]: Threads in that state
        """
        return [t for t in self._all_threads().values() if t.state == state]

    def get(self, thread_id: str) -> Thread | None:
        """Get a thread by ID.

        Returns:
            Thread | None: Thread or None if not found
        """
        return self._all_threads().get(thread_id)

    # --- overdue detection ---

    def _is_overdue(self, thread: Thread, current_chapter_int: int, window: int) -> bool:
        """Check if a single active thread is overdue.

        A thread is overdue if:
        - It is in BUILDING state AND
        - (current_chapter - chapter_planted_int) > window

        For PLANTED threads, we treat the planted chapter as the start.
        """
        if thread.state in (ThreadState.PAID, ThreadState.DROPPED):
            return False
        planted_int = _chapter_to_int(thread.chapter_planted)
        if planted_int == 0:
            return False
        if current_chapter_int <= 0:
            return False
        return (current_chapter_int - planted_int) > window

    def list_overdue(
        self,
        current_chapter: str,
        window: int = 30,
        auto_flag: bool = True,
    ) -> list[Thread]:
        """List all threads that are overdue.

        A thread is overdue if it has been active (planted or building) for more
        than `window` chapters without being paid or dropped.

        If auto_flag is True (default), overdue threads are also updated to
        ThreadState.OVERDUE in the ledger.

        Args:
            current_chapter: The current chapter id (e.g. 'ch_050')
            window: How many chapters can pass before a thread is overdue
            auto_flag: If True, mark overdue threads with state=OVERDUE

        Returns:
            list[Thread]: List of overdue threads
        """
        current_int = _chapter_to_int(current_chapter)
        all_threads = self._all_threads()
        overdue: list[Thread] = []
        for thread in all_threads.values():
            if self._is_overdue(thread, current_int, window):
                overdue.append(thread)
                if auto_flag and thread.state != ThreadState.OVERDUE:
                    prev = thread.state
                    thread.state = ThreadState.OVERDUE
                    self._save_one(thread)
                    self.sqlite.upsert_thread(
                        thread.thread_id,
                        thread.state.value,
                        current_chapter,
                    )
                    self._log_event(
                        thread,
                        "foreshadow_overdue",
                        current_chapter,
                        {"prev": prev.value, "window": window},
                    )
        return overdue

    def overdue_rate(self, current_chapter: str, window: int = 30) -> float:
        """Compute the overdue rate (overdue / active) for pain_grade escalation.

        A thread is "active" if it is not in a terminal state (paid/dropped).
        A thread is "overdue" if it is active AND its plant age exceeds `window`.

        Rules (rules.json:pain.failure_rate_threshold): when this rate exceeds
        the configured pain threshold (default 0.15), pain_grade escalates to A.

        Args:
            current_chapter: Current chapter id (e.g. 'ch_050')
            window: Maximum age (in chapters) before a thread counts as overdue
                    (default 30)

        Returns:
            float: overdue / active in [0.0, 1.0]. Returns 0.0 if no active threads.
        """
        current_int = _chapter_to_int(current_chapter)
        if current_int <= 0:
            return 0.0
        all_threads = list(self._all_threads().values())
        active: list[Thread] = [
            t for t in all_threads
            if t.state not in (ThreadState.PAID, ThreadState.DROPPED)
        ]
        if not active:
            return 0.0
        overdue_count = sum(
            1 for t in active
            if self._is_overdue(t, current_int, window)
        )
        return overdue_count / len(active)

    def should_escalate_pain(self, current_chapter: str, window: int = 30) -> bool:
        """Check if pain_grade should escalate to A based on overdue rate.

        Returns:
            bool: True if overdue_rate > self.pain_threshold
        """
        return self.overdue_rate(current_chapter, window) > self.pain_threshold
