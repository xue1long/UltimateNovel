"""Per-tenant usage collector for V2.6 task 2.

Captures daily snapshots of four metrics that drive the per-tenant
dashboard:

* ``llm_calls``         — chat-style LLM invocations (rolls up from
                           the V1.9 ``chat_total`` counter in
                           production; from a callable hook in
                           tests).
* ``storage_bytes``     — on-disk bytes under the L2 project tree
                           (same rollup logic as
                           :func:`web_monolith.auth.quotas._project_dir_size`).
* ``chapters``          — total chapter count owned by the tenant
                           (computed from ``chapters`` table — the
                           V1.5+ ``ProjectLayout`` carries them as a
                           pydantic list).
* ``published_runs``    — successful export events for the day
                           (``publishing_events_total{kind="pdf-exported",
                           success="1"}``).

The collector is intentionally pure-Python: it opens a per-tenant
SQLite database at ``~/.novel-fusion/usage.db`` (configurable via
``NOVEL_FUSION_USAGE_DB``), creates a single ``usage`` table, and
runs UPSERT-style inserts so re-running :meth:`collect_daily` for
the same tenant / date idempotently replaces the row.

Concurrency
-----------
A module-level :class:`threading.RLock` guards every mutation.  The
underlying SQLite connection is opened per-operation (the same
pattern as :class:`web_monolith.audit.store.AuditStore`) so the
collector is safe to share across FastAPI worker threads.
"""
from __future__ import annotations

import logging
import os
import sqlite3
import threading
from datetime import date as _date_cls, datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

from pydantic import BaseModel, ConfigDict, Field

_LOG = logging.getLogger(__name__)

_DEFAULT_DB_PATH = Path.home() / ".novel-fusion" / "usage.db"


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS usage (
    tenant_id        TEXT NOT NULL,
    date             TEXT NOT NULL,
    llm_calls        INTEGER NOT NULL DEFAULT 0,
    storage_bytes    INTEGER NOT NULL DEFAULT 0,
    chapters         INTEGER NOT NULL DEFAULT 0,
    published_runs   INTEGER NOT NULL DEFAULT 0,
    collected_at     TEXT NOT NULL,
    PRIMARY KEY (tenant_id, date)
);
CREATE INDEX IF NOT EXISTS idx_usage_tenant_date ON usage(tenant_id, date);
"""


class Usage(BaseModel):
    """One row of per-tenant daily usage."""

    model_config = ConfigDict(extra="forbid")

    tenant_id: str
    date: str  # ISO-8601 YYYY-MM-DD (UTC day)
    llm_calls: int = Field(default=0, ge=0)
    storage_bytes: int = Field(default=0, ge=0)
    chapters: int = Field(default=0, ge=0)
    published_runs: int = Field(default=0, ge=0)
    collected_at: str = ""

    def to_row(self) -> dict[str, Any]:
        return {
            "tenant_id": self.tenant_id,
            "date": self.date,
            "llm_calls": self.llm_calls,
            "storage_bytes": self.storage_bytes,
            "chapters": self.chapters,
            "published_runs": self.published_runs,
            "collected_at": self.collected_at or _utc_now_iso(),
        }

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "Usage":
        return cls(
            tenant_id=row["tenant_id"],
            date=row["date"],
            llm_calls=int(row.get("llm_calls", 0) or 0),
            storage_bytes=int(row.get("storage_bytes", 0) or 0),
            chapters=int(row.get("chapters", 0) or 0),
            published_runs=int(row.get("published_runs", 0) or 0),
            collected_at=row.get("collected_at", "") or "",
        )


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _iso_date(d: _date_cls | str | None) -> str:
    """Normalise a date-like input to ISO YYYY-MM-DD (UTC)."""
    if d is None:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if isinstance(d, str):
        return d[:10]
    return d.strftime("%Y-%m-%d")


# ---------------------------------------------------------------------------
# Optional hooks — let operators / tests inject custom data sources.
# ---------------------------------------------------------------------------


# A ``llm_calls_probe`` returns the count of LLM calls for a given
# tenant+date.  Production wires this to a Prometheus reader
# (``sum(increase(chat_total{tenant="X"}[1d]))``); tests inject a
# stub.  Same pattern for the others.
LlmCallsProbe = Callable[[str, str], int]
StorageProbe = Callable[[str], int]
ChapterCountProbe = Callable[[str], int]
PublishedRunsProbe = Callable[[str, str], int]


def default_storage_probe(tenant_id: str) -> int:
    """Default L2 storage rollup — 0 unless an override is provided."""
    return 0


def default_chapter_probe(tenant_id: str) -> int:
    """Default chapter count — 0 unless an override is provided."""
    return 0


def default_llm_probe(tenant_id: str, day_iso: str) -> int:
    """Default LLM-call probe — 0.

    Production code should wire this into a Prometheus adapter;
    without an adapter the dashboard shows the live WebSocket /
    publishing counters plus the SQLite history instead.
    """
    return 0


def default_published_probe(tenant_id: str, day_iso: str) -> int:
    """Default publishing-events probe — 0 unless overridden."""
    return 0


# ---------------------------------------------------------------------------
# UsageCollector
# ---------------------------------------------------------------------------


class UsageCollector:
    """Per-tenant daily usage rollup (V2.6 task 2).

    Parameters
    ----------
    db_path : str | Path | None
        SQLite file location; ``None`` honours ``NOVEL_FUSION_USAGE_DB``.
    llm_probe : callable | None
        ``(tenant_id, date_iso) -> int`` returning the LLM call count
        for a day.
    storage_probe : callable | None
        ``(tenant_id) -> int`` returning the L2 on-disk byte total
        (matches the V2.1 quota rollup convention).
    chapter_probe : callable | None
        ``(tenant_id) -> int`` returning the chapter count.
    published_probe : callable | None
        ``(tenant_id, date_iso) -> int`` returning the day's
        successful publish count.
    """

    _LOCK = threading.RLock()

    def __init__(
        self,
        db_path: str | Path | None = None,
        *,
        llm_probe: LlmCallsProbe | None = None,
        storage_probe: StorageProbe | None = None,
        chapter_probe: ChapterCountProbe | None = None,
        published_probe: PublishedRunsProbe | None = None,
    ) -> None:
        env_path = os.environ.get("NOVEL_FUSION_USAGE_DB")
        if db_path is None:
            db_path = env_path or _DEFAULT_DB_PATH
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._llm_probe = llm_probe or default_llm_probe
        self._storage_probe = storage_probe or default_storage_probe
        self._chapter_probe = chapter_probe or default_chapter_probe
        self._published_probe = published_probe or default_published_probe
        self._initialise_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _initialise_schema(self) -> None:
        with UsageCollector._LOCK:
            with self._connect() as conn:
                conn.executescript(_SCHEMA_SQL)

    # -- collection --------------------------------------------------------

    def collect_daily(
        self,
        tenant_id: str,
        day: _date_cls | str | None = None,
    ) -> Usage:
        """Snapshot usage for ``tenant_id`` on ``day`` (UTC).

        Idempotent — running twice for the same tenant+date UPSERTs
        the row.  Returns the resulting :class:`Usage`.
        """
        if not tenant_id:
            raise ValueError("tenant_id is required")
        day_iso = _iso_date(day)
        llm_calls = int(self._llm_probe(tenant_id, day_iso) or 0)
        storage = int(self._storage_probe(tenant_id) or 0)
        chapters = int(self._chapter_probe(tenant_id) or 0)
        published = int(self._published_probe(tenant_id, day_iso) or 0)
        usage = Usage(
            tenant_id=tenant_id,
            date=day_iso,
            llm_calls=llm_calls,
            storage_bytes=storage,
            chapters=chapters,
            published_runs=published,
            collected_at=_utc_now_iso(),
        )
        self._upsert(usage)
        _LOG.info(
            "analytics: collected usage tenant=%s date=%s llm=%d storage=%d",
            tenant_id, day_iso, llm_calls, storage,
        )
        return usage

    def _upsert(self, usage: Usage) -> None:
        row = usage.to_row()
        with UsageCollector._LOCK, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO usage
                    (tenant_id, date, llm_calls, storage_bytes,
                     chapters, published_runs, collected_at)
                VALUES
                    (:tenant_id, :date, :llm_calls, :storage_bytes,
                     :chapters, :published_runs, :collected_at)
                ON CONFLICT(tenant_id, date) DO UPDATE SET
                    llm_calls        = excluded.llm_calls,
                    storage_bytes    = excluded.storage_bytes,
                    chapters         = excluded.chapters,
                    published_runs   = excluded.published_runs,
                    collected_at     = excluded.collected_at
                """,
                row,
            )

    # -- queries -----------------------------------------------------------

    def query(
        self,
        tenant_id: str,
        *,
        days: int = 30,
    ) -> list[Usage]:
        """Return the last ``days`` rows for ``tenant_id`` (oldest first).

        ``days <= 0`` returns every row.  Always tenant-scoped — never
        reads another tenant's data.
        """
        if not tenant_id:
            raise ValueError("tenant_id is required")
        with UsageCollector._LOCK, self._connect() as conn:
            if days and days > 0:
                cur = conn.execute(
                    """
                    SELECT tenant_id, date, llm_calls, storage_bytes,
                           chapters, published_runs, collected_at
                      FROM usage
                     WHERE tenant_id = ?
                       AND date >= date('now', ?)
                     ORDER BY date ASC
                    """,
                    (tenant_id, f"-{int(days)} days"),
                )
            else:
                cur = conn.execute(
                    """
                    SELECT tenant_id, date, llm_calls, storage_bytes,
                           chapters, published_runs, collected_at
                      FROM usage
                     WHERE tenant_id = ?
                     ORDER BY date ASC
                    """,
                    (tenant_id,),
                )
            rows = cur.fetchall()
        return [Usage.from_row(dict(r)) for r in rows]

    def latest(self, tenant_id: str) -> Usage | None:
        """Return the most recent row for ``tenant_id`` or ``None``."""
        if not tenant_id:
            raise ValueError("tenant_id is required")
        with UsageCollector._LOCK, self._connect() as conn:
            cur = conn.execute(
                """
                SELECT tenant_id, date, llm_calls, storage_bytes,
                       chapters, published_runs, collected_at
                  FROM usage
                 WHERE tenant_id = ?
                 ORDER BY date DESC
                 LIMIT 1
                """,
                (tenant_id,),
            )
            row = cur.fetchone()
        if row is None:
            return None
        return Usage.from_row(dict(row))

    def collect_for_tenants(
        self,
        tenant_ids: Iterable[str],
        *,
        day: _date_cls | str | None = None,
    ) -> list[Usage]:
        """Bulk helper — call :meth:`collect_daily` for each tenant."""
        out: list[Usage] = []
        for tenant_id in tenant_ids:
            if not tenant_id:
                continue
            out.append(self.collect_daily(tenant_id, day))
        return out

    # -- maintenance -------------------------------------------------------

    def vacuum(self) -> None:
        with UsageCollector._LOCK, self._connect() as conn:
            conn.execute("VACUUM;")

    def checkpoint(self) -> None:
        with UsageCollector._LOCK, self._connect() as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")


def build_default_usage_collector(
    db_path: str | Path | None = None,
    **probes: Callable[..., int],
) -> UsageCollector:
    """Factory honouring ``NOVEL_FUSION_USAGE_DB`` env var."""
    env_path = os.environ.get("NOVEL_FUSION_USAGE_DB")
    chosen = db_path if db_path is not None else (env_path or None)
    return UsageCollector(db_path=chosen, **probes)


__all__ = [
    "Usage",
    "UsageCollector",
    "build_default_usage_collector",
    "default_llm_probe",
    "default_storage_probe",
    "default_chapter_probe",
    "default_published_probe",
]
