"""Threshold loader for memory_pkg — reads ``.claude/rules.json``.

This module factors the rules.json loader pattern that already lives in
``llm_adapter.cost`` so the L2 memory layer can read its own thresholds
(notably ``evolution_factory.novel_fusion.pain.failure_rate_threshold``)
without coupling to llm-adapter.

Resolution order for rules.json (first existing file wins):

    1. ``$NOVEL_FUSION_RULES_JSON`` env var (escape hatch for tests / CI).
    2. ``<cwd>/.claude/rules.json``
    3. ``<parent-repo>/.claude/rules.json`` (skill-evolution-studio root)

If no rules.json is found, every ``load_threshold`` call returns its
``default`` argument — the package keeps working out-of-the-box.
"""
from __future__ import annotations

import json
import os
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# rules.json loader (mirrors llm_adapter.cost._load_rules)
# ---------------------------------------------------------------------------

_RULES_CANDIDATES = (
    Path(os.environ.get("NOVEL_FUSION_RULES_JSON", ""))
    if os.environ.get("NOVEL_FUSION_RULES_JSON")
    else None,
    Path.cwd() / ".claude" / "rules.json",
    Path(__file__).resolve().parents[5] / ".claude" / "rules.json",
    Path(__file__).resolve().parents[4] / ".claude" / "rules.json",
    Path(__file__).resolve().parents[3] / ".claude" / "rules.json",
)

_rules_lock = threading.Lock()
_rules_cache: dict | None = None


def _find_rules_path() -> Path | None:
    for p in _RULES_CANDIDATES:
        if p is None:
            continue
        if p.is_file():
            return p
    return None


def _load_rules() -> dict:
    """Load and cache ``.claude/rules.json``. Never raises — returns ``{}`` on miss."""
    global _rules_cache
    with _rules_lock:
        if _rules_cache is not None:
            return _rules_cache
        path = _find_rules_path()
        if path is None:
            _rules_cache = {}
            return _rules_cache
        try:
            with path.open("r", encoding="utf-8") as f:
                _rules_cache = json.load(f)
        except (OSError, json.JSONDecodeError):
            _rules_cache = {}
        return _rules_cache


def reset_cache() -> None:
    """Clear the cached rules.json — exposed for tests only."""
    global _rules_cache
    with _rules_lock:
        _rules_cache = None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


@lru_cache(maxsize=64)
def load_threshold(dotted_path: str, default: Any) -> Any:
    """Read a threshold value from ``.claude/rules.json`` via a dotted path.

    Example::

        load_threshold(
            "evolution_factory.novel_fusion.pain.failure_rate_threshold",
            default=0.15,
        )

    If the path is missing or any segment does not exist, ``default`` is
    returned. Results are memoized per ``dotted_path`` to avoid repeated
    file I/O on hot paths (every pain check, etc.).
    """
    node: Any = _load_rules()
    for segment in dotted_path.split("."):
        if not isinstance(node, dict) or segment not in node:
            return default
        node = node[segment]
    return node if node is not None else default


__all__ = ["load_threshold", "reset_cache"]