"""Per-tenant analytics layer for V2.6 task 2 (subagent U).

This package wires a plan-tiered dashboard story onto the existing
tenancy (V2.4) + observability (V2.2) + quota (V2.1) primitives.

Modules
-------

* :mod:`web_monolith.analytics.tiers`
  Plan-level feature catalogue (``PlanTier`` enum + ``PlanFeatures``
  pydantic + :func:`get_plan_features`).  Used by the dashboard API
  to decide which panels + data sources a tenant is allowed to see.

* :mod:`web_monolith.analytics.usage_collector`
  Daily rollup of per-tenant usage (LLM calls, storage bytes,
  chapter count, published runs).  Persists to a per-tenant SQLite
  file so the dashboard can render historical usage even when the
  Prometheus / process counters have rolled over.

* :mod:`web_monolith.analytics.slo_history`
  Per-tenant SLO history with Prometheus HTTP API as the primary
  source + a local SQLite snapshot as a fallback when the
  Prometheus endpoint is unreachable.  Retention is 90 days for
  the ENTERPRISE plan and configurable per plan tier.

Cross-tenant guard rails
------------------------
Every analytics query routes through ``request.state.tenant_id``
(V2.4 :class:`TenantMiddleware`) — never returns cross-tenant data.
The Prometheus query helper enforces a ``{tenant="<id>"}`` label
filter at the wire level so a misconfigured caller cannot bypass it.
"""
from __future__ import annotations

from .tiers import (
    PlanFeatures,
    PlanTier,
    get_plan_features,
    plan_to_dict,
    is_unlimited,
    PLAN_DEFAULTS,
)
from .usage_collector import Usage, UsageCollector
from .slo_history import (
    SLOHistoryQuery,
    SLOHistoryStore,
    TimeSeriesPoint,
    build_default_history_store,
    history_retention_days,
)

__all__ = [
    # tiers
    "PlanTier",
    "PlanFeatures",
    "get_plan_features",
    "plan_to_dict",
    "is_unlimited",
    "PLAN_DEFAULTS",
    # usage_collector
    "Usage",
    "UsageCollector",
    # slo_history
    "SLOHistoryQuery",
    "SLOHistoryStore",
    "TimeSeriesPoint",
    "build_default_history_store",
    "history_retention_days",
]
