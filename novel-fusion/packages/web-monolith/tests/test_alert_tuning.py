"""V2.2 tests for the alert tuning in ``dashboards/alerts.yml``.

Cover:
* the YAML parses,
* the severity distribution matches V2.2 requirements (>=1 P0, >=1 P1, >=1 P2),
* every alert exposes a ``runbook_url`` annotation resolving to a real file,
* every ``for`` clause uses a Prometheus-valid duration.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


_REPO_ROOT = Path(__file__).resolve().parents[1]
_ALERTS_FILE = _REPO_ROOT / "dashboards" / "alerts.yml"
_RUNBOOK_ROOT = _REPO_ROOT.parent.parent / "docs" / "runbooks"


@pytest.fixture(scope="module")
def alerts_yaml() -> dict:
    with _ALERTS_FILE.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


@pytest.fixture(scope="module")
def all_rules(alerts_yaml) -> list[dict]:
    out = []
    for grp in alerts_yaml["groups"]:
        for rule in grp["rules"]:
            out.append(rule)
    return out


# ---------------------------------------------------------------------------
# YAML load + structural sanity
# ---------------------------------------------------------------------------


def test_alert_yaml_parses(alerts_yaml):
    """alerts.yml loads and contains the V1.9 + V2.2 groups."""
    groups = alerts_yaml["groups"]
    names = {g["name"] for g in groups}
    assert "novel-fusion-v1.9" in names
    assert "novel-fusion-v2.2-slo-burn-rates" in names


def test_alert_severity_p0_p1_p2_distribution(all_rules):
    """At least one P0, one P1, and one P2 rule across the V2.2 burn-rate group."""
    sev = {r["labels"].get("severity") for r in all_rules}
    assert "p0" in sev, "missing P0 (page) alerts"
    assert "p1" in sev, "missing P1 (ticket) alerts"
    assert "p2" in sev, "missing P2 (digest) alerts — V2.2 requires a digest lane"


def test_alert_runbook_url_resolves_to_existing_file(all_rules):
    """Every alert carries a runbook_url annotation that maps to an on-disk file."""
    for rule in all_rules:
        url = rule.get("annotations", {}).get("runbook_url")
        assert url, f"{rule['alert']}: missing runbook_url annotation"
        target = _RUNBOOK_ROOT / Path(url).name
        assert target.is_file(), (
            f"{rule['alert']}: runbook URL {url!r} does not resolve to {target}"
        )


def test_alert_evaluation_window_format(all_rules):
    """Every alert's `for` clause + evaluation `interval` uses a Prometheus-valid duration."""
    duration_re = re.compile(r"^\d+[smhd]$")
    bad = []
    for rule in all_rules:
        if "for" in rule:
            if not duration_re.match(rule["for"]):
                bad.append((rule["alert"], "for", rule["for"]))
    assert not bad, f"invalid `for` durations: {bad}"

    # Group-level interval must also be valid
    groups = []
    for rule in all_rules:
        pass
    with _ALERTS_FILE.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    for grp in data["groups"]:
        interval = grp.get("interval", "")
        if interval and not duration_re.match(interval):
            bad.append((grp["name"], "interval", interval))
    assert not bad, f"invalid group interval: {bad}"


# ---------------------------------------------------------------------------
# Targeted assertions
# ---------------------------------------------------------------------------


def test_v19_baseline_alerts_kept_intact(alerts_yaml):
    """All five V1.9 baseline alerts are still present unchanged in name."""
    expected = {
        "WSQueueDepthTooHigh",
        "L3CommitTooSlow",
        "RedisBusDisconnected",
        "PublishingPipelineFailure",
        "QualityGateBlockStorm",
    }
    found = {
        r["alert"]
        for grp in alerts_yaml["groups"]
        if grp["name"] == "novel-fusion-v1.9"
        for r in grp["rules"]
    }
    assert expected.issubset(found)


def test_v22_slo_burn_rate_alerts_complete(alerts_yaml):
    """The V2.2 burn-rate group contains the canonical SLO alert names
    (4 SLOs × 2 burn rates + 1 core_body P0 + 1 P2 daily digest = 10)."""
    expected = {
        "SloWsEventDeliveryFastBurn",
        "SloWsEventDeliverySlowBurn",
        "SloPublishingPipelineFastBurn",
        "SloPublishingPipelineSlowBurn",
        "SloL3CommitGateFastBurn",
        "SloL3CommitGateSlowBurn",
        "SloWsQueueDepthFastBurn",
        "SloWsQueueDepthSlowBurn",
        "SloCoreBodyAuditFastBurn",
        "SloBudgetDriftDigest",
    }
    found = {
        r["alert"]
        for grp in alerts_yaml["groups"]
        if grp["name"] == "novel-fusion-v2.2-slo-burn-rates"
        for r in grp["rules"]
    }
    assert expected == found, f"missing or extra V2.2 burn-rate alerts: {expected ^ found}"


def test_slo_dashboard_json_loads():
    """``dashboards/slo-overview.json`` is valid JSON and exposes >=8 panels."""
    import json

    path = _REPO_ROOT / "dashboards" / "slo-overview.json"
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    assert data["title"] == "Novel-Fusion SLO Overview"
    assert data["uid"] == "novel-fusion-slo-overview"
    assert len(data["panels"]) >= 8, (
        f"V2.2 requires >=8 panels; got {len(data['panels'])}"
    )


def test_runbooks_directory_has_all_five_files():
    """All 5 V2.2 runbooks exist under novel-fusion/docs/runbooks/."""
    expected = {
        "ws-event-delivery-slow.md",
        "publishing-pipeline-slow.md",
        "l3-commit-gate-slow.md",
        "ws-queue-depth-high.md",
        "core-body-audit-failed.md",
    }
    found = {p.name for p in _RUNBOOK_ROOT.glob("*.md")}
    assert expected.issubset(found), f"missing runbooks: {expected - found}"
