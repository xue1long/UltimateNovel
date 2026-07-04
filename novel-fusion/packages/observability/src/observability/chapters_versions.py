"""chapters/.versions/<chapter_id>/ pre-revision snapshot writer (L2).

A chapter version is a directory containing:

    <root>/chapters/.versions/<chapter_id>/<timestamp>/
        chapter.md         # the body content
        chapter.meta.json  # frontmatter + version metadata
        threads.json       # active_foreshadows (snapshot)

This lets the L3 workflow-engine (and the L2 memory) recover chapter.md
after a revision, and provides an audit trail of every revision boundary.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from ._common import atomic_write_text, is_valid_chapter_id

ROOT_DIRNAME = "chapters"
VERSIONS_DIRNAME = ".versions"

_REQUIRED_FRONTMATTER_KEYS = ("chapter_id",)
_OPTIONAL_FRONTMATTER_KEYS = ("title", "tags", "status", "round")


def _validate(frontmatter: Dict[str, Any]) -> None:
    if not isinstance(frontmatter, dict):
        raise ValueError("frontmatter must be a dict")
    missing = [k for k in _REQUIRED_FRONTMATTER_KEYS if k not in frontmatter]
    if missing:
        raise ValueError(f"frontmatter missing keys: {missing}")
    if not is_valid_chapter_id(frontmatter["chapter_id"]):
        raise ValueError(f"invalid chapter_id: {frontmatter['chapter_id']!r}")


def _timestamp() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
        .replace(":", "-")
    )


def _safe_segment(s: str) -> str:
    """Filesystem-safe version segment (alphanum + '.', '-', '_')."""

    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", s)
    return cleaned[:128] or "snap"


def build(
    *,
    chapter_id: str,
    body: str,
    frontmatter: Optional[Dict[str, Any]] = None,
    threads: Optional[List[Dict[str, Any]]] = None,
    version_label: Optional[str] = None,
    ts: Optional[str] = None,
) -> Dict[str, Any]:
    """Construct (but do not persist) the version payload.

    Returns a dict with all four parts ('chapter.md', 'chapter.meta.json',
    'threads.json', 'manifest') so callers can inspect them before persisting.
    """

    fm = {"chapter_id": chapter_id, **(frontmatter or {})}
    _validate(fm)
    if not isinstance(body, str) or not body.strip():
        raise ValueError("body must be a non-empty string")

    threads = threads or []
    ts_str = ts or _timestamp()
    label = _safe_segment(version_label or ts_str)

    manifest = {
        "chapter_id": chapter_id,
        "ts": ts_str,
        "version_label": label,
        "thread_count": len(threads),
    }
    chapter_meta = {
        **fm,
        "ts": ts_str,
        "version_label": label,
    }
    return {
        "manifest": manifest,
        "chapter_meta": chapter_meta,
        "chapter_md": body,
        "threads": threads,
        "_dir_name": label,
    }


def write(
    payload: Union[Dict[str, Any], Any],
    root: Union[str, Path] = ".",
) -> str:
    """Persist a chapter version snapshot.

    Args:
        payload: Either the dict returned by :func:`build`, or a 4-tuple
            ``(chapter_id, body, frontmatter, threads)``.
        root: Workspace root.

    Returns:
        Absolute path to the snapshot directory.
    """

    if isinstance(payload, dict) and "chapter_md" in payload and "chapter_meta" in payload:
        rec = payload
    else:
        # accept (chapter_id, body, frontmatter, threads[, version_label])
        try:
            chapter_id, body, frontmatter, threads = payload[:4]
            version_label = payload[4] if len(payload) > 4 else None
        except (TypeError, ValueError):
            raise TypeError(
                "chapters_versions.write expects build() output or "
                "(chapter_id, body, frontmatter, threads[, version_label]) tuple"
            )
        rec = build(
            chapter_id=chapter_id,
            body=body,
            frontmatter=frontmatter,
            threads=threads,
            version_label=version_label,
        )

    chapter_id = rec["chapter_meta"]["chapter_id"]
    target_root = Path(root).resolve() / ROOT_DIRNAME / VERSIONS_DIRNAME / chapter_id / rec["_dir_name"]
    target_root.mkdir(parents=True, exist_ok=True)

    atomic_write_text(target_root / "chapter.md", rec["chapter_md"])
    atomic_write_text(
        target_root / "chapter.meta.json",
        json.dumps(rec["chapter_meta"], ensure_ascii=False, indent=2),
    )
    atomic_write_text(
        target_root / "threads.json",
        json.dumps(rec["threads"], ensure_ascii=False, indent=2),
    )
    atomic_write_text(
        target_root / "manifest.json",
        json.dumps(rec["manifest"], ensure_ascii=False, indent=2),
    )
    return str(target_root)


__all__ = ["write", "build", "ROOT_DIRNAME", "VERSIONS_DIRNAME"]
