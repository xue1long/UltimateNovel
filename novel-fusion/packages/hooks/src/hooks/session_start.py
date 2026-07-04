"""session-start default callback.

Fires when L3 state-machine enters ``init``. Default behavior:

  1. Load ``<root>/state.json`` if present (state carry-over).
  2. Load ``<root>/foreshadows.json`` and count active threads.
  3. Emit a ``progress.log`` line via the observability layer (optional).

The callback returns a dict describing what it observed; orchestrators
inspect this dict to decide whether to fast-path or rebuild context.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from .registry import register_default, add_default_rehydrator


def default_callback(ctx: Dict[str, Any]) -> Dict[str, Any]:
    """Default callback for ``session-start``.

    ``ctx`` should contain at least ``"project_root"``.
    """

    root = Path(ctx.get("project_root", ".")).resolve()
    out: Dict[str, Any] = {"loaded": [], "warnings": []}

    state_path = root / "state.json"
    state: Optional[Dict[str, Any]] = None
    if state_path.exists():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
            out["loaded"].append(str(state_path))
        except Exception as exc:
            out["warnings"].append(f"state.json unreadable: {exc}")
    out["state"] = state

    foreshadow_path = root / "foreshadows.json"
    foreshadows: list = []
    active_count = 0
    if foreshadow_path.exists():
        try:
            foreshadows = json.loads(foreshadow_path.read_text(encoding="utf-8"))
            if isinstance(foreshadows, list):
                active_count = sum(
                    1 for f in foreshadows if isinstance(f, dict) and f.get("status") in {"planted", "building"}
                )
            out["loaded"].append(str(foreshadow_path))
        except Exception as exc:
            out["warnings"].append(f"foreshadows.json unreadable: {exc}")
    out["active_foreshadows"] = active_count
    out["foreshadow_count"] = len(foreshadows) if isinstance(foreshadows, list) else 0

    # observability emission is best-effort: do not fail the callback if the
    # observability package is not installed.
    try:
        from observability import progress as _progress  # type: ignore

        rec = _progress.build(
            task_id=ctx.get("task_id", "session-start"),
            state_from="void",
            state_to="init",
            actor="hook:session-start",
            chapter_id=None,
            metadata={"active_foreshadows": active_count},
        )
        _progress.write(rec, root=root)
        out["emitted_progress_log"] = True
    except Exception as exc:  # pragma: no cover - optional dep path
        out["emitted_progress_log"] = False
        out["warnings"].append(f"progress.write skipped: {exc}")

    return out


register_default("session-start", default_callback)


def _register() -> None:
    register_default("session-start", default_callback)


add_default_rehydrator(_register)


def register_extra(callback) -> callable:
    """Public helper for callers to layer additional session-start hooks."""

    from .registry import register

    return register("session-start", callback)


__all__ = ["default_callback", "register_extra"]
