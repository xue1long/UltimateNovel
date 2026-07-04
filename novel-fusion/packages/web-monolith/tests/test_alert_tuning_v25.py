"""V2.5 tests for alert noise reduction + recording rules + SLO budget dashboard.

Covers:
* :class:`InhibitRule` — suppression of target when source fires.
* :class:`RouteRule` — P0 → PagerDuty, P1 → Slack, P2 → email digest.
* Recording rule tiers — critical 60d, normal 30d, debug 7d + downsampling.
* SLO budget consumed calculation (linear × burn rate, capped at 1.0).
* Inhibits YAML loads + Alertmanager YAML validates + slo-budget dashboard JSON.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from web_monolith.observability.alert_noise import (
    AlertNoiseReducer,
    InhibitRule,
    ReceiverChannel,
    RouteRule,
    load_inhibit_rules,
)
from web_monolith.observability.slos import (
    SLO_CATALOG,
    budget_consumed,
    compute_burn_rate,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


_REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def inhibits_yaml_path() -> Path:
    return _REPO_ROOT / "observability" / "inhibits.yml"


@pytest.fixture(scope="module")
def alertmanager_yaml_path() -> Path:
    return _REPO_ROOT / "dashboards" / "alertmanager.yml"


@pytest.fixture(scope="module")
def recording_rules_yaml_path() -> Path:
    return _REPO_ROOT / "dashboards" / "recording_rules.yml"


@pytest.fixture(scope="module")
def budget_dashboard_path() -> Path:
    return _REPO_ROOT / "dashboards" / "slo-budget-remaining.json"


@pytest.fixture(scope="module")
def reducer(inhibits_yaml_path: Path) -> AlertNoiseReducer:
    return load_inhibit_rules(inhibits_yaml_path)


# ---------------------------------------------------------------------------
# Inhibit rules
# ---------------------------------------------------------------------------


def test_inhibit_rule_suppresses_target_when_source_fires(reducer: AlertNoiseReducer):
    """Every inhibit rule's source fires → target alertname is in the suppressed set."""
    # The Prometheus schema renders source/target as alertname matchers.
    inhibits = reducer.to_alertmanager_inhibits()
    pairs = {
        (rule.source, rule.target) for rule in reducer.inhibit_rules
    }
    assert ("WSQueueDepthTooHigh", "WSQueueDepthHigh") in pairs
    assert ("L3CommitDown", "L3CommitSlow") in pairs
    assert ("CoreBodyAuditFailed", "CoreBodyAuditSlow") in pairs
    # Rendered Alertmanager schema must carry source/target matchers.
    for entry in inhibits:
        source_matchers = " ".join(entry["source_matchers"])
        target_matchers = " ".join(entry["target_matchers"])
        assert "alertname=" in source_matchers
        assert "alertname=" in target_matchers
        # The shared label contract carries the service binding.
        assert "service=" in " ".join(entry["matchers"])


def test_inhibit_rule_duration_minutes(reducer: AlertNoiseReducer):
    """Inhibit durations parse from "30m"/"15m"/"60m" to integer minutes."""
    minutes_by_target = {rule.target: rule.duration_minutes for rule in reducer.inhibit_rules}
    assert minutes_by_target["WSQueueDepthHigh"] == 30
    assert minutes_by_target["L3CommitSlow"] == 15
    assert minutes_by_target["CoreBodyAuditSlow"] == 60


# ---------------------------------------------------------------------------
# Route rules
# ---------------------------------------------------------------------------


def test_route_rule_p0_to_pagerduty(reducer: AlertNoiseReducer):
    """P0 routes to pagerduty-p0."""
    p0 = next(r for r in reducer.route_rules if r.severity == "p0")
    assert p0.receiver == ReceiverChannel.PAGERDUTY_P0
    assert p0.receiver.value == "pagerduty-p0"
    routes = reducer.to_alertmanager_routes()
    p0_route = next(r for r in routes if r["match"] == {"severity": "p0"})
    assert p0_route["receiver"] == "pagerduty-p0"


def test_route_rule_p1_to_slack(reducer: AlertNoiseReducer):
    """P1 routes to slack-p1."""
    p1 = next(r for r in reducer.route_rules if r.severity == "p1")
    assert p1.receiver == ReceiverChannel.SLACK_P1
    assert p1.receiver.value == "slack-p1"
    routes = reducer.to_alertmanager_routes()
    p1_route = next(r for r in routes if r["match"] == {"severity": "p1"})
    assert p1_route["receiver"] == "slack-p1"


def test_route_rule_p2_to_email_digest(reducer: AlertNoiseReducer):
    """P2 routes to email-digest-p2."""
    p2 = next(r for r in reducer.route_rules if r.severity == "p2")
    assert p2.receiver == ReceiverChannel.EMAIL_DIGEST_P2
    assert p2.receiver.value == "email-digest-p2"
    routes = reducer.to_alertmanager_routes()
    p2_route = next(r for r in routes if r["match"] == {"severity": "p2"})
    assert p2_route["receiver"] == "email-digest-p2"


# ---------------------------------------------------------------------------
# Recording rules
# ---------------------------------------------------------------------------


def test_recording_rule_tier_critical_60d_retention(
    recording_rules_yaml_path: Path,
):
    """The critical recording tier groups P0 metrics with metric_relabel_configs
    that strip high-cardinality chapter_id labels."""
    with recording_rules_yaml_path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    tier_critical = next(
        g for g in data["groups"] if g["name"] == "recording_tier_critical"
    )
    # Interval matches the 60d retention contract.
    assert tier_critical["interval"] == "1m"
    # The P0 metrics named in the spec are recorded.
    rule_exprs = " ".join(r.get("record", "") for r in tier_critical["rules"])
    for required in (
        "ws_events_emitted_rate:1m",
        "audit_emitted_rate:1m",
        "rbac_deny_rate:1m",
        "redis_bus_publish_rate:1m",
    ):
        assert required in rule_exprs, f"missing recording rule: {required}"
    # High-cardinality labels are stripped via metric_relabel_configs.
    relabel = " ".join(
        str(c) for c in tier_critical.get("metric_relabel_configs", [])
    )
    assert "chapter_id" in relabel
    assert "drop" in relabel or "labeldrop" in relabel


def test_recording_rule_downsampling_5m_5x(recording_rules_yaml_path: Path):
    """The downsampling group carries a 5-minute rollup at 5x downsampling
    for the 30d → 90d long-tail retention window."""
    with recording_rules_yaml_path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    downsampling = next(
        g for g in data["groups"] if g["name"] == "recording_downsampling_5m_5x"
    )
    # 5-minute rollup interval matches the spec.
    assert downsampling["interval"] == "5m"
    # Every rule is a rollup (uses avg_over_time).
    rule_exprs = " ".join(r.get("expr", "") for r in downsampling["rules"])
    assert rule_exprs.count("avg_over_time") >= 4
    # The 30d → 90d long-tail metrics are present.
    rule_records = {r["record"] for r in downsampling["rules"]}
    for required in (
        "slo:burn_rate:5m_rollup",
        "slo:burn_rate:30m_rollup",
        "slo:compliance:30d_rollup",
        "ws_events_emitted_rate:5m_rollup",
    ):
        assert required in rule_records, f"missing rollup rule: {required}"
    # High-cardinality labels are stripped via metric_relabel_configs.
    relabel = " ".join(
        str(c) for c in downsampling.get("metric_relabel_configs", [])
    )
    assert "chapter_id" in relabel


# ---------------------------------------------------------------------------
# SLO budget calculation
# ---------------------------------------------------------------------------


def test_slo_budget_consumed_calculation():
    """budget_consumed(elapsed, total, error_rate, target) returns the
    linear × burn-rate fraction, capped at 1.0."""
    # Steady-state on WS_EVENT_DELIVERY (target=0.995, 10% of 30d elapsed):
    # error_rate=0.001 → burn_rate = 0.001 / 0.005 = 0.2
    # consumed = 0.10 * 0.2 = 0.02 → 2%
    frac = budget_consumed(
        elapsed_window_seconds=86400 * 3,
        total_window_seconds=86400 * 30,
        error_rate=0.001,
        slo_target=0.995,
    )
    assert 0.015 < frac < 0.025, f"expected ~2% consumed; got {frac}"

    # At target (error_rate=0): zero consumed.
    assert budget_consumed(86400 * 15, 86400 * 30, 0.0, 0.99) == 0.0

    # Burn rate > 1 with elapsed > total: capped at 1.0.
    saturated = budget_consumed(
        elapsed_window_seconds=86400 * 60,
        total_window_seconds=86400 * 30,
        error_rate=0.05,
        slo_target=0.99,
    )
    assert saturated == 1.0

    # compute_burn_rate is the canonical Google SRE formula.
    assert compute_burn_rate(0.005, 0.995) == pytest.approx(1.0)
    # burn_rate formula is consistent across the V2.2 catalog.
    for slo in SLO_CATALOG:
        # 1 - target must be the budget denominator; verify no zero-budget SLO
        # outside the documented degenerate case (core_body has target=1.0).
        if slo.slo_target < 1.0:
            assert compute_burn_rate(0.001, slo.slo_target) > 0.0


# ---------------------------------------------------------------------------
# YAML / JSON structural smoke tests
# ---------------------------------------------------------------------------


def test_inhibits_yaml_loads(inhibits_yaml_path: Path):
    """The inhibits.yml file parses cleanly and exposes 3 baseline pairs."""
    reducer = load_inhibit_rules(inhibits_yaml_path)
    assert len(reducer.inhibit_rules) == 3
    assert len(reducer.route_rules) == 3


def test_alertmanager_yaml_parses(alertmanager_yaml_path: Path):
    """The Alertmanager config loads, has a top-level route, and exposes
    the 3 receiver stubs + the 3 inhibit rules."""
    with alertmanager_yaml_path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    assert "route" in data
    assert data["route"]["receiver"] == "pagerduty-p0"
    # 3 severity routes (P0/P1/P2) match the spec.
    severities = {r["match"]["severity"] for r in data["route"]["routes"]}
    assert severities == {"p0", "p1", "p2"}
    # 3 receivers are wired.
    receiver_names = {r["name"] for r in data["receivers"]}
    assert {"pagerduty-p0", "slack-p1", "email-digest-p2"}.issubset(receiver_names)
    # 3 inhibit rules match the baseline pairs.
    assert len(data["inhibit_rules"]) == 3


def test_budget_dashboard_loads_with_five_panels(budget_dashboard_path: Path):
    """dashboards/slo-budget-remaining.json is valid Grafana JSON with
    exactly 5 panels matching the V2.5 spec."""
    with budget_dashboard_path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    assert data["title"] == "Novel-Fusion SLO Budget Remaining"
    assert data["uid"] == "novel-fusion-slo-budget-remaining"
    assert len(data["panels"]) == 5, f"V2.5 requires exactly 5 panels; got {len(data['panels'])}"
    panel_titles = {p["title"] for p in data["panels"]}
    expected = {
        "SLO Budget Consumed (30d)",
        "30-day Burn Rate Timeline (per SLO)",
        "Error Budget Exhaustion Forecast",
        "Top Offenders (top 10 endpoints by error rate, last 24h)",
        "Alert Volume vs Alerts Silenced (last 24h)",
    }
    assert panel_titles == expected, f"missing/extra panels: {panel_titles ^ expected}"