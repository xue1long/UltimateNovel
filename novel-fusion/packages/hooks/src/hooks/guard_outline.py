"""guard-outline-before-prose default callback.

Fires between L4 Architect and L4 Writer. Verifies that:

  1. ``ctx['outline_md']`` exists and contains a chapter plan
     (a heading matching ``# Chapter N: <title>``).
  2. ``ctx['pacing_json']`` exists, parses, and is non-empty.

Blocks (= ``{"block": True, "ok": False}``) when either check fails.
The L3 orchestrator is expected to honour the ``block`` flag by
skipping the Writer and downgrading to a ``human_review_packet``
(per ADR-0003 §4.1 W8 risk fallback).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from .registry import register_default, add_default_rehydrator


_CHAPTER_HEADING_RE = None


def _chapter_heading_re():
    global _CHAPTER_HEADING_RE
    import re

    if _CHAPTER_HEADING_RE is None:
        _CHAPTER_HEADING_RE = re.compile(
            r"^#{1,3}\s+Chapter\s+\d+\s*:?", re.MULTILINE | re.IGNORECASE
        )
    return _CHAPTER_HEADING_RE


def default_callback(ctx: Dict[str, Any]) -> Dict[str, Any]:
    project_root = Path(ctx.get("project_root", ".")).resolve()
    missing = []
    invalid = []

    outline_path = ctx.get("outline_md")
    if not outline_path:
        missing.append("outline_md")
        return {"ok": False, "block": True, "missing": missing, "invalid": invalid}

    op = (project_root / outline_path) if not Path(outline_path).is_absolute() else Path(outline_path)
    if not op.exists():
        missing.append(str(op))
        return {"ok": False, "block": True, "missing": missing, "invalid": invalid}

    outline_text = op.read_text(encoding="utf-8")
    if not _chapter_heading_re().search(outline_text):
        invalid.append(f"outline {op} lacks a chapter plan heading (# Chapter N: ...)")

    pacing_path = ctx.get("pacing_json")
    if not pacing_path:
        missing.append("pacing_json")
        return {"ok": False, "block": True, "missing": missing, "invalid": invalid}

    pp = (project_root / pacing_path) if not Path(pacing_path).is_absolute() else Path(pacing_path)
    if not pp.exists():
        missing.append(str(pp))
        return {"ok": False, "block": True, "missing": missing, "invalid": invalid}

    try:
        pacing = json.loads(pp.read_text(encoding="utf-8"))
    except Exception as exc:
        invalid.append(f"pacing.json parse error: {exc}")
        return {"ok": False, "block": True, "missing": missing, "invalid": invalid}

    if not isinstance(pacing, (dict, list)) or not pacing:
        invalid.append("pacing.json must be a non-empty object or array")

    ok = not missing and not invalid
    return {"ok": ok, "block": not ok, "missing": missing, "invalid": invalid}


register_default("guard-outline-before-prose", default_callback)


def _register() -> None:
    register_default("guard-outline-before-prose", default_callback)


add_default_rehydrator(_register)


def register_extra(callback) -> callable:
    from .registry import register

    return register("guard-outline-before-prose", callback)


__all__ = ["default_callback", "register_extra"]
