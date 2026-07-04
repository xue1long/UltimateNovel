"""Voice library — SQLite-backed registry for cloned + catalogue voices (V2.4 task Q).

The library lives at ``~/.novel-fusion/voices.db`` (overridable via
``NOVEL_FUSION_VOICE_DB`` env var).  Voice sample WAV files live under
``~/.novel-fusion/voice_samples/`` — they MUST NOT be bundled with the
Python package (CONSTRAINT from V2.4 spec).

Public surface
--------------
* :class:`VoiceLibrary` — SQLite-backed CRUD
* :func:`register_voice` / :func:`list_voices` / :func:`delete_voice`
  / :func:`get_voice` — module-level conveniences that delegate to a
  process-singleton :class:`VoiceLibrary`.
* :data:`VoiceRecord` — typed view of one row in the ``voices`` table.

Schema
------
::

    voices (
        voice_id      TEXT PRIMARY KEY,
        name          TEXT NOT NULL,
        provider      TEXT NOT NULL,        -- 'edge' | 'azure' | 'elevenlabs'
        language      TEXT,                 -- 'en-US' / 'zh-CN' / ...
        gender        TEXT,                 -- 'male' | 'female' | 'neutral'
        created_at    TEXT NOT NULL,        -- ISO-8601 UTC
        sample_count  INTEGER NOT NULL DEFAULT 0,
        sample_paths  TEXT NOT NULL DEFAULT '[]',  -- JSON array of paths
        tenant_id     TEXT                  -- V2.4 P-ships tenant scope; nullable for catalogue voices
    )

    voice_quotas (
        tenant_id             TEXT PRIMARY KEY,
        max_cloned_voices     INTEGER NOT NULL DEFAULT 5,
        max_minutes_per_month INTEGER NOT NULL DEFAULT 60,
        updated_at            TEXT NOT NULL
    )

V2.4 will widen ``voices.tenant_id`` to a NOT NULL column once the
tenancy migration lands; until then we keep it nullable so a pre-V2.4
deployment can still use the catalogue voices.

Per-tenant quota enforcement lives in
``web_monolith.auth.quotas.QuotaChecker`` (V2.4-P shipped the
``max_cloned_voices_per_tenant`` field).  This module only owns the
library itself — quota checks happen at the route layer.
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
from typing import Any, Iterable


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------


def _default_db_path() -> Path:
    """``~/.novel-fusion/voices.db`` (overridable via ``NOVEL_FUSION_VOICE_DB``)."""
    override = os.environ.get("NOVEL_FUSION_VOICE_DB")
    if override:
        return Path(override)
    return Path.home() / ".novel-fusion" / "voices.db"


def default_voice_samples_dir() -> Path:
    """``~/.novel-fusion/voice_samples/`` — created on demand.

    Voice samples are stored here so they can be backed up by a cron
    job or referenced from the marketplace UI.  V2.4 constraint:
    samples MUST NOT be bundled with the Python wheel.
    """
    override = os.environ.get("NOVEL_FUSION_VOICE_SAMPLES_DIR")
    if override:
        return Path(override)
    return Path.home() / ".novel-fusion" / "voice_samples"


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS voices (
    voice_id     TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    provider     TEXT NOT NULL,
    language     TEXT,
    gender       TEXT,
    created_at   TEXT NOT NULL,
    sample_count INTEGER NOT NULL DEFAULT 0,
    sample_paths TEXT NOT NULL DEFAULT '[]',
    tenant_id    TEXT
);

CREATE INDEX IF NOT EXISTS ix_voices_provider_lang
    ON voices (provider, language);

CREATE INDEX IF NOT EXISTS ix_voices_tenant
    ON voices (tenant_id);

CREATE TABLE IF NOT EXISTS voice_quotas (
    tenant_id             TEXT PRIMARY KEY,
    max_cloned_voices     INTEGER NOT NULL DEFAULT 5,
    max_minutes_per_month INTEGER NOT NULL DEFAULT 60,
    updated_at            TEXT NOT NULL
);
"""


# ---------------------------------------------------------------------------
# DTO
# ---------------------------------------------------------------------------


@dataclass
class VoiceRecord:
    """Typed view of one row in the ``voices`` table."""

    voice_id: str
    name: str
    provider: str
    language: str | None = None
    gender: str | None = None
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    sample_count: int = 0
    sample_paths: list[str] = field(default_factory=list)
    tenant_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable dict — matches the marketplace response shape."""
        return asdict(self)


# ---------------------------------------------------------------------------
# Library
# ---------------------------------------------------------------------------


class VoiceLibrary:
    """SQLite-backed voice registry.

    Parameters
    ----------
    db_path:
        SQLite file path (default ``~/.novel-fusion/voices.db``).
        In-memory ``:memory:`` is supported for tests.
    """

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path else _default_db_path()
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        # ``check_same_thread=False`` so the FastAPI test client can
        # share the connection across threads.  We still serialise
        # mutations with ``self._lock``.
        self._conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,
            detect_types=sqlite3.PARSE_DECLTYPES,
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA_SQL)
        self._conn.commit()

    # -- lifecycle ---------------------------------------------------------

    def close(self) -> None:
        """Close the underlying connection (test helper)."""
        with self._lock:
            self._conn.close()

    def __enter__(self) -> "VoiceLibrary":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    # -- CRUD --------------------------------------------------------------

    def register_voice(self, record: VoiceRecord) -> VoiceRecord:
        """Insert or replace one voice row."""
        if not record.voice_id:
            record.voice_id = f"voice-{uuid.uuid4().hex[:12]}"
        if not record.name or not record.name.strip():
            raise ValueError("register_voice() requires non-empty name")
        if not record.provider:
            raise ValueError("register_voice() requires a provider")
        if record.created_at is None:
            record.created_at = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO voices (
                    voice_id, name, provider, language, gender,
                    created_at, sample_count, sample_paths, tenant_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.voice_id,
                    record.name,
                    record.provider,
                    record.language,
                    record.gender,
                    record.created_at,
                    record.sample_count,
                    json.dumps(list(record.sample_paths)),
                    record.tenant_id,
                ),
            )
            self._conn.commit()
        return record

    def get_voice(self, voice_id: str) -> VoiceRecord | None:
        """Return one voice by id, or ``None``."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM voices WHERE voice_id = ?", (voice_id,)
            ).fetchone()
        return _row_to_record(row)

    def list_voices(
        self,
        *,
        provider: str | None = None,
        language: str | None = None,
        tenant_id: str | None = None,
    ) -> list[VoiceRecord]:
        """List voices, optionally filtered by provider / language / tenant.

        ``tenant_id=None`` returns both catalogue voices (tenant_id NULL)
        and any tenant-scoped voices — this is the marketplace read path.
        """
        sql = "SELECT * FROM voices WHERE 1=1"
        params: list[Any] = []
        if provider:
            sql += " AND provider = ?"
            params.append(provider)
        if language:
            sql += " AND language = ?"
            params.append(language)
        if tenant_id:
            sql += " AND (tenant_id IS NULL OR tenant_id = ?)"
            params.append(tenant_id)
        sql += " ORDER BY created_at DESC, name ASC"
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [_row_to_record(r) for r in rows if r is not None]

    def delete_voice(self, voice_id: str) -> bool:
        """Delete a voice by id; return ``True`` iff the row existed."""
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM voices WHERE voice_id = ?", (voice_id,)
            )
            self._conn.commit()
            return cur.rowcount > 0

    def count_cloned_voices(self, tenant_id: str) -> int:
        """Count cloned voices owned by ``tenant_id`` (provider='elevenlabs'
        OR 'azure' AND tenant_id=...)."""
        with self._lock:
            row = self._conn.execute(
                """
                SELECT COUNT(*) AS n FROM voices
                WHERE tenant_id = ?
                  AND provider IN ('elevenlabs', 'azure')
                """,
                (tenant_id,),
            ).fetchone()
        return int(row["n"]) if row else 0

    # -- quotas ------------------------------------------------------------

    def upsert_voice_quota(
        self,
        tenant_id: str,
        *,
        max_cloned_voices: int = 5,
        max_minutes_per_month: int = 60,
    ) -> None:
        """Insert or update a tenant's voice quota."""
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO voice_quotas (
                    tenant_id, max_cloned_voices, max_minutes_per_month, updated_at
                ) VALUES (?, ?, ?, ?)
                ON CONFLICT(tenant_id) DO UPDATE SET
                    max_cloned_voices = excluded.max_cloned_voices,
                    max_minutes_per_month = excluded.max_minutes_per_month,
                    updated_at = excluded.updated_at
                """,
                (tenant_id, max_cloned_voices, max_minutes_per_month, now),
            )
            self._conn.commit()

    def get_voice_quota(self, tenant_id: str) -> dict[str, int] | None:
        """Return the tenant's quota row, or ``None`` when unconfigured."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM voice_quotas WHERE tenant_id = ?", (tenant_id,)
            ).fetchone()
        if row is None:
            return None
        return {
            "max_cloned_voices": int(row["max_cloned_voices"]),
            "max_minutes_per_month": int(row["max_minutes_per_month"]),
        }


# ---------------------------------------------------------------------------
# Module-level singleton + helpers
# ---------------------------------------------------------------------------


_LOCK = threading.Lock()
_SINGLETON: VoiceLibrary | None = None
_SINGLETON_PATH: Path | None = None


def _singleton(db_path: Path | str | None = None) -> VoiceLibrary:
    """Return the process-singleton :class:`VoiceLibrary`.

    The singleton key includes ``db_path`` so a test that monkeypatches
    the path gets a fresh instance instead of the global default.
    """
    global _SINGLETON, _SINGLETON_PATH
    target = Path(db_path) if db_path else _default_db_path()
    with _LOCK:
        if _SINGLETON is None or _SINGLETON_PATH != target:
            if _SINGLETON is not None:
                try:
                    _SINGLETON.close()
                except Exception:  # noqa: BLE001
                    pass
            _SINGLETON = VoiceLibrary(target)
            _SINGLETON_PATH = target
    return _SINGLETON


def reset_singleton_for_tests() -> None:
    """Drop the cached singleton (test helper)."""
    global _SINGLETON, _SINGLETON_PATH
    with _LOCK:
        if _SINGLETON is not None:
            try:
                _SINGLETON.close()
            except Exception:  # noqa: BLE001
                pass
        _SINGLETON = None
        _SINGLETON_PATH = None


def register_voice(record: VoiceRecord, *, db_path: Path | str | None = None) -> VoiceRecord:
    """Module-level convenience — delegate to the singleton."""
    return _singleton(db_path).register_voice(record)


def list_voices(
    *,
    provider: str | None = None,
    language: str | None = None,
    tenant_id: str | None = None,
    db_path: Path | str | None = None,
) -> list[VoiceRecord]:
    """Module-level convenience — delegate to the singleton."""
    return _singleton(db_path).list_voices(
        provider=provider, language=language, tenant_id=tenant_id
    )


def delete_voice(voice_id: str, *, db_path: Path | str | None = None) -> bool:
    """Module-level convenience — delegate to the singleton."""
    return _singleton(db_path).delete_voice(voice_id)


def get_voice(voice_id: str, *, db_path: Path | str | None = None) -> VoiceRecord | None:
    """Module-level convenience — delegate to the singleton."""
    return _singleton(db_path).get_voice(voice_id)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _row_to_record(row: sqlite3.Row | None) -> VoiceRecord | None:
    if row is None:
        return None
    sample_paths_raw = row["sample_paths"] or "[]"
    try:
        sample_paths = json.loads(sample_paths_raw)
    except json.JSONDecodeError:
        sample_paths = []
    if not isinstance(sample_paths, list):
        sample_paths = []
    return VoiceRecord(
        voice_id=row["voice_id"],
        name=row["name"],
        provider=row["provider"],
        language=row["language"],
        gender=row["gender"],
        created_at=row["created_at"],
        sample_count=int(row["sample_count"] or 0),
        sample_paths=[str(p) for p in sample_paths],
        tenant_id=row["tenant_id"],
    )


__all__ = [
    "VoiceLibrary",
    "VoiceRecord",
    "default_voice_samples_dir",
    "register_voice",
    "list_voices",
    "delete_voice",
    "get_voice",
    "reset_singleton_for_tests",
]