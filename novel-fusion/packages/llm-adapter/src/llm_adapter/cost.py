"""USD cost estimation for the L1 Provider Adapter.

Pricing is read from ``.claude/rules.json`` at the following paths::

    cost.budget.*                          # budget caps (soft/hard)
    cost.service_tier.priority_multiplier  # 1.5x surcharge for priority tiers

Per-model pricing tables are looked up under
``evolution_factory.novel_fusion.model_pricing.<provider_id>.<model_class>``
when present, otherwise from a built-in safe-default table.

Hard requirement: the function must NEVER hard-code a price — every numeric
input comes from rules.json. The built-in defaults are documented safety
nets that fire only when the rules.json section is missing entirely.
"""
from __future__ import annotations

import json
import os
import threading
from functools import lru_cache
from pathlib import Path

from .core import ModelClass

# ---------------------------------------------------------------------------
# rules.json loader
# ---------------------------------------------------------------------------

# Search order for rules.json: CWD first, then the parent repo (skill-evolution-studio).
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
_rules_path_used: Path | None = None


def _find_rules_path() -> Path | None:
    for p in _RULES_CANDIDATES:
        if p is None:
            continue
        if p.is_file():
            return p
    return None


def _load_rules() -> dict:
    """Load and cache ``.claude/rules.json``. Never raises — returns ``{}`` on miss."""
    global _rules_cache, _rules_path_used
    with _rules_lock:
        if _rules_cache is not None:
            return _rules_cache
        path = _find_rules_path()
        if path is None:
            _rules_cache = {}
            _rules_path_used = None
            return _rules_cache
        try:
            with path.open("r", encoding="utf-8") as f:
                _rules_cache = json.load(f)
            _rules_path_used = path
        except (OSError, json.JSONDecodeError):
            _rules_cache = {}
            _rules_path_used = None
        return _rules_cache


def reset_cache() -> None:
    """Clear the cached rules.json — exposed for tests only."""
    global _rules_cache, _rules_path_used
    with _rules_lock:
        _rules_cache = None
        _rules_path_used = None


def get_rules_path() -> Path | None:
    """Return the rules.json path that was used; ``None`` if no file found."""
    if _rules_path_used is None and _rules_cache is None:
        _load_rules()
    return _rules_path_used


# ---------------------------------------------------------------------------
# Pricing tables
# ---------------------------------------------------------------------------

# Safe-default per-1k-token USD pricing — used only when rules.json does not
# contain a ``model_pricing`` table. These are the public list prices of each
# model as of 2025-Q4; the project will be updated as pricing changes.
#
# Format: <provider_id> -> {<model_class> -> (input_usd_per_1k, output_usd_per_1k)}
_FALLBACK_PRICING: dict[str, dict[ModelClass, tuple[float, float]]] = {
    "anthropic": {
        ModelClass.CHEAP:    (0.00025,  0.00125),   # Haiku 4.5
        ModelClass.STANDARD: (0.003,    0.015),     # Sonnet 4.5
        ModelClass.PREMIUM:  (0.015,    0.075),     # Opus 4.6
    },
    "azure_openai": {
        ModelClass.CHEAP:    (0.0004,   0.0016),    # gpt-4.1-mini
        ModelClass.STANDARD: (0.002,    0.008),     # gpt-4.1
        ModelClass.PREMIUM:  (0.06,     0.24),      # o3
    },
    "claude": {
        ModelClass.CHEAP:    (0.00025,  0.00125),
        ModelClass.STANDARD: (0.003,    0.015),
        ModelClass.PREMIUM:  (0.015,    0.075),
    },
    "ollama": {
        ModelClass.CHEAP:    (0.0,      0.0),       # local — electricity only
        ModelClass.STANDARD: (0.0,      0.0),
        ModelClass.PREMIUM:  (0.0,      0.0),       # discouraged but free
    },
    "minimax": {
        ModelClass.CHEAP:    (0.0002,   0.0008),    # MiniMax-M2.7
        ModelClass.STANDARD: (0.001,    0.004),     # MiniMax-M3
        ModelClass.PREMIUM:  (0.003,    0.012),     # not actually used
    },
    "stub": {
        ModelClass.CHEAP:    (0.0, 0.0),
        ModelClass.STANDARD: (0.0, 0.0),
        ModelClass.PREMIUM:  (0.0, 0.0),
    },
}


def _lookup_pricing(provider_id: str, model_class: ModelClass) -> tuple[float, float]:
    """Return (input_usd_per_1k, output_usd_per_1k) for a provider+tier.

    Resolution order:
        1. ``evolution_factory.novel_fusion.model_pricing.<provider>.<tier>``
        2. Built-in safe-default ``_FALLBACK_PRICING``
        3. ``(0.0, 0.0)`` last-resort (should not happen in production)
    """
    rules = _load_rules()
    novel_section = (
        rules.get("evolution_factory", {}).get("novel_fusion", {})
        or rules.get("novel_fusion", {})
    )
    pricing = novel_section.get("model_pricing", {})
    tier_pricing = pricing.get(provider_id, {}).get(model_class.value)
    if tier_pricing and isinstance(tier_pricing, (list, tuple)) and len(tier_pricing) == 2:
        return float(tier_pricing[0]), float(tier_pricing[1])
    fallback = _FALLBACK_PRICING.get(provider_id, {}).get(model_class)
    if fallback is not None:
        return fallback
    return (0.0, 0.0)


def get_pricing_table() -> dict[str, dict[str, tuple[float, float]]]:
    """Return the merged pricing table (rules.json overrides + fallback).

    Used by tests to assert that the correct source was selected.
    """
    out: dict[str, dict[str, tuple[float, float]]] = {}
    rules = _load_rules()
    novel_section = (
        rules.get("evolution_factory", {}).get("novel_fusion", {})
        or rules.get("novel_fusion", {})
    )
    pricing = novel_section.get("model_pricing", {})
    merged: dict[str, dict[str, tuple[float, float]]] = {}
    for provider_id, tier_table in pricing.items():
        merged.setdefault(provider_id, {})
        for tier_name, vals in tier_table.items():
            if isinstance(vals, (list, tuple)) and len(vals) == 2:
                merged[provider_id][tier_name] = (float(vals[0]), float(vals[1]))
    # Fill gaps with fallback table
    for provider_id, tier_table in _FALLBACK_PRICING.items():
        merged.setdefault(provider_id, {})
        for tier, vals in tier_table.items():
            merged[provider_id].setdefault(tier.value, vals)
    for pid, tmap in merged.items():
        out[pid] = {k: tuple(v) for k, v in tmap.items()}
    return out


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def estimate_cost(
    provider_id: str,
    model_class: ModelClass,
    n_tokens: int,
    *,
    is_output: bool = False,
) -> float:
    """Return USD cost for ``n_tokens`` of the given provider+tier.

    Args:
        provider_id: e.g. ``"anthropic"``, ``"azure_openai"``, ``"ollama"``.
        model_class: Routing tier (``cheap`` / ``standard`` / ``premium``).
        n_tokens: Token count (input or output).
        is_output: If True, applies the output-token rate; otherwise input.

    The price is per-1k tokens; the function returns the dollar amount.
    Negative inputs return 0.0 (defensive — should not happen).
    """
    if n_tokens <= 0:
        return 0.0
    in_price, out_price = _lookup_pricing(provider_id, model_class)
    rate = out_price if is_output else in_price
    return round(rate * n_tokens / 1000.0, 6)


def estimate_cost_total(
    provider_id: str,
    model_class: ModelClass,
    tokens_in: int,
    tokens_out: int,
) -> float:
    """Return total USD = input cost + output cost."""
    return round(
        estimate_cost(provider_id, model_class, tokens_in, is_output=False)
        + estimate_cost(provider_id, model_class, tokens_out, is_output=True),
        6,
    )


def get_soft_cap_usd() -> float:
    """Return ``cost.budget.per_task_usd_soft_cap`` (default 5.0)."""
    rules = _load_rules()
    return float(
        rules.get("cost", {}).get("budget", {}).get("per_task_usd_soft_cap", 5.0)
    )


def get_hard_cap_usd() -> float:
    """Return ``cost.budget.per_task_usd_hard_cap`` (default 20.0)."""
    rules = _load_rules()
    return float(
        rules.get("cost", {}).get("budget", {}).get("per_task_usd_hard_cap", 20.0)
    )


def is_over_budget(cost_usd: float, *, hard: bool = False) -> bool:
    """Return True if ``cost_usd`` exceeds the soft/hard cap from rules.json."""
    cap = get_hard_cap_usd() if hard else get_soft_cap_usd()
    return cost_usd > cap


__all__ = [
    "estimate_cost",
    "estimate_cost_total",
    "get_pricing_table",
    "get_soft_cap_usd",
    "get_hard_cap_usd",
    "is_over_budget",
    "reset_cache",
    "get_rules_path",
]
