"""V2.2 tests for the SLO catalog + burn-rate math.

These tests cover the single source of truth for the V2.2 SLOs
(``observability/slos.py``), the Google SRE Workbook burn-rate formula,
and the per-severity alert routing used by Alertmanager.
"""
from __future__ import annotations

from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


_REPO_ROOT = Path(__file__).resolve().parents[1]
_RUNBOOK_DIR = _REPO_ROOT.parent.parent / "docs" / "runbooks"


# ---------------------------------------------------------------------------
# Window + objective validation
# ---------------------------------------------------------------------------


def test_slo_window_definition_valid():
    """Every catalog SLO has a valid 30d window and >=1 burn-rate alert."""
    from web_monolith.observability.slos import SLO_CATALOG

    assert len(SLO_CATALOG) == 5, "V2.2 mandates exactly 5 SLOs"
    for slo in SLO_CATALOG:
        assert slo.window == "30d", f"{slo.name}: window must be 30d"
        assert slo.slo_target > 0 and slo.slo_target <= 1.0
        assert slo.objective  # non-empty
        assert len(slo.burn_rate_alerts) >= 1, (
            f"{slo.name}: must carry at least one burn-rate alert"
        )


# ---------------------------------------------------------------------------
# Burn-rate math (Google SRE Workbook §5)
# ---------------------------------------------------------------------------


def test_slo_burn_rate_fast_window_2pct():
    """Fast-burn (1h × 14.4×) maps 2% error rate onto the linear budget.

    For a 99.5% target over 30d, the linear budget is exhausted at 0.5%
    error rate in 30d.  At 2% error rate with 14.4× multiplier, the
    burn rate over the 1h window is 2/0.5 = 4 — i.e. the same fraction
    is consumed in 7.5d instead of 30d.
    """
    from web_monolith.observability.slos import compute_burn_rate

    # 2% error / 0.5% budget = 4× burn (i.e. budget exhausted 4× as fast).
    assert compute_burn_rate(0.02, 0.995) == pytest.approx(4.0, rel=1e-6)


def test_slo_burn_rate_slow_window_5pct():
    """Slow-burn (6h × 6×) maps 5% error rate onto the 95% target SLO.

    For a 95% target the budget is 5%.  At 5% error rate, the burn rate
    is 1.0 — exactly linear consumption.
    """
    from web_monolith.observability.slos import compute_burn_rate

    assert compute_burn_rate(0.05, 0.95) == pytest.approx(1.0, rel=1e-6)


def test_slo_budget_consumed_calculation():
    """budget_consumed() returns the linear * burn-rate fraction, capped at 1.0."""
    from web_monolith.observability.slos import budget_consumed, compute_burn_rate

    # 30d window = 30 * 86400 seconds; after 1d elapsed (86400s), linear = 1/30 = 3.33%.
    window = 30 * 86400
    elapsed = 1 * 86400
    err_rate = 0.005  # 0.5%
    target = 0.995  # 99.5%

    # With linear burn-rate (1.0) we'd have consumed 1/30 of the budget.
    expected = compute_burn_rate(err_rate, target) * (elapsed / window)
    actual = budget_consumed(elapsed, window, err_rate, target)
    assert actual == pytest.approx(expected, rel=1e-6)
    assert 0.0 < actual < 1.0

    # If burn_rate > 1, we cap at 1.0
    over = budget_consumed(window, window, 0.5, 0.995)
    assert over == 1.0, "Should cap at 1.0 when fully exceeded"


# ---------------------------------------------------------------------------
# Routing
# ---------------------------------------------------------------------------


def test_slo_alert_routing_p0_immediate():
    """Severity.P0 routes via the page channel with immediate SLA."""
    from web_monolith.observability.slos import SEVERITY_ROUTES, Severity, route_for

    route = route_for(Severity.P0)
    assert route.channel == "page"
    assert route.sla == "immediate"
    assert SEVERITY_ROUTES[Severity.P0] == route


def test_slo_alert_routing_p1_1h_ticket():
    """Severity.P1 routes via the ticket channel within 1h."""
    from web_monolith.observability.slos import Severity, route_for

    route = route_for(Severity.P1)
    assert route.channel == "ticket"
    assert route.sla == "1h"


def test_slo_alert_routing_p2_daily_digest():
    """Severity.P2 routes via the daily digest channel."""
    from web_monolith.observability.slos import Severity, route_for

    route = route_for(Severity.P2)
    assert route.channel == "digest"
    assert route.sla == "daily"


# ---------------------------------------------------------------------------
# Runbook URL format + on-disk presence
# ---------------------------------------------------------------------------


def test_slo_runbook_url_format():
    """Every SLO runbook_url points at docs/runbooks/<name>.md AND the file exists."""
    from web_monolith.observability.slos import SLO_CATALOG

    for slo in SLO_CATALOG:
        url = slo.runbook_url
        assert url.startswith("docs/runbooks/")
        assert url.endswith(".md")
        # The path is relative to the novel-fusion repo root.
        on_disk = _REPO_ROOT.parent.parent / url
        assert on_disk.is_file(), (
            f"{slo.name}: runbook file missing on disk at {on_disk}"
        )


# ---------------------------------------------------------------------------
# Catalog dimensions + core_body invariant
# ---------------------------------------------------------------------------


def test_slo_catalog_has_core_body_audit():
    """The 5th SLO is the core_body isolation invariant (V0 / pre-write hook promoted)."""
    from web_monolith.observability.slos import SLO_CATALOG

    names = [s.name for s in SLO_CATALOG]
    assert "CORE_BODY_AUDIT" in names
    cba = next(s for s in SLO_CATALOG if s.name == "CORE_BODY_AUDIT")
    assert cba.slo_target == 1.0
    assert cba.threshold == 0.0


def test_slo_prometheus_alerts_render():
    """to_prometheus_alerts() emits valid Prometheus rule dicts per SLO."""
    from web_monolith.observability.slos import (
        SLO_CATALOG,
        Severity,
        to_prometheus_alerts,
    )

    total_rules = 0
    for slo in SLO_CATALOG:
        rules = to_prometheus_alerts(slo)
        for rule in rules:
            assert "alert" in rule
            assert "expr" in rule
            assert "labels" in rule
            assert "annotations" in rule
            assert rule["labels"]["severity"] in {s.value for s in Severity}
            assert "runbook_url" in rule["annotations"]
            assert rule["annotations"]["runbook_url"] == slo.runbook_url
            total_rules += 1
    # 4 SLOs * 2 alerts + 1 SLO (core_body) * 1 alert = 9
    assert total_rules == 9


def test_slo_burn_rate_alerts_have_distinct_windows():
    """Fast burn uses 5m/1h, slow burn uses 30m/6h windows (the workbook default)."""
    from web_monolith.observability.slos import SLO_CATALOG

    for slo in SLO_CATALOG:
        if slo.name == "CORE_BODY_AUDIT":
            continue  # degenerate case — single violation alert
        burns = slo.burn_rate_alerts
        assert len(burns) == 2
        fast, slow = sorted(burns, key=lambda b: b.burn_rate_threshold, reverse=True)
        assert fast.short_window == "5m" and fast.long_window == "1h"
        assert slow.short_window == "30m" and slow.long_window == "6h"
        assert fast.burn_rate_threshold > slow.burn_rate_threshold
