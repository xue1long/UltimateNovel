"""status.json writer — published per state transition (L3).

A single JSON document at ``<root>/status.json`` containing the latest
known state of the L3 run. The shape is:

    {
      "ts":          "2026-07-03T12:34:56Z",
      "task_id":     "evolve-XXX",
      "current_state":      "review",
      "previous_state":     "draft",
      "last_committed_chapter": "ch_005",
      "last_artifact_path":    "/abs/path/to/result.md",
      "health":       "ok" | "degraded" | "blocked",
      "counters":     {...},        # free-form
      "active_foreshadow_count": 3,
      "metadata":     {...}
    """

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Union

from ._common import atomic_write_text, is_valid_chapter_id

DEFAULT_FILENAME = "status.json"
_REQUIRED_KEYS = ("task_id", "current_state")
_VALID_HEALTH = {"ok", "degraded", "blocked"}


def _validate(record: Dict[str, Any]) -> None:
    missing = [k for k in _REQUIRED_KEYS if k not in record]
    if missing:
        raise ValueError(f"status record missing keys: {missing}")
    if "health" in record and record["health"] not in _VALID_HEALTH:
        raise ValueError(f"health must be one of {_VALID_HEALTH}; got {record['health']!r}")
    if "last_committed_chapter" in record and record["last_committed_chapter"] is not None:
        if not is_valid_chapter_id(record["last_committed_chapter"]):
            raise ValueError(
                f"invalid last_committed_chapter: {record['last_committed_chapter']!r}"
            )


def build(
    *,
    task_id: str,
    current_state: str,
    previous_state: Optional[str] = None,
    last_committed_chapter: Optional[str] = None,
    last_artifact_path: Optional[str] = None,
    health: str = "ok",
    counters: Optional[Dict[str, Any]] = None,
    active_foreshadow_count: Optional[int] = None,
    ts: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build (but do not persist) the status record."""

    rec: Dict[str, Any] = {
        "ts": ts or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "task_id": task_id,
        "current_state": current_state,
        "health": health,
    }
    if previous_state is not None:
        rec["previous_state"] = previous_state
    if last_committed_chapter is not None:
        rec["last_committed_chapter"] = last_committed_chapter
    if last_artifact_path is not None:
        rec["last_artifact_path"] = last_artifact_path
    if counters:
        rec["counters"] = counters
    if active_foreshadow_count is not None:
        rec["active_foreshadow_count"] = int(active_foreshadow_count)
    if metadata:
        rec["metadata"] = metadata
    _validate(rec)
    return rec


def write(record: Union[Dict[str, Any], str], root: Union[str, Path] = ".") -> str:
    """Persist the latest status snapshot to ``<root>/status.json``.

    Always rewrites (this is a snapshot, not an append-log).
    """

    target = Path(root).resolve() / DEFAULT_FILENAME
    if isinstance(record, str):
        record = json.loads(record)
    _validate(record)

    # Always stamp a ts on persist; callers can pass one in via build().
    if "ts" not in record:
        record["ts"] = (
            datetime.now(timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z")
        )

    atomic_write_text(target, json.dumps(record, ensure_ascii=False, indent=2))
    return str(target)


__all__ = ["write", "build", "DEFAULT_FILENAME"]
