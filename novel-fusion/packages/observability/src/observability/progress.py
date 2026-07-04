"""progress.log writer — per state transition (L3).

Each record is one JSON line with shape::

    {
      "ts": "2026-07-03T12:34:56Z",   # ISO8601 timestamp
      "task_id": "evolve-XXX",        # orchestrator task id (or novel-fusion run id)
      "chapter_id": "ch_005",         # nullable for transitions not attached to a chapter
      "state_from": "draft",
      "state_to":   "review",
      "actor": "L3-workflow-engine",
      "round": 1,                      # optional, for revise loops
      "metadata": {...}                # optional bag
    }
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Union

from ._common import append_jsonl, is_valid_chapter_id

DEFAULT_FILENAME = "progress.log"
REQUIRED_KEYS = ("ts", "task_id", "state_from", "state_to", "actor")


def _validate(record: Dict[str, Any]) -> None:
    missing = [k for k in REQUIRED_KEYS if k not in record]
    if missing:
        raise ValueError(f"progress record missing keys: {missing}")
    if record["state_from"] == record["state_to"]:
        raise ValueError("progress.state_from must differ from state_to")
    if "chapter_id" in record and record["chapter_id"] is not None:
        if not is_valid_chapter_id(record["chapter_id"]):
            raise ValueError(f"invalid chapter_id: {record['chapter_id']!r}")


def build(
    *,
    task_id: str,
    state_from: str,
    state_to: str,
    actor: str = "L3-workflow-engine",
    chapter_id: Optional[str] = None,
    ts: Optional[str] = None,
    round: Optional[int] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Construct a progress record (does NOT persist)."""

    rec: Dict[str, Any] = {
        "ts": ts or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "task_id": task_id,
        "chapter_id": chapter_id,
        "state_from": state_from,
        "state_to": state_to,
        "actor": actor,
    }
    if round is not None:
        rec["round"] = round
    if metadata:
        rec["metadata"] = metadata
    _validate(rec)
    return rec


def write(record: Union[Dict[str, Any], str], root: Union[str, Path] = ".") -> str:
    """Persist a progress record to ``<root>/progress.log``.

    Args:
        record: Either a dict (validated and JSONL-encoded) or a raw
            pre-built JSON string (also validated by re-parsing).
        root: Workspace root. Default ``"."`` (current working dir).

    Returns:
        The absolute path of the JSONL file.
    """

    import json as _json

    target = Path(root).resolve() / DEFAULT_FILENAME
    if isinstance(record, str):
        record = _json.loads(record)
    _validate(record)
    append_jsonl(target, record)
    return str(target)


__all__ = ["write", "build", "DEFAULT_FILENAME"]
