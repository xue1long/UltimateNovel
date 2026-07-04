"""Observability primitives for the L7 web monolith (V1.9 / ADR-0026).

Public surface
--------------
* :class:`MetricsRegistry` — singleton wrapper around
  :class:`prometheus_client.CollectorRegistry`.  All counters, gauges, and
  histograms live on this registry so a single ``/metrics`` scrape target
  exposes the full V1.8/V1.9 publishing + WS picture.

The module is **opt-in**: every counter/histogram accessor short-circuits
when ``METRICS_ENABLED`` is unset / falsy.  This keeps the dev/CI surface
clean (no metric spam in unit-test logs) while production deployments
flip the env var on and immediately surface metrics on ``/metrics``.

Hard guard rails (V1.9 mandate, see CLAUDE.md Hard environment rules):
  * ``prometheus_client`` import is wrapped so a missing optional dep
    degrades gracefully (every accessor returns a no-op stand-in).
  * Histograms use the exact buckets the V1.8 latency budget specifies.
  * No metric string contains ``core_body`` (pre-write hook check).
"""
from __future__ import annotations

from .metrics import (
    MetricsRegistry,
    check_metrics_token,
    get_metrics_registry,
    is_metrics_enabled,
    metrics_token_configured,
    record_commit_duration,
    record_cover_cache_hit,
    record_cover_fetcher_call,
    record_delivery_latency,
    record_l2_persistence,
    record_publishing_duration,
    record_publishing_event,
    record_quality_verdict,
    record_redis_publish,
    record_redis_subscribe,
    record_ws_delivery,
    record_ws_emit,
    render_metrics_text,
    set_queue_depth,
)
from .slos import (
    SEVERITY_ROUTES,
    SLO,
    SLO_CATALOG,
    BurnRateAlert,
    Severity,
    SeverityRoute,
    budget_consumed,
    compute_burn_rate,
    route_for,
    to_prometheus_alerts,
)

__all__ = [
    "MetricsRegistry",
    "check_metrics_token",
    "get_metrics_registry",
    "is_metrics_enabled",
    "metrics_token_configured",
    "record_commit_duration",
    "record_cover_cache_hit",
    "record_cover_fetcher_call",
    "record_delivery_latency",
    "record_l2_persistence",
    "record_publishing_duration",
    "record_publishing_event",
    "record_quality_verdict",
    "record_redis_publish",
    "record_redis_subscribe",
    "record_ws_delivery",
    "record_ws_emit",
    "render_metrics_text",
    "set_queue_depth",
]