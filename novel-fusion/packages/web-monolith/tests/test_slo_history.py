"""V2.6 task 2 — SLO history suite (subagent U).

Four targeted tests covering the per-tenant SLO history path:

* Prometheus HTTP API success path (stubbed).
* SQLite fallback when the Prometheus endpoint errors out.
* Tenant filter enforcement on every Prometheus query (the query
  string always carries ``{tenant="<id>"}``).
* 90-day retention for ENTERPRISE via ``SLOHistoryStore.prune``.

All tests use ``tmp_path`` so the SQLite snapshot store never
touches ``~/.novel-fusion/slo_history.db``.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from web_monolith.analytics import (
    PlanTier,
    SLOHistoryQuery,
    SLOHistoryStore,
    TimeSeriesPoint,
    history_retention_days,
)


# ---------------------------------------------------------------------------
# 1. Prometheus primary path — stub via ``http_client`` factory.
# ---------------------------------------------------------------------------


def test_slo_history_query_prometheus_endpoint(tmp_path: Path) -> None:
    """`SLOHistoryQuery.query` calls Prometheus with the right URL + label filter."""
    store = SLOHistoryStore(db_path=tmp_path / "slo.db")
    requests: list[tuple[str, dict]] = []

    def fake_http_client(url: str, params: dict):
        requests.append((url, params))
        now = datetime.now(timezone.utc)
        values = []
        for d in range(7):
            t = now - timedelta(days=d)
            values.append([t.timestamp(), 0.42])
        return {
            "status": "success",
            "data": {
                "resultType": "matrix",
                "result": [
                    {
                        "metric": {"tenant": "acme"},
                        "values": values,
                    }
                ],
            },
        }

    query = SLOHistoryQuery(
        store,
        prometheus_url="http://prom:9090",
        http_client=fake_http_client,
    )
    points, used_fallback = query.query(
        "acme", "WS_EVENT_DELIVERY", days=7
    )
    # Prometheus path taken + points parsed (deduped per-day).
    assert used_fallback is False
    assert isinstance(points, list)
    assert len(points) == 7
    assert all(isinstance(p, TimeSeriesPoint) for p in points)
    # The HTTP call carried the tenant filter + correct URL.
    assert len(requests) == 1
    url, params = requests[0]
    assert url == "http://prom:9090/api/v1/query_range"
    assert params["step"] == "1d"
    assert params["query"] == (
        'ws_event_delivery_latency_seconds_sum{tenant="acme"}'
    )
    # start / end are unix epoch seconds.
    assert isinstance(params["start"], int)
    assert isinstance(params["end"], int)
    assert params["end"] >= params["start"]


# ---------------------------------------------------------------------------
# 2. SQLite fallback when Prometheus raises / errors out.
# ---------------------------------------------------------------------------


def test_slo_history_fallback_to_local_cache(tmp_path: Path) -> None:
    """A failing Prometheus call falls back to the SQLite snapshot."""
    db_path = tmp_path / "slo.db"
    store = SLOHistoryStore(db_path=db_path)
    # Seed three rows the day before / of / after today's snapshot.
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    day_before = (
        datetime.now(timezone.utc) - timedelta(days=2)
    ).strftime("%Y-%m-%d")
    store.write_snapshot("acme", "WS_EVENT_DELIVERY", day_before, 0.10, 0.05)
    store.write_snapshot("acme", "WS_EVENT_DELIVERY", yesterday, 0.20, 0.10)
    store.write_snapshot("acme", "WS_EVENT_DELIVERY", today, 0.30, 0.18)

    def failing_client(url: str, params: dict):
        raise RuntimeError("connection refused")

    query = SLOHistoryQuery(
        store,
        prometheus_url="http://prom:9090",
        http_client=failing_client,
    )
    points, used_fallback = query.query("acme", "WS_EVENT_DELIVERY", days=7)
    assert used_fallback is True
    assert len(points) == 3
    # Falling back must not invent data — burn_rate values match what
    # we wrote.
    assert [p.burn_rate for p in points] == [0.10, 0.20, 0.30]


def test_slo_history_fallback_when_no_prometheus_url(tmp_path: Path) -> None:
    """With ``prometheus_url=None`` every query hits the SQLite snapshot."""
    store = SLOHistoryStore(db_path=tmp_path / "slo.db")
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    store.write_snapshot("contoso", "L3_COMMIT_GATE", today, 0.99, 0.95)

    query = SLOHistoryQuery(store, prometheus_url=None)
    points, used_fallback = query.query("contoso", "L3_COMMIT_GATE", days=7)
    assert used_fallback is True
    assert len(points) == 1
    assert points[0].burn_rate == 0.99


# ---------------------------------------------------------------------------
# 3. Tenant filter enforced — even when the caller forgets.
# ---------------------------------------------------------------------------


def test_slo_history_tenant_filter_enforced(tmp_path: Path) -> None:
    """The Prometheus query path appends ``{tenant="<id>"}`` regardless."""
    store = SLOHistoryStore(db_path=tmp_path / "slo.db")
    seen_query: list[str] = []

    def capture_query(url: str, params: dict):
        seen_query.append(params["query"])
        return {
            "status": "success",
            "data": {"resultType": "matrix", "result": []},
        }

    query = SLOHistoryQuery(
        store,
        prometheus_url="http://prom:9090",
        http_client=capture_query,
    )
    query.query("acme", "L3_COMMIT_GATE", days=3)
    query.query("contoso", "WS_QUEUE_DEPTH", days=3)
    # Both queries carry the tenant label filter — no leak across tenants.
    assert seen_query[0] == 'l3_commit_duration_seconds_sum{tenant="acme"}'
    assert seen_query[1] == 'ws_queue_depth{tenant="contoso"}'
    # The store never conflates tenant IDs at write/read time.
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    store.write_snapshot("acme", "L3_COMMIT_GATE", today, 0.1, 0.1)
    store.write_snapshot("contoso", "L3_COMMIT_GATE", today, 0.5, 0.5)
    acme = store.query("acme", "L3_COMMIT_GATE", days=7)
    contoso = store.query("contoso", "L3_COMMIT_GATE", days=7)
    assert len(acme) == 1 and acme[0].burn_rate == 0.1
    assert len(contoso) == 1 and contoso[0].burn_rate == 0.5
    # Querying a different tenant yields zero rows.
    assert store.query("unknown-tenant", "L3_COMMIT_GATE", days=7) == []


# ---------------------------------------------------------------------------
# 4. 90-day retention for ENTERPRISE; sane defaults per plan tier.
# ---------------------------------------------------------------------------


def test_slo_history_90d_retention_for_enterprise(tmp_path: Path) -> None:
    """ENTERPRISE retention = 90d; FREE = 7d; PRO = 30d."""
    # The retention helper maps directly to PlanFeatures.max_slo_history_days.
    assert history_retention_days(PlanTier.FREE) == 7
    assert history_retention_days(PlanTier.PRO) == 30
    assert history_retention_days(PlanTier.ENTERPRISE) == 90

    # Prune honors the retention horizon — ENTERPRISE keeps 90d, FREE
    # only 7d.  We assert the ENTERPRISE 90d semantics directly.
    store = SLOHistoryStore(db_path=tmp_path / "slo.db")
    today = datetime.now(timezone.utc).date()
    # Seed 100 days of data for the WS_EVENT_DELIVERY SLO.
    for d in range(100):
        day_iso = (today - timedelta(days=d)).strftime("%Y-%m-%d")
        store.write_snapshot("acme", "WS_EVENT_DELIVERY", day_iso, 0.1, 0.1)
    # Pre-prune, every row is present.
    assert len(store.query("acme", "WS_EVENT_DELIVERY", days=0)) == 100
    # Prune at the ENTERPRISE retention horizon — keeps the last 90 days
    # (anchor inclusive), i.e. deletes the 9 oldest rows (days -91…-99;
    # day -90 is the cutoff itself and is retained).
    removed = store.prune(
        90,
        today=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    )
    assert removed == 9
    # After prune, only the 91 most recent days remain.
    remaining = store.query("acme", "WS_EVENT_DELIVERY", days=0)
    assert len(remaining) == 91
    # The oldest remaining row is the cutoff day itself (today - 90d).
    expected_oldest = (today - timedelta(days=90)).strftime("%Y-%m-%d")
    assert remaining[0].date == expected_oldest

    # Re-running prune at the same horizon is a no-op (idempotent).
    removed_again = store.prune(
        90,
        today=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    )
    assert removed_again == 0

    # Negative retention is unlimited — never deletes anything.
    store.write_snapshot("acme", "WS_EVENT_DELIVERY", "2000-01-01", 0.1, 0.1)
    removed_unlimited = store.prune(
        -1,
        today=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    )
    assert removed_unlimited == 0
    assert any(
        r.date == "2000-01-01"
        for r in store.query("acme", "WS_EVENT_DELIVERY", days=0)
    )


# ---------------------------------------------------------------------------
# Bonus — TimeSeriesPoint serialisation + Prometheus parse resilience.
# ---------------------------------------------------------------------------


def test_time_series_point_to_dict_shape() -> None:
    """TimeSeriesPoint serialises to the wire shape the SPA renders."""
    p = TimeSeriesPoint(date="2026-07-04", burn_rate=0.12, budget_consumed=0.45)
    assert p.to_dict() == {
        "date": "2026-07-04",
        "burn_rate": 0.12,
        "budget_consumed": 0.45,
    }


def test_slo_history_store_rejects_empty_keys(tmp_path: Path) -> None:
    """Empty tenant_id / slo_name / date is rejected (defensive guard)."""
    store = SLOHistoryStore(db_path=tmp_path / "slo.db")
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with pytest.raises(ValueError):
        store.write_snapshot("", "WS_EVENT_DELIVERY", today, 0.1, 0.1)
    with pytest.raises(ValueError):
        store.write_snapshot("acme", "", today, 0.1, 0.1)
    with pytest.raises(ValueError):
        store.write_snapshot("acme", "WS_EVENT_DELIVERY", "", 0.1, 0.1)
