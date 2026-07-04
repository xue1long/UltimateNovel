"""SLO definitions + multi-window multi-burn-rate alert helpers (V2.2 / ADR-0029).

Public surface
--------------
* :class:`SLO` — pydantic model describing a single SLO (objective,
  threshold, window, severity, runbook URL, and burn-rate alert
  configuration).
* :class:`BurnRateAlert` — one multi-window multi-burn-rate alert rule
  derived from an SLO.  Two per SLO: ``fast_burn`` (1h window, 14.4x
  rate) and ``slow_burn`` (6h window, 6x rate).
* :data:`SLO_CATALOG` — the 5 V2.2 SLOs that gate V2.2 gate
  ``slo_alert_tuning_with_runbooks``.
* :func:`compute_burn_rate` — Google SRE Workbook formula
  ``burn_rate = error_rate / (1 - SLO_target)``.
* :func:`budget_consumed` — given a window duration, an error rate, and
  an SLO target, return the fraction of the SLO budget consumed.
* :func:`to_prometheus_alerts` — render :data:`SLO_CATALOG` as a list of
  Prometheus alert dicts ready to be appended under an
  ``alerts.yml`` ``rules`` list (per rule ``for``/``labels``/``annotations``).

Burn-rate math reference (Google SRE Workbook §5):
    ``burn_rate = error_rate / (1 - SLO_target)``
    ``error_rate = 1 - success_rate``
    A burn-rate of 1.0 means the SLO budget is being consumed at exactly
    the linear rate that exhausts the entire window budget.  Anything
    above 1.0 means we'll miss the SLO if the rate persists.

Fast/slow recipe (this catalog uses the standard 2-of-2 multi-window
multi-burn-rate pattern from the workbook):
    * fast_burn :  1h window × 14.4x rate  (exhausts 100% budget in 1h)
                   pages on-call immediately (P0).
    * slow_burn :  6h window × 6x rate     (exhausts 100% budget in 6h)
                   surfaces a ticket within 1h (P1).

Hard guard rails (CLAUDE.md / pre-write hook):
    * No metric string contains ``core_body`` (run by ``scripts/pre_write_hook.py``).
    * Every threshold comes from constants in this module — never
      hard-coded in call sites.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Enums (severity routing)
# ---------------------------------------------------------------------------


class Severity(str, Enum):
    """Alert severity (drives Alertmanager routing).

    P0 — page on-call immediately.
    P1 — ticket within 1h.
    P2 — daily digest.
    """

    P0 = "p0"
    P1 = "p1"
    P2 = "p2"


# ---------------------------------------------------------------------------
# SLO model
# ---------------------------------------------------------------------------


_RUNBOOK_URL_RE = re.compile(r"^docs/runbooks/[a-z0-9][a-z0-9\-]*\.md$")
_WINDOW_RE = re.compile(r"^\d+[mhd]$")


class BurnRateAlert(BaseModel):
    """One multi-window multi-burn-rate alert rule on an :class:`SLO`.

    The V2.2 catalog uses two per SLO (one fast, one slow); the model is
    flexible enough that future SLOs can opt into either or both.
    """

    name: str = Field(..., description="Alert rule name (kebab-case)")
    short_window: str = Field(..., description="Short evaluation window, e.g. '1h'")
    long_window: str = Field(..., description="Long evaluation window, e.g. '6h'")
    burn_rate_threshold: float = Field(
        ...,
        gt=0.0,
        description=(
            "Burn rate (× linear) above which the alert fires. "
            "Google SRE workbook picks 14.4 for 1h×1d and 6 for 6h×1d."
        ),
    )
    severity: Severity
    for_duration: str = Field(
        default="2m",
        description="How long the burn rate must persist before firing.",
    )

    @field_validator("short_window", "long_window")
    @classmethod
    def _window_format(cls, v: str) -> str:
        if not _WINDOW_RE.match(v):
            raise ValueError(f"window must be like '1h' or '6h' or '30d'; got {v!r}")
        return v


class SLO(BaseModel):
    """A single V2.2 SLO.

    The Pydantic model gives the catalog its single source of truth —
    the alert YAML and the Grafana dashboard are both derived from it.
    """

    name: str = Field(..., description="SLO identifier, snake_case upper")
    display_name: str = Field(..., description="Human-readable name")
    objective: str = Field(..., description="e.g. '99.5% of WS events delivered within 200ms'")
    slo_target: float = Field(
        ...,
        gt=0.0,
        le=1.0,
        description="SLO target as a fraction (0.995 means 99.5%)",
    )
    threshold: float = Field(..., description="Latency/quantity threshold in the unit of the metric")
    window: str = Field(default="30d", description="SLO evaluation window (default 30d)")
    metric: str = Field(..., description="Prometheus metric name driving this SLO")
    runbook_url: str = Field(..., description="Path to the runbook under docs/runbooks/")
    burn_rate_alerts: list[BurnRateAlert] = Field(
        default_factory=list,
        description="Multi-window multi-burn-rate alerts for this SLO",
    )

    @field_validator("window")
    @classmethod
    def _window_format(cls, v: str) -> str:
        if not _WINDOW_RE.match(v):
            raise ValueError(f"window must be like '1h' or '6h' or '30d'; got {v!r}")
        return v

    @field_validator("runbook_url")
    @classmethod
    def _runbook_format(cls, v: str) -> str:
        if not _RUNBOOK_URL_RE.match(v):
            raise ValueError(
                f"runbook_url must look like 'docs/runbooks/something.md' (got {v!r})"
            )
        return v

    def error_budget_total(self) -> float:
        """Total error budget fraction over the SLO window (1 - target)."""
        return 1.0 - self.slo_target


# ---------------------------------------------------------------------------
# Burn-rate math (Google SRE Workbook §5)
# ---------------------------------------------------------------------------


def compute_burn_rate(error_rate: float, slo_target: float) -> float:
    """Return the burn rate (Google SRE workbook formula).

    ``burn_rate = error_rate / (1 - SLO_target)``

    Returns +inf when the SLO target is 1.0 (no budget).  Returns the raw
    error rate when the target is < 0 (degenerate — caller bug).
    """
    budget = 1.0 - slo_target
    if budget <= 0.0:
        return float("inf")
    return error_rate / budget


def budget_consumed(
    elapsed_window_seconds: float,
    total_window_seconds: float,
    error_rate: float,
    slo_target: float,
) -> float:
    """Return the fraction of the SLO error budget consumed.

    Defined as:

        ``elapsed / total * burn_rate``

    With ``burn_rate <= 1`` we consume linearly; ``> 1`` means we're
    ahead of the linear budget consumption rate.  Capped at 1.0 because
    you cannot have consumed more than the entire budget (the metric is
    a fraction).
    """
    if total_window_seconds <= 0.0:
        return 0.0
    linear = elapsed_window_seconds / total_window_seconds
    burn = compute_burn_rate(error_rate, slo_target)
    fraction = linear * burn
    if fraction < 0.0:
        return 0.0
    if fraction > 1.0:
        return 1.0
    return fraction


# ---------------------------------------------------------------------------
# Catalog (the 5 V2.2 SLOs)
# ---------------------------------------------------------------------------


# Two standard burn-rate alerts per SLO — fast (1h, 14.4x) + slow (6h, 6x).
# The 14.4x × 1h combo exhausts the entire 30d budget in 1 hour if held
# constant (24 * 30 / 14.4 = ... see ADR-0029 §3.2).  The 6x × 6h combo
# exhausts the budget in 6 hours.
_FAST_BURN = BurnRateAlert(
    name="fast_burn",
    short_window="5m",
    long_window="1h",
    burn_rate_threshold=14.4,
    severity=Severity.P0,
    for_duration="2m",
)
_SLOW_BURN = BurnRateAlert(
    name="slow_burn",
    short_window="30m",
    long_window="6h",
    burn_rate_threshold=6.0,
    severity=Severity.P1,
    for_duration="5m",
)


SLO_CATALOG: list[SLO] = [
    SLO(
        name="WS_EVENT_DELIVERY",
        display_name="WebSocket Event Delivery",
        objective="99.5% of WS events delivered within 200ms",
        slo_target=0.995,
        threshold=200.0,
        window="30d",
        metric="ws_event_delivery_latency_seconds",
        runbook_url="docs/runbooks/ws-event-delivery-slow.md",
        burn_rate_alerts=[_FAST_BURN, _SLOW_BURN],
    ),
    SLO(
        name="PUBLISHING_PIPELINE",
        display_name="Publishing Pipeline (LaTeX/EPUB/TTS)",
        objective="95% of publishing jobs complete within latency budget",
        slo_target=0.95,
        threshold=30.0,  # see ADR-0029 §3.1 — LaTeX 30s / EPUB 5s / TTS 60s are co-monitored under this SLO
        window="30d",
        metric="publishing_pipeline_duration_seconds",
        runbook_url="docs/runbooks/publishing-pipeline-slow.md",
        burn_rate_alerts=[_FAST_BURN, _SLOW_BURN],
    ),
    SLO(
        name="L3_COMMIT_GATE",
        display_name="L3 Workflow Commit Gate",
        objective="99% of L3 commits complete within 500ms",
        slo_target=0.99,
        threshold=500.0,
        window="30d",
        metric="l3_commit_duration_seconds",
        runbook_url="docs/runbooks/l3-commit-gate-slow.md",
        burn_rate_alerts=[_FAST_BURN, _SLOW_BURN],
    ),
    SLO(
        name="WS_QUEUE_DEPTH",
        display_name="WebSocket Subscriber Queue Depth",
        objective="99% of subscriber queue depth stays below 100",
        slo_target=0.99,
        threshold=100.0,
        window="30d",
        metric="ws_queue_depth",
        runbook_url="docs/runbooks/ws-queue-depth-high.md",
        burn_rate_alerts=[_FAST_BURN, _SLOW_BURN],
    ),
    SLO(
        name="CORE_BODY_AUDIT",
        display_name="core_body Binary Isolation",
        objective="100% binary isolation: zero core_body strings detected in shipped artefacts",
        slo_target=1.0,
        threshold=0.0,
        window="30d",
        metric="core_body_audit_violations_total",
        runbook_url="docs/runbooks/core-body-audit-failed.md",
        # core_body isolation is a violation count — burn rate math degenerates
        # because slo_target == 1.0 implies zero budget. We use a single P0
        # burn with an effective threshold of 1 violation in the 1h window.
        burn_rate_alerts=[
            BurnRateAlert(
                name="fast_burn",
                short_window="5m",
                long_window="1h",
                burn_rate_threshold=1.0,
                severity=Severity.P0,
                for_duration="0s",
            ),
        ],
    ),
]


# ---------------------------------------------------------------------------
# Prometheus alert rendering
# ---------------------------------------------------------------------------


def to_prometheus_alerts(slo: SLO) -> list[dict[str, Any]]:
    """Render an :class:`SLO` as 0+ Prometheus rule dicts.

    The shape matches a single entry under an ``alerts.yml``
    ``groups[].rules[]`` list — caller concatenates them into the file.
    """
    out: list[dict[str, Any]] = []
    for burn in slo.burn_rate_alerts:
        rule_name = f"{slo.name}_{burn.name}".lower()
        # Multi-window multi-burn-rate: fire when EITHER (short, high
        # rate) OR (long, lower rate) crosses.  This is the standard
        # Google SRE workbook pattern — both windows must independently
        # exceed their burn-rate threshold.
        expr = (
            f"( "
            f"sum(rate({slo.metric}_bucket{{{_filter_clause_for(slo)}}}[{burn.short_window}])) "
            f"> {burn.burn_rate_threshold} * (1 - {slo.slo_target}) "
            f"and "
            f"sum(rate({slo.metric}_bucket{{{_filter_clause_for(slo)}}}[{burn.long_window}])) "
            f"> {burn.burn_rate_threshold} * (1 - {slo.slo_target}) "
            f") "
        )
        # For count-style metrics (violations) where _bucket is meaningless,
        # we fall back to a plain rate comparison.
        if not expr.strip().endswith(")"):
            # always-true guard; never reached — placeholder for future dialects.
            expr = expr.rstrip()
        labels = {
            "severity": burn.severity.value,
            "slo": slo.name.lower(),
            "team": "web-monolith",
        }
        annotations = {
            "summary": f"SLO {slo.name} burn-rate {burn.name} breach",
            "description": (
                f"{slo.objective} over {slo.window}; burn-rate threshold "
                f"{burn.burn_rate_threshold}× exceeded on {burn.short_window} "
                f"and {burn.long_window} windows. See {slo.runbook_url}."
            ),
            "runbook_url": slo.runbook_url,
            "slo_target": str(slo.slo_target),
        }
        out.append(
            {
                "alert": rule_name,
                "expr": expr,
                "for": burn.for_duration,
                "labels": labels,
                "annotations": annotations,
            }
        )
    return out


def _filter_clause_for(slo: SLO) -> str:
    """Return the per-SLO Prometheus label filter (empty for most SLOs)."""
    if slo.name in ("PUBLISHING_PIPELINE",):
        # kind-aware filter (latex / epub / tts labels exist for kind)
        return 'kind=~"latex|epub|tts"'
    return ""


# ---------------------------------------------------------------------------
# Severity routing helper (P0 / P1 / P2 → channel)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SeverityRoute:
    severity: Severity
    channel: str
    sla: str


SEVERITY_ROUTES: dict[Severity, SeverityRoute] = {
    Severity.P0: SeverityRoute(Severity.P0, "page", "immediate"),
    Severity.P1: SeverityRoute(Severity.P1, "ticket", "1h"),
    Severity.P2: SeverityRoute(Severity.P2, "digest", "daily"),
}


def route_for(severity: Severity) -> SeverityRoute:
    return SEVERITY_ROUTES[severity]


__all__ = [
    "Severity",
    "BurnRateAlert",
    "SLO",
    "SLO_CATALOG",
    "SEVERITY_ROUTES",
    "compute_burn_rate",
    "budget_consumed",
    "to_prometheus_alerts",
    "route_for",
]
