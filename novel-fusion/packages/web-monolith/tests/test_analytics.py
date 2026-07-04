"""V2.6 task 2 — per-tenant analytics suite (subagent U).

Four targeted tests covering the plan-tier feature catalogue
(:class:`PlanFeatures`) and the daily usage rollup
(:class:`UsageCollector`).  The SLO history path lives in
``test_slo_history.py`` so each suite stays focused.

All tests use ``tmp_path`` so the SQLite-backed collectors never
touch ``~/.novel-fusion/usage.db``.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from web_monolith.analytics import (
    PlanFeatures,
    PlanTier,
    Usage,
    UsageCollector,
    get_plan_features,
    is_unlimited,
    plan_to_dict,
)
from web_monolith.tenancy import TenantPlan


# ---------------------------------------------------------------------------
# 1. Plan-tier feature catalogue
# ---------------------------------------------------------------------------


def test_plan_tier_features_free_5_panels() -> None:
    """FREE plan exposes exactly 5 dashboard panels."""
    features = get_plan_features(PlanTier.FREE)
    assert features.max_dashboard_panels == 5
    assert features.max_slo_history_days == 7
    assert features.max_custom_queries_per_day == 10
    # CSV export is gated for FREE — the SPA uses this to hide the button.
    assert features.export_csv is False
    assert features.real_time_stream is False
    # Mirror V2.4 plan value so dashboard-config serialises it cleanly.
    assert TenantPlan(PlanTier.FREE.value).value == "free"


def test_plan_tier_features_pro_10_panels() -> None:
    """PRO plan exposes 10 panels + CSV + real-time stream."""
    features = get_plan_features(PlanTier.PRO)
    assert features.max_dashboard_panels == 10
    assert features.max_slo_history_days == 30
    assert features.max_custom_queries_per_day == 100
    assert features.export_csv is True
    assert features.real_time_stream is True
    # Mirror V2.4 plan value.
    assert TenantPlan(PlanTier.PRO.value).value == "pro"


def test_plan_tier_features_enterprise_20_panels() -> None:
    """ENTERPRISE plan exposes 20 panels + 90d retention + unlimited queries."""
    features = get_plan_features(PlanTier.ENTERPRISE)
    assert features.max_dashboard_panels == 20
    assert features.max_slo_history_days == 90
    # Unlimited is encoded as ``-1`` (matches the V2.1 quota convention).
    assert features.max_custom_queries_per_day == -1
    assert is_unlimited(features.max_custom_queries_per_day) is True
    assert features.export_csv is True
    assert features.real_time_stream is True
    # plan_to_dict serialises everything the SPA needs in one shot.
    payload = plan_to_dict(PlanTier.ENTERPRISE)
    assert payload["plan"] == "enterprise"
    assert payload["max_dashboard_panels"] == 20
    assert payload["max_custom_queries_per_day"] == -1


# ---------------------------------------------------------------------------
# 2. UsageCollector — daily rollup + idempotency
# ---------------------------------------------------------------------------


def test_usage_collector_daily_rollup(tmp_path: Path) -> None:
    """`UsageCollector.collect_daily` persists one row per (tenant, day)."""
    db_path = tmp_path / "usage.db"

    counter = {"llm": 0}
    storage = {"acme": 1024, "contoso": 2048}
    chapters = {"acme": 5, "contoso": 10}
    published = {"acme": {"2026-07-03": 3}, "contoso": {"2026-07-03": 7}}

    def llm_probe(tenant_id: str, day_iso: str) -> int:
        counter["llm"] += 1
        return counter["llm"] * 10

    def storage_probe(tenant_id: str) -> int:
        return storage.get(tenant_id, 0)

    def chapter_probe(tenant_id: str) -> int:
        return chapters.get(tenant_id, 0)

    def published_probe(tenant_id: str, day_iso: str) -> int:
        return published.get(tenant_id, {}).get(day_iso, 0)

    collector = UsageCollector(
        db_path=db_path,
        llm_probe=llm_probe,
        storage_probe=storage_probe,
        chapter_probe=chapter_probe,
        published_probe=published_probe,
    )
    # Two distinct days for acme + a single day for contoso.
    today = datetime.now(timezone.utc).date()
    yesterday = today - timedelta(days=1)
    rows: list[Usage] = []
    for day in (yesterday, today):
        rows.append(collector.collect_daily("acme", day.isoformat()))
    rows.append(collector.collect_daily("contoso", today.isoformat()))

    # Each row carries the expected fields.
    assert rows[0].tenant_id == "acme"
    assert rows[0].llm_calls >= 10
    assert rows[0].storage_bytes == 1024
    assert rows[0].chapters == 5
    assert rows[0].published_runs == 3

    # Idempotency: re-collecting the same (tenant, day) UPSERTs.
    again = collector.collect_daily("acme", today.isoformat())
    assert again.tenant_id == "acme"
    assert again.date == rows[1].date

    # Listing the tenant's rows returns just that tenant (no cross-tenant).
    acme_rows = collector.query("acme", days=7)
    contoso_rows = collector.query("contoso", days=7)
    assert {r.tenant_id for r in acme_rows} == {"acme"}
    assert {r.tenant_id for r in contoso_rows} == {"contoso"}
    # Two acme rows (yesterday + today), one contoso row.
    assert len(acme_rows) == 2
    assert len(contoso_rows) == 1

    # Latest() picks the most recent row for the tenant.
    latest = collector.latest("acme")
    assert latest is not None
    assert latest.date == today.isoformat()
    # None for a tenant we never recorded.
    assert collector.latest("unknown-tenant") is None


# ---------------------------------------------------------------------------
# Bonus helper tests — model integrity
# ---------------------------------------------------------------------------


def test_usage_model_round_trip() -> None:
    """Usage pydantic serialises + back from dict cleanly."""
    original = Usage(
        tenant_id="acme",
        date="2026-07-04",
        llm_calls=42,
        storage_bytes=1024,
        chapters=7,
        published_runs=3,
        collected_at="2026-07-04T12:00:00Z",
    )
    row = original.to_row()
    rebuilt = Usage.from_row(row)
    assert rebuilt.tenant_id == original.tenant_id
    assert rebuilt.date == original.date
    assert rebuilt.llm_calls == original.llm_calls
    assert rebuilt.storage_bytes == original.storage_bytes
    assert rebuilt.chapters == original.chapters
    assert rebuilt.published_runs == original.published_runs
    # Round-trip may default the missing tenant on from_row when omitted.
    rebuilt_empty = Usage.from_row(
        {
            "tenant_id": "contoso",
            "date": "2026-07-04",
        }
    )
    assert rebuilt_empty.llm_calls == 0
    assert rebuilt_empty.storage_bytes == 0


def test_plan_features_unknown_tier_defaults_to_free() -> None:
    """Unknown tier values degrade to FREE conservatively."""
    features = get_plan_features("ultra-mystery-plan")
    assert features == get_plan_features(PlanTier.FREE)
