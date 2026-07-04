"""pre-write default callback.

Fires before L4 Writer starts drafting. Default behavior:

  1. Verify bible snapshot exists and is non-empty.
  2. Verify active_foreshadows is a list (may be empty).
  3. Inject lorebook entries into ctx['extra_prompt'] for the Writer.
  4. Return ``{"ok": bool, "foreshadow_count": int, "lorebook_count": int}``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from .registry import register_default, add_default_rehydrator


def default_callback(ctx: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {"warnings": []}

    bible = ctx.get("bible_snapshot_path")
    if bible:
        bp = Path(bible)
        if not bp.exists() or bp.stat().st_size == 0:
            out["warnings"].append(f"bible snapshot missing or empty: {bible}")

    foreshadows = ctx.get("active_foreshadows")
    if foreshadows is not None and not isinstance(foreshadows, list):
        out["warnings"].append("active_foreshadows must be a list")
        foreshadows = []

    lorebook = ctx.get("lorebook") or []
    if not isinstance(lorebook, list):
        out["warnings"].append("lorebook must be a list")
        lorebook = []

    out["ok"] = not out["warnings"]
    out["foreshadow_count"] = len(foreshadows) if isinstance(foreshadows, list) else 0
    out["lorebook_count"] = len(lorebook)

    if lorebook:
        ctx["extra_prompt"] = (ctx.get("extra_prompt") or "") + _inject_lorebook(lorebook)
        out["injected"] = True
    return out


def _inject_lorebook(lorebook_entries: list) -> str:
    parts = ["\n\n[Auto-injected lorebook]\n"]
    for entry in lorebook_entries:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name") or entry.get("id") or "<unnamed>"
        body = entry.get("body") or entry.get("text") or ""
        parts.append(f"- {name}: {body}\n")
    return "".join(parts)


register_default("pre-write", default_callback)


def _register() -> None:
    register_default("pre-write", default_callback)


add_default_rehydrator(_register)


def register_extra(callback) -> callable:
    from .registry import register

    return register("pre-write", callback)


__all__ = ["default_callback", "register_extra"]
