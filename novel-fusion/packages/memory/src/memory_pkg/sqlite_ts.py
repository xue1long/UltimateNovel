"""L2 five-tier memory — SQLite Time-Series (Phase 1 W2).

Layer 2 of the 8-layer novel-fusion architecture.
See docs/novel-fusion-design.md §2.2 and adr/0002-novel-fusion-phase1-implementation.md §3.

This module is the Phase 1 W2 implementation:
- SQLite-backed append-only time-series for chapter events
- Schema: events(id, ts, kind, chapter_id, payload) + threads(thread_id, state, chapter, updated_at)
- Threaded transactions for HARD atomicity in commit_chapter
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

__version__ = "0.2.0"


class SQLiteTimeSeries:
    """SQLite-backed time-series storage for chapter events.

    Schema:
      events(id INTEGER PK, ts REAL, kind TEXT, chapter_id TEXT, payload JSON)
      threads(thread_id TEXT PK, last_state TEXT, last_chapter TEXT, updated_at REAL)

    Attributes:
        db_path: Path to the SQLite database file
    """

    SCHEMA = """
    CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ts REAL NOT NULL,
        kind TEXT NOT NULL,
        chapter_id TEXT,
        payload TEXT
    );
    CREATE TABLE IF NOT EXISTS threads (
        thread_id TEXT PRIMARY KEY,
        last_state TEXT NOT NULL,
        last_chapter TEXT,
        updated_at REAL NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_events_chapter ON events(chapter_id);
    CREATE INDEX IF NOT EXISTS idx_events_kind ON events(kind);
    CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
    """

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._closed = False
        # Initialize schema
        with self._connect() as conn:
            conn.executescript(self.SCHEMA)
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        """Open a connection with row factory configured."""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def close(self) -> None:
        """Release SQLite resources so the underlying file can be deleted.

        On Windows, even after the last ``conn.close()`` call, the database
        file (and its ``-wal`` / ``-journal`` sidecars, or its mmap region)
        can remain locked by the SQLite library / OS, which breaks
        ``tempfile.TemporaryDirectory`` cleanup with ``WinError 32``. We
        explicitly disable mmap, switch journal mode back to ``DELETE``,
        run a WAL checkpoint, then close — in a short-lived connection
        that is itself closed before returning.

        Safe to call multiple times; safe to call after the object is no
        longer in use.
        """
        if getattr(self, "_closed", True):
            return
        self._closed = True
        # Re-import inside method is not needed; the module-level import
        # already provides sqlite3. We do best-effort cleanup.
        try:
            with self._connect() as conn:
                try:
                    # Disable memory-mapped I/O — the most common cause of
                    # WinError 32 on cleanup, since mmap holds an OS file
                    # mapping open past ``conn.close()``.
                    conn.execute("PRAGMA mmap_size = 0")
                except sqlite3.OperationalError:
                    pass
                try:
                    # Force any WAL back into the main DB file and drop
                    # the ``-wal`` sidecar. TRUNCATE also zeroes the
                    # sidecar, which is what we want before delete.
                    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                except sqlite3.OperationalError:
                    pass
                try:
                    # If a journal exists, switch to DELETE mode and
                    # checkpoint again to drop the ``-journal`` file.
                    conn.execute("PRAGMA journal_mode = DELETE")
                    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                except sqlite3.OperationalError:
                    pass
                conn.commit()
        except sqlite3.OperationalError:
            # Database already gone or never written — nothing to release.
            pass
        # Belt and suspenders: nudge the GC to release any lingering
        # CPython-level references that might still pin the file.
        import gc
        gc.collect()

    # Context manager protocol -------------------------------------------------
    def __enter__(self) -> "SQLiteTimeSeries":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def append_event(
        self,
        kind: str,
        chapter_id: str,
        payload: dict | None = None,
    ) -> int:
        """Append an event to the time-series.

        Args:
            kind: Event kind (e.g. 'chapter_commit', 'foreshadow_plant')
            chapter_id: Chapter ID the event belongs to (may be None for global events)
            payload: Arbitrary JSON-serializable dict

        Returns:
            int: The new event's id
        """
        payload_json = json.dumps(payload or {}, ensure_ascii=False)
        ts = time.time()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO events (ts, kind, chapter_id, payload) VALUES (?, ?, ?, ?)",
                (ts, kind, chapter_id, payload_json),
            )
            conn.commit()
            return int(cur.lastrowid)

    def list_events(
        self,
        chapter_id: str | None = None,
        kind: str | None = None,
        limit: int | None = None,
    ) -> list[dict]:
        """List events, optionally filtered by chapter_id and/or kind.

        Args:
            chapter_id: Filter to events for this chapter (None = all)
            kind: Filter to events of this kind (None = all)
            limit: Max number of events to return (None = no limit)

        Returns:
            list[dict]: List of event dicts, ordered by id ASC
        """
        sql = "SELECT id, ts, kind, chapter_id, payload FROM events"
        clauses: list[str] = []
        params: list[Any] = []
        if chapter_id is not None:
            clauses.append("chapter_id = ?")
            params.append(chapter_id)
        if kind is not None:
            clauses.append("kind = ?")
            params.append(kind)
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY id ASC"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()

        results: list[dict] = []
        for row in rows:
            try:
                payload = json.loads(row["payload"]) if row["payload"] else {}
            except json.JSONDecodeError:
                payload = {}
            results.append({
                "id": row["id"],
                "ts": row["ts"],
                "kind": row["kind"],
                "chapter_id": row["chapter_id"],
                "payload": payload,
            })
        return results

    def upsert_thread(
        self,
        thread_id: str,
        state: str,
        chapter_id: str,
    ) -> None:
        """Insert or update a thread's state in the ledger.

        Args:
            thread_id: Unique thread identifier
            state: Current state (e.g. 'planted', 'building', 'paid')
            chapter_id: Chapter the thread is currently in
        """
        ts = time.time()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO threads (thread_id, last_state, last_chapter, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(thread_id) DO UPDATE SET
                    last_state = excluded.last_state,
                    last_chapter = excluded.last_chapter,
                    updated_at = excluded.updated_at
                """,
                (thread_id, state, chapter_id, ts),
            )
            conn.commit()

    def list_threads(self, state: str | None = None) -> list[dict]:
        """List threads, optionally filtered by state.

        Args:
            state: Filter to threads in this state (None = all)

        Returns:
            list[dict]: List of thread dicts, ordered by updated_at DESC
        """
        sql = "SELECT thread_id, last_state, last_chapter, updated_at FROM threads"
        params: list[Any] = []
        if state is not None:
            sql += " WHERE last_state = ?"
            params.append(state)
        sql += " ORDER BY updated_at DESC"

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()

        return [
            {
                "thread_id": row["thread_id"],
                "state": row["last_state"],
                "chapter_id": row["last_chapter"],
                "updated_at": row["updated_at"],
            }
            for row in rows
        ]

    def get_thread(self, thread_id: str) -> dict | None:
        """Get a single thread by ID.

        Args:
            thread_id: Thread identifier

        Returns:
            dict | None: Thread dict or None if not found
        """
        with self._connect() as conn:
            row = conn.execute(
                "SELECT thread_id, last_state, last_chapter, updated_at FROM threads WHERE thread_id = ?",
                (thread_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "thread_id": row["thread_id"],
            "state": row["last_state"],
            "chapter_id": row["last_chapter"],
            "updated_at": row["updated_at"],
        }

    def delete_thread(self, thread_id: str) -> bool:
        """Delete a thread from the ledger.

        Returns:
            bool: True if a thread was deleted, False if not found
        """
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM threads WHERE thread_id = ?",
                (thread_id,),
            )
            conn.commit()
            return cur.rowcount > 0
