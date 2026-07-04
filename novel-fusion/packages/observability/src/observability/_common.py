"""Internal helpers shared by the 4 observability submodules."""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, Tuple

_CHAPTER_ID_RE = re.compile(r"^[A-Za-z0-9_\-\.]{1,128}$")


def is_valid_chapter_id(value: Any) -> bool:
    return isinstance(value, str) and bool(_CHAPTER_ID_RE.match(value))


def atomic_write_text(target: Path, content: str) -> None:
    """Write ``content`` to ``target`` atomically (temp + os.replace)."""

    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, target)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def append_jsonl(target: Path, record: Dict[str, Any]) -> int:
    """Append a single JSON-encoded record to a JSONL file. Returns new line count."""

    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
    with open(target, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")
        fh.flush()
    return sum(1 for _ in open(target, encoding="utf-8"))
