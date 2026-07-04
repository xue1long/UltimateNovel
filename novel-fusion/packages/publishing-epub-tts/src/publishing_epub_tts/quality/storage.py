"""SQLite-backed storage for A/B tests (V2.5 task 2).

Two tables:

* ``ab_tests`` — the test definition (name, voice_a/b, metric,
  target_renders, created_at).
* ``ab_results`` — one row per (test, chapter, voice) outcome.

Database path defaults to ``~/.novel-fusion/ab_tests.db`` (overridable
via ``NOVEL_FUSION_AB_DB`` env var).  An in-memory ``:memory:`` DB is
supported for tests.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _default_db_path() -> Path:
    """``~/.novel-fusion/ab_tests.db`` (overridable via ``NOVEL_FUSION_AB_DB``)."""
    override = os.environ.get("NOVEL_FUSION_AB_DB")
    if override:
        return Path(override)
    return Path.home() / ".novel-fusion" / "ab_tests.db"


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ab_tests (
    test_id        TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    voice_a        TEXT NOT NULL,
    voice_b        TEXT NOT NULL,
    metric         TEXT NOT NULL,
    target_renders INTEGER NOT NULL,
    chapter_pairs  TEXT NOT NULL DEFAULT '[]',
    created_at     TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_ab_tests_metric
    ON ab_tests (metric);

CREATE TABLE IF NOT EXISTS ab_results (
    result_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    test_id      TEXT NOT NULL,
    chapter_id   TEXT NOT NULL,
    voice        TEXT NOT NULL,
    score        REAL NOT NULL,
    mp3_path     TEXT,
    rendered_at  TEXT NOT NULL,
    FOREIGN KEY (test_id) REFERENCES ab_tests (test_id)
);

CREATE INDEX IF NOT EXISTS ix_ab_results_test
    ON ab_results (test_id);

CREATE INDEX IF NOT EXISTS ix_ab_results_voice
    ON ab_results (voice);

-- V2.7 task 1 — A/B test marketplace (cross-tenant MOS data lake).
CREATE TABLE IF NOT EXISTS marketplace_listings (
    id               TEXT PRIMARY KEY,
    ab_test_id       TEXT NOT NULL,
    owner_tenant_id  TEXT NOT NULL,
    visibility       TEXT NOT NULL DEFAULT 'private',
    opt_in_at        TEXT,
    mos_score        REAL NOT NULL,
    voice_a_id       TEXT NOT NULL,
    voice_b_id       TEXT NOT NULL,
    winner           TEXT NOT NULL DEFAULT 'tie',
    p_value          REAL NOT NULL DEFAULT 1.0,
    effect_size      REAL NOT NULL DEFAULT 0.0
);

CREATE INDEX IF NOT EXISTS ix_marketplace_owner
    ON marketplace_listings (owner_tenant_id);
CREATE INDEX IF NOT EXISTS ix_marketplace_visibility
    ON marketplace_listings (visibility);
CREATE INDEX IF NOT EXISTS ix_marketplace_test
    ON marketplace_listings (ab_test_id);

CREATE TABLE IF NOT EXISTS marketplace_views (
    listing_id        TEXT NOT NULL,
    viewer_tenant_id  TEXT NOT NULL,
    viewed_at         TEXT NOT NULL,
    FOREIGN KEY (listing_id) REFERENCES marketplace_listings (id)
);

CREATE INDEX IF NOT EXISTS ix_marketplace_views_listing
    ON marketplace_views (listing_id);

CREATE INDEX IF NOT EXISTS ix_marketplace_views_viewer
    ON marketplace_views (viewer_tenant_id);
"""


@dataclass
class ABResult:
    """One row of :class:`ABTestStore.get_test_results`."""

    result_id: int
    test_id: str
    chapter_id: str
    voice: str
    score: float
    mp3_path: str | None
    rendered_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ABTestStore:
    """SQLite-backed A/B test registry + result log."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path else _default_db_path()
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,
            detect_types=sqlite3.PARSE_DECLTYPES,
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA_SQL)
        self._conn.commit()

    # -- lifecycle --------------------------------------------------------

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> "ABTestStore":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    # -- tests ------------------------------------------------------------

    def record_test(self, test: Any) -> str:
        """Persist an :class:`ABTest` and return its ``test_id``.

        If the test already has a ``test_id`` and a row exists, the
        call is idempotent (returns the existing id).
        """
        # Late-import ABTest through the canonical package re-export
        # so the isinstance check sees the SAME class that callers
        # constructed (no matter which import path they used).
        from publishing_epub_tts import ABTest as _ABTest  # type: ignore

        if not isinstance(test, _ABTest):
            raise TypeError(
                f"record_test expects an ABTest instance; got {type(test).__name__}"
            )
        if test.test_id is None:
            test.test_id = f"abt-{uuid.uuid4().hex[:12]}"
        if test.created_at is None:
            test.created_at = datetime.now(timezone.utc).isoformat()

        with self._lock:
            existing = self._conn.execute(
                "SELECT test_id FROM ab_tests WHERE test_id = ?",
                (test.test_id,),
            ).fetchone()
            if existing is not None:
                return test.test_id
            self._conn.execute(
                """
                INSERT INTO ab_tests (
                    test_id, name, voice_a, voice_b,
                    metric, target_renders, chapter_pairs, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    test.test_id,
                    test.name,
                    test.voice_a,
                    test.voice_b,
                    test.metric,
                    test.target_renders,
                    json.dumps([list(p) for p in test.chapter_pairs]),
                    test.created_at,
                ),
            )
            self._conn.commit()
        return test.test_id

    def list_tests(self) -> list[dict[str, Any]]:
        """Return all tests, most recent first."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM ab_tests ORDER BY created_at DESC, name ASC"
            ).fetchall()
        return [_row_to_test_dict(r) for r in rows]

    def get_test(self, test_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM ab_tests WHERE test_id = ?", (test_id,)
            ).fetchone()
        return _row_to_test_dict(row) if row else None

    def delete_test(self, test_id: str) -> bool:
        """Delete a test + its results.  Returns True iff a row existed."""
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM ab_tests WHERE test_id = ?", (test_id,)
            )
            self._conn.commit()
            deleted = cur.rowcount > 0
        if deleted:
            with self._lock:
                self._conn.execute(
                    "DELETE FROM ab_results WHERE test_id = ?", (test_id,)
                )
                self._conn.commit()
        return deleted

    # -- results ----------------------------------------------------------

    def record_result(
        self,
        *,
        test_id: str,
        chapter_id: str,
        voice: str,
        score: float,
        mp3_path: str | Path | None = None,
        rendered_at: str | None = None,
    ) -> int:
        """Persist one per-chapter outcome.  Returns ``result_id``."""
        if not test_id:
            raise ValueError("record_result() requires test_id")
        if not chapter_id:
            raise ValueError("record_result() requires chapter_id")
        if not voice:
            raise ValueError("record_result() requires voice")
        when = rendered_at or datetime.now(timezone.utc).isoformat()
        mp3 = str(mp3_path) if mp3_path is not None else None
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO ab_results (
                    test_id, chapter_id, voice, score, mp3_path, rendered_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (test_id, chapter_id, voice, float(score), mp3, when),
            )
            self._conn.commit()
            return int(cur.lastrowid or 0)

    def get_test_results(self, test_id: str) -> list[ABResult]:
        """Return all results for ``test_id`` in render order."""
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT result_id, test_id, chapter_id, voice,
                       score, mp3_path, rendered_at
                FROM ab_results
                WHERE test_id = ?
                ORDER BY result_id ASC
                """,
                (test_id,),
            ).fetchall()
        return [
            ABResult(
                result_id=int(r["result_id"]),
                test_id=r["test_id"],
                chapter_id=r["chapter_id"],
                voice=r["voice"],
                score=float(r["score"]),
                mp3_path=r["mp3_path"],
                rendered_at=r["rendered_at"],
            )
            for r in rows
        ]

    def get_voice_history(self, voice: str, *, limit: int = 200) -> list[ABResult]:
        """Return historical scores for ``voice`` across all tests.

        Used by the leaderboard ``/history`` endpoint.
        """
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT result_id, test_id, chapter_id, voice,
                       score, mp3_path, rendered_at
                FROM ab_results
                WHERE voice = ?
                ORDER BY rendered_at DESC, result_id DESC
                LIMIT ?
                """,
                (voice, int(limit)),
            ).fetchall()
        return [
            ABResult(
                result_id=int(r["result_id"]),
                test_id=r["test_id"],
                chapter_id=r["chapter_id"],
                voice=r["voice"],
                score=float(r["score"]),
                mp3_path=r["mp3_path"],
                rendered_at=r["rendered_at"],
            )
            for r in rows
        ]

    def get_leaderboard(self, metric: str = "mos", *, limit: int = 20) -> list[dict[str, Any]]:
        """Return the top-``limit`` voices ranked by mean score.

        The leaderboard view is metric-aware: ``mos`` ranks by mean
        MOS (higher better); ``latency`` / ``cost`` rank by mean
        metric (lower better).
        """
        if metric not in {"mos", "latency", "cost"}:
            metric = "mos"
        # We aggregate per voice across ALL tests touching that voice
        # in the requested metric.  Tests for the *other* metric are
        # filtered out so a MOS test doesn't pollute the latency
        # leaderboard.
        order = "ASC" if metric in {"latency", "cost"} else "DESC"
        with self._lock:
            rows = self._conn.execute(
                f"""
                SELECT r.voice,
                       AVG(r.score) AS mean_score,
                       COUNT(r.result_id) AS sample_count,
                       MAX(r.rendered_at) AS last_rendered_at
                FROM ab_results r
                JOIN ab_tests t ON t.test_id = r.test_id
                WHERE t.metric = ?
                GROUP BY r.voice
                ORDER BY mean_score {order}
                LIMIT ?
                """,
                (metric, int(limit)),
            ).fetchall()
        return [
            {
                "voice": r["voice"],
                "mean_score": float(r["mean_score"]),
                "sample_count": int(r["sample_count"]),
                "last_rendered_at": r["last_rendered_at"],
                "metric": metric,
            }
            for r in rows
        ]


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _row_to_test_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    pairs_raw = row["chapter_pairs"] or "[]"
    try:
        pairs = json.loads(pairs_raw)
    except json.JSONDecodeError:
        pairs = []
    if not isinstance(pairs, list):
        pairs = []
    return {
        "test_id": row["test_id"],
        "name": row["name"],
        "voice_a": row["voice_a"],
        "voice_b": row["voice_b"],
        "metric": row["metric"],
        "target_renders": int(row["target_renders"]),
        "chapter_pairs": [tuple(p) for p in pairs],
        "created_at": row["created_at"],
    }


__all__ = ["ABTestStore", "ABResult"]

# ---------------------------------------------------------------------------
# V2.7 task 1 — A/B test marketplace (SQLite-backed listing + view store)
# ---------------------------------------------------------------------------


class MarketplaceStoreSQLite:
    """Thin SQLite facade for ``marketplace_listings`` + ``marketplace_views``.

    Kept separate from :class:`ABTestStore` because the marketplace
    schema grew on top of V2.5 and we don't want to widen the V2.5
    contract by accident.  Construction uses the same ``db_path`` as
    :class:`ABTestStore` so the queries live in the same DB file.
    """

    def __init__(self, db_path: Path | str) -> None:
        self._db_path = (
            Path(db_path) if str(db_path) != ":memory:" else Path(":memory:")
        )
        if str(self._db_path) != ":memory:":
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            str(self._db_path),
            check_same_thread=False,
            detect_types=sqlite3.PARSE_DECLTYPES,
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA_SQL)
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # -- listings ---------------------------------------------------------

    def upsert(self, listing: Any) -> None:
        from .marketplace import MarketplaceListing  # type: ignore

        if not isinstance(listing, MarketplaceListing):
            raise TypeError(
                "MarketplaceStoreSQLite.upsert expects a MarketplaceListing instance"
            )
        row = listing.to_row()
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO marketplace_listings (
                    id, ab_test_id, owner_tenant_id, visibility,
                    opt_in_at, mos_score, voice_a_id, voice_b_id,
                    winner, p_value, effect_size
                ) VALUES (
                    :id, :ab_test_id, :owner_tenant_id, :visibility,
                    :opt_in_at, :mos_score, :voice_a_id, :voice_b_id,
                    :winner, :p_value, :effect_size
                )
                """,
                row,
            )
            self._conn.commit()

    def get_by_test(self, test_id: str) -> Any | None:
        from .marketplace import MarketplaceListing  # type: ignore

        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM marketplace_listings WHERE ab_test_id = ?",
                (test_id,),
            ).fetchone()
        if row is None:
            return None
        return MarketplaceListing.from_row(dict(row))

    def list_public(
        self,
        *,
        voice_filter: str | None = None,
        min_mos: float = 0.0,
        max_mos: float = 5.0,
    ) -> list[Any]:
        from .marketplace import MarketplaceListing, Visibility  # type: ignore

        clauses: list[str] = [
            "visibility IN (?, ?)",
            "mos_score >= ?",
            "mos_score <= ?",
        ]
        params: list[Any] = [
            Visibility.ANONYMIZED_PUBLIC.value,
            Visibility.ATTRIBUTED_PUBLIC.value,
            float(min_mos),
            float(max_mos),
        ]
        if voice_filter:
            clauses.append("(voice_a_id = ? OR voice_b_id = ?)")
            params.extend([voice_filter, voice_filter])
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM marketplace_listings WHERE "
                + " AND ".join(clauses)
                + " ORDER BY mos_score DESC",
                tuple(params),
            ).fetchall()
        return [MarketplaceListing.from_row(dict(r)) for r in rows]

    def list_public_anon(self) -> list[Any]:
        from .marketplace import MarketplaceListing, Visibility  # type: ignore

        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM marketplace_listings WHERE visibility = ?",
                (Visibility.ANONYMIZED_PUBLIC.value,),
            ).fetchall()
        return [MarketplaceListing.from_row(dict(r)) for r in rows]

    def list_for_owner(
        self,
        *,
        owner_tenant_id: str,
        voice_filter: str | None = None,
        min_mos: float = 0.0,
        max_mos: float = 5.0,
    ) -> list[Any]:
        """Return every PRIVATE listing owned by ``owner_tenant_id``
        that falls inside the supplied MOS / voice filters.

        Used by :meth:`Marketplace.search` so the same endpoint can
        double as the "my listings" view for a tenant.
        """
        from .marketplace import MarketplaceListing, Visibility  # type: ignore

        clauses: list[str] = [
            "visibility = ?",
            "owner_tenant_id = ?",
            "mos_score >= ?",
            "mos_score <= ?",
        ]
        params: list[Any] = [
            Visibility.PRIVATE.value,
            owner_tenant_id,
            float(min_mos),
            float(max_mos),
        ]
        if voice_filter:
            clauses.append("(voice_a_id = ? OR voice_b_id = ?)")
            params.extend([voice_filter, voice_filter])
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM marketplace_listings WHERE "
                + " AND ".join(clauses)
                + " ORDER BY mos_score DESC",
                tuple(params),
            ).fetchall()
        return [MarketplaceListing.from_row(dict(r)) for r in rows]

    # -- opt-ins + views --------------------------------------------------

    def record_opt_in(self, listing_id: str, tenant_id: str) -> None:
        when = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO marketplace_views (
                    listing_id, viewer_tenant_id, viewed_at
                ) VALUES (?, ?, ?)
                """,
                (listing_id, tenant_id, when),
            )
            self._conn.commit()

    def record_view(self, listing_id: str, viewer_tenant_id: str) -> None:
        self.record_opt_in(listing_id, viewer_tenant_id)

    def opted_in_tenants(self, listing_id: str) -> list[str]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT DISTINCT viewer_tenant_id
                FROM marketplace_views
                WHERE listing_id = ?
                """,
                (listing_id,),
            ).fetchall()
        return [r["viewer_tenant_id"] for r in rows]


__all__ = ["ABTestStore", "ABResult", "MarketplaceStoreSQLite"]
