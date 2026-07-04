"""Plan tier feature catalogue for V2.6 task 2.

Three plan tiers map directly to the V2.4 :class:`TenantPlan` enum
(``free`` / ``pro`` / ``enterprise``) so a tenant's billing plan is
the single source of truth for both the dashboard layering and the
quota ceilings enforced by :mod:`web_monolith.auth.quotas`.

Design notes
------------

* ``PlanFeatures`` is a pydantic model so callers can serialise a
  tenant's effective feature set into a JSON response (the dashboard
  API uses this to tell the SPA which panels to render).
* The ``unlimited`` sentinel for ``max_custom_queries_per_day`` is
  modelled as ``-1`` (matching :class:`QuotaConfig` convention) so
  existing quota-consumption code can reason about it without
  special-casing.
* FREE plan MUST NOT see PRO/ENTERPRISE-only panels; this is enforced
  by :func:`get_plan_features` returning the canonical set per tier
  and by :func:`dashboard_panel_count` (which gates Prometheus panel
  rendering to ``PlanFeatures.max_dashboard_panels``).
"""
from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


# V2.4 PlanTier — re-exported as ``PlanTier`` here so the analytics
# namespace stays self-contained.  The values mirror
# :class:`web_monolith.tenancy.TenantPlan` so ``PlanTier(value) ==
# TenantPlan(value)`` is always True.
class PlanTier(str, Enum):
    """Closed taxonomy of billing plans (analytics-facing alias).

    Mirrors :class:`web_monolith.tenancy.TenantPlan`; intentionally
    duplicated here so the analytics package has no hard import on
    the tenancy package — that keeps the analytics layer testable in
    isolation.

    Values
    ------
    * ``FREE``         — 5 dashboard panels, 7d SLO history, 10
                          custom queries / day, no CSV export.
    * ``PRO``          — 10 panels, 30d history, 100 queries, CSV.
    * ``ENTERPRISE``   — 20 panels, 90d history, unlimited queries,
                          CSV, real-time event stream.
    """

    FREE = "free"
    PRO = "pro"
    ENTERPRISE = "enterprise"


# Map from analytics tier → V2.4 plan value (sync invariant kept here
# for explicitness — tests assert PlanTier.from_value matches TenantPlan).
_PLAN_VALUE_MAP: dict[PlanTier, str] = {
    PlanTier.FREE: "free",
    PlanTier.PRO: "pro",
    PlanTier.ENTERPRISE: "enterprise",
}


class PlanFeatures(BaseModel):
    """Effective plan-tier feature set for a single tenant.

    All field defaults are FREE-tier so a caller that forgets to pass
    a tier value automatically gets the most restrictive set —
    conservative is safe.
    """

    model_config = ConfigDict(extra="forbid")

    max_dashboard_panels: int = Field(
        default=5,
        ge=1,
        description="Max Grafana panels a tenant sees in their dashboard.",
    )
    max_slo_history_days: int = Field(
        default=7,
        ge=1,
        description="Days of SLO history a tenant can query / render.",
    )
    max_custom_queries_per_day: int = Field(
        default=10,
        ge=-1,
        description=(
            "Max custom Prometheus / analytics queries per day. "
            "-1 means unlimited."
        ),
    )
    export_csv: bool = Field(
        default=False,
        description="Whether the tenant can export usage / SLO data as CSV.",
    )
    real_time_stream: bool = Field(
        default=False,
        description=(
            "Whether the tenant can subscribe to the real-time event "
            "stream endpoint."
        ),
    )


# ---------------------------------------------------------------------------
# Per-tier defaults — the canonical source for what each plan includes.
# ---------------------------------------------------------------------------


_PLAN_FREE = PlanFeatures(
    max_dashboard_panels=5,
    max_slo_history_days=7,
    max_custom_queries_per_day=10,
    export_csv=False,
    real_time_stream=False,
)
_PLAN_PRO = PlanFeatures(
    max_dashboard_panels=10,
    max_slo_history_days=30,
    max_custom_queries_per_day=100,
    export_csv=True,
    real_time_stream=True,
)
_PLAN_ENTERPRISE = PlanFeatures(
    max_dashboard_panels=20,
    max_slo_history_days=90,
    max_custom_queries_per_day=-1,  # unlimited
    export_csv=True,
    real_time_stream=True,
)


PLAN_DEFAULTS: dict[PlanTier, PlanFeatures] = {
    PlanTier.FREE: _PLAN_FREE,
    PlanTier.PRO: _PLAN_PRO,
    PlanTier.ENTERPRISE: _PLAN_ENTERPRISE,
}


def get_plan_features(plan: PlanTier | str) -> PlanFeatures:
    """Return the canonical :class:`PlanFeatures` for a tier.

    Accepts either a :class:`PlanTier` enum member, its string value
    (``"free" / "pro" / "enterprise"``), or a :class:`TenantPlan`
    enum (kept duck-typed so callers don't need to import both).

    Unknown / missing tiers default to FREE so dev / QA never gets
    a free ride on a feature flag.  Tests assert the default
    behaviour explicitly in ``test_plan_tier_features_free_5_panels``.
    """
    if isinstance(plan, PlanTier):
        return PLAN_DEFAULTS[plan].model_copy()
    key = str(plan).strip().lower()
    for tier, default in PLAN_DEFAULTS.items():
        if tier.value == key:
            return default.model_copy()
    # Unknown plan → FREE (defensive default; route layer is the
    # final authority).  We return a copy so callers cannot mutate
    # the canonical defaults by accident.
    return PLAN_DEFAULTS[PlanTier.FREE].model_copy()


def is_unlimited(value: int) -> bool:
    """Return True iff a ``max_*`` quota value means unlimited.

    Mirrors the ``-1`` sentinel used by :class:`QuotaConfig`.
    """
    return value < 0


def plan_to_dict(plan: PlanTier | str) -> dict[str, Any]:
    """Serialise a tenant's plan features to a JSON-safe dict.

    ``plan`` is normalised to its string value (``"free"`` /
    ``"pro"`` / ``"enterprise"``) so the SPA receives a stable
    string rather than ``"PlanTier.ENTERPRISE"``.
    """
    features = get_plan_features(plan)
    if isinstance(plan, PlanTier):
        plan_value = plan.value
    elif isinstance(plan, str):
        plan_value = str(plan).strip().lower()
    else:
        plan_value = str(getattr(plan, "value", plan))
    return {
        "plan": plan_value,
        **features.model_dump(),
    }


def dashboard_panel_count(plan: PlanTier | str) -> int:
    """Return the max Grafana panel count a tenant is allowed to render."""
    return get_plan_features(plan).max_dashboard_panels


def slo_history_days(plan: PlanTier | str) -> int:
    """Return the SLO history retention window for a tenant."""
    return get_plan_features(plan).max_slo_history_days


__all__ = [
    "PlanTier",
    "PlanFeatures",
    "PLAN_DEFAULTS",
    "get_plan_features",
    "is_unlimited",
    "plan_to_dict",
    "dashboard_panel_count",
    "slo_history_days",
]
