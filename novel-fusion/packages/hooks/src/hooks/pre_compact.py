"""pre-compact default callback.

Fires before context compaction. Default behavior:

  1. Read ``ctx['cost_usd_so_far']`` (caller-supplied).
  2. Read soft cap from ``ctx['cost_soft_cap']`` (or default 5.0).
  3. If ``cost_usd_so_far >= cost_soft_cap``, snapshot the current
     chapter body to ``chapters/.versions/<chapter_id>/`` and return
     a ``{"should_compact": True, "snapshot": "..."}`` envelope.
  4. Otherwise return ``{"should_compact": False}``.
"""

from __future__ import annotations

from typing import Any, Dict

from .registry import register_default, add_default_rehydrator


_DEFAULT_SOFT_CAP = 5.0


def default_callback(ctx: Dict[str, Any]) -> Dict[str, Any]:
    cost = float(ctx.get("cost_usd_so_far", 0.0))
    cap = float(ctx.get("cost_soft_cap", _DEFAULT_SOFT_CAP))
    chapter_id = ctx.get("chapter_id")
    chapter_body = ctx.get("chapter_body", "")
    fm = ctx.get("chapter_frontmatter", {}) or {}

    triggered = cost >= cap
    out: Dict[str, Any] = {
        "triggered": triggered,
        "cost_usd_so_far": cost,
        "cost_soft_cap": cap,
        "snapshot": None,
    }

    if not triggered:
        return out

    if not chapter_id or not chapter_body:
        out["warning"] = "soft cap reached but chapter_id/body missing; skipping snapshot"
        # Snapshot key absent in the warning path (the absence is the signal
        # that no snapshot was taken; presence with None is reserved for the
        # below-cap path where the field is meaningless but the envelope is
        # uniform).
        out.pop("snapshot", None)
        return out

    try:
        from observability import chapters_versions as _cv  # type: ignore

        snap = _cv.build(
            chapter_id=chapter_id,
            body=chapter_body,
            frontmatter=fm,
            threads=ctx.get("active_foreshadows", []) or [],
            version_label="pre_compact",
        )
        snap_path = _cv.write(snap, root=ctx.get("project_root", "."))
        out["snapshot"] = snap_path
    except Exception as exc:  # pragma: no cover - optional dep path
        out["snapshot_error"] = f"{type(exc).__name__}: {exc}"
    return out

    try:
        from observability import chapters_versions as _cv  # type: ignore

        snap = _cv.build(
            chapter_id=chapter_id,
            body=chapter_body,
            frontmatter=fm,
            threads=ctx.get("active_foreshadows", []) or [],
            version_label="pre_compact",
        )
        snap_path = _cv.write(snap, root=ctx.get("project_root", "."))
        out["snapshot"] = snap_path
    except Exception as exc:  # pragma: no cover - optional dep path
        out["snapshot_error"] = f"{type(exc).__name__}: {exc}"
    return out


register_default("pre-compact", default_callback)


def _register() -> None:
    register_default("pre-compact", default_callback)


add_default_rehydrator(_register)


def register_extra(callback) -> callable:
    from .registry import register

    return register("pre-compact", callback)


__all__ = ["default_callback", "register_extra"]
