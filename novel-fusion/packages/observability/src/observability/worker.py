"""worker.log writer — per LLM call (L1).

Each record is one JSON line with shape::

    {
      "ts": "2026-07-03T12:34:56Z",
      "chapter_id": "ch_005",         # nullable if not yet bound
      "model_used": "claude-opus-4-6",
      "model_class": "premium",       # cheap|standard|premium
      "tokens_in": 1234,
      "tokens_out": 567,
      "cost_usd": 0.012,
      "cache_hit": false,
      "latency_ms": 4321,
      "task_id": "evolve-XXX",        # optional
      "metadata": {...}               # optional bag
    }
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Union

from ._common import append_jsonl, is_valid_chapter_id

DEFAULT_FILENAME = "worker.log"
REQUIRED_KEYS = ("ts", "model_used", "model_class",
                 "tokens_in", "tokens_out", "cost_usd", "cache_hit", "latency_ms")
_VALID_MODEL_CLASSES = {"cheap", "standard", "premium"}


def _validate(record: Dict[str, Any]) -> None:
    missing = [k for k in REQUIRED_KEYS if k not in record]
    if missing:
        raise ValueError(f"worker record missing keys: {missing}")
    if record["model_class"] not in _VALID_MODEL_CLASSES:
        raise ValueError(f"model_class must be one of {_VALID_MODEL_CLASSES}; got {record['model_class']!r}")
    if not isinstance(record["cache_hit"], bool):
        raise ValueError("cache_hit must be a bool")
    for k in ("tokens_in", "tokens_out", "cost_usd", "latency_ms"):
        if not isinstance(record[k], (int, float)) or record[k] < 0:
            raise ValueError(f"{k} must be a non-negative number; got {record[k]!r}")
    if "chapter_id" in record and record["chapter_id"] is not None:
        if not is_valid_chapter_id(record["chapter_id"]):
            raise ValueError(f"invalid chapter_id: {record['chapter_id']!r}")


def build(
    *,
    model_used: str,
    model_class: str,
    tokens_in: int,
    tokens_out: int,
    cost_usd: float,
    cache_hit: bool,
    latency_ms: int,
    chapter_id: Optional[str] = None,
    task_id: Optional[str] = None,
    ts: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build (but do not persist) a worker record."""

    rec: Dict[str, Any] = {
        "ts": ts or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "model_used": model_used,
        "model_class": model_class,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "cost_usd": float(cost_usd),
        "cache_hit": cache_hit,
        "latency_ms": int(latency_ms),
    }
    if chapter_id is not None:
        rec["chapter_id"] = chapter_id
    if task_id is not None:
        rec["task_id"] = task_id
    if metadata:
        rec["metadata"] = metadata
    _validate(rec)
    return rec


def write(record: Union[Dict[str, Any], str], root: Union[str, Path] = ".") -> str:
    """Persist a worker record to ``<root>/worker.log``.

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
