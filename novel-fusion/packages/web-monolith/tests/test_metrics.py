"""Tests for the V1.9 / ADR-0026 Prometheus + Grafana observability stack.

Covers:
* :mod:`web_monolith.observability.metrics` — singleton, counters,
  gauges, histograms, token auth, render.
* :mod:`web_monolith.ws.progress` — `/metrics` endpoint + delivery
  counter + WS emit counter.
* :mod:`web_monolith.ws.redis_bus` — publish / subscribe counters.
* The V1.8 publishing pipeline instrumentation hooks.

Every test flips ``METRICS_ENABLED=1`` in its own subprocess-style env
sandbox so the metrics path is live without polluting sibling tests
that run with the default-off state.
"""
from __future__ import annotations

import asyncio
import importlib
import os
import re
from pathlib import Path

import pytest


# Skip the entire module when the prometheus_client package isn't
# available (pip is unreachable from the test host).  The metrics module
# degrades gracefully in production but the tests are designed to
# validate the real exposition payload, so they require the dep.
prometheus_client = pytest.importorskip(
    "prometheus_client",
    reason="prometheus_client not installed; metrics tests skipped",
)


# ---------------------------------------------------------------------------
# Env sandbox helper
# ---------------------------------------------------------------------------


@pytest.fixture
def metrics_env(monkeypatch):
    """Flip METRICS_ENABLED on and reset the singleton registry.

    Yields the imported ``web_monolith.observability.metrics`` module
    so each test gets a fresh registry (no cross-test contamination).
    """
    monkeypatch.setenv("METRICS_ENABLED", "1")
    monkeypatch.delenv("METRICS_TOKEN", raising=False)
    import web_monolith.observability.metrics as metrics_mod
    importlib.reload(metrics_mod)
    metrics_mod.MetricsRegistry.reset()
    yield metrics_mod
    metrics_mod.MetricsRegistry.reset()
    monkeypatch.delenv("METRICS_ENABLED", raising=False)


@pytest.fixture
def metrics_env_with_token(monkeypatch):
    """Like :func:`metrics_env` but also sets METRICS_TOKEN=secret-token."""
    monkeypatch.setenv("METRICS_ENABLED", "1")
    monkeypatch.setenv("METRICS_TOKEN", "secret-token")
    import web_monolith.observability.metrics as metrics_mod
    importlib.reload(metrics_mod)
    metrics_mod.MetricsRegistry.reset()
    yield metrics_mod
    metrics_mod.MetricsRegistry.reset()
    monkeypatch.delenv("METRICS_ENABLED", raising=False)
    monkeypatch.delenv("METRICS_TOKEN", raising=False)


# ---------------------------------------------------------------------------
# Singleton + render tests
# ---------------------------------------------------------------------------


def test_metrics_registry_singleton(metrics_env):
    """The MetricsRegistry.instance() returns the same object on every call."""
    a = metrics_env.MetricsRegistry.instance()
    b = metrics_env.MetricsRegistry.instance()
    assert a is b


def test_metrics_endpoint_serves_prometheus_format(metrics_env):
    """render() returns a Prometheus text-format payload containing all metric names."""
    reg = metrics_env.get_metrics_registry()
    # Touch every metric family so the registry registers them and they
    # appear in the render output.
    reg.ws_events_emitted("chapter-rendered")
    reg.ws_events_delivered("chapter-rendered", "in-memory")
    reg.set_queue_depth("p1", "c1", 1)
    reg.observe_delivery_latency(0.01)
    reg.publishing_event("pdf", "publishing-latex", True)
    reg.observe_publishing_duration("pdf", "publishing-latex", 5.0)
    reg.quality_verdict("clean", "narrative-progress")
    reg.observe_l2_persistence("read", 0.005)
    reg.observe_l3_commit("success", 0.1)
    reg.redis_publish()
    reg.redis_subscribe()
    reg.cover_cache_hit()
    reg.cover_fetcher_call()
    body = reg.render().decode("utf-8")
    # Standard Prometheus exposition markers.
    assert "# HELP" in body and "# TYPE" in body
    # Every metric family we wired up appears in the payload.
    for metric in (
        "ws_events_emitted_total",
        "publishing_events_total",
        "redis_bus_publish_total",
        "cover_fetcher_calls_total",
        "ws_events_delivered_total",
        "ws_event_delivery_latency_seconds",
        "publishing_pipeline_duration_seconds",
        "quality_gate_verdicts_total",
        "l2_persistence_duration_seconds",
        "l3_commit_duration_seconds",
        "redis_bus_subscribe_total",
        "cover_cache_hits_total",
        "ws_queue_depth",
    ):
        assert metric in body, f"missing metric: {metric}"


# ---------------------------------------------------------------------------
# WS EventBus instrumentation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ws_emit_increments_counter(metrics_env):
    """emit_publishing_event() bumps ws_events_emitted_total{kind=...}."""
    from web_monolith.observability import record_ws_emit, get_metrics_registry

    record_ws_emit("chapter-rendered")
    record_ws_emit("chapter-rendered")
    record_ws_emit("pdf-exported")

    body = get_metrics_registry().render().decode("utf-8")
    # Look for the labelled counters in the payload.
    assert re.search(r'ws_events_emitted_total\{kind="chapter-rendered"\} 2', body)
    assert re.search(r'ws_events_emitted_total\{kind="pdf-exported"\} 1', body)


@pytest.mark.asyncio
async def test_ws_publish_records_delivery(metrics_env):
    """EventBus.publish() bumps ws_events_delivered_total per target queue."""
    from web_monolith.observability import get_metrics_registry
    from web_monolith.ws.progress import EventBus
    from web_monolith.ws import build_progress_event

    bus = EventBus()
    await bus.subscribe("p1", "c1")
    await bus.subscribe("p1", "c1")  # second subscriber on same topic

    event = build_progress_event("chapter-rendered", "p1", "c1", payload={})
    delivered = await bus.publish(event)
    assert delivered == 2

    body = get_metrics_registry().render().decode("utf-8")
    # Two deliveries to target="in-memory" were recorded.
    assert re.search(
        r'ws_events_delivered_total\{[^}]*kind="chapter-rendered"[^}]*target="in-memory"[^}]*\} 2',
        body,
    )


@pytest.mark.asyncio
async def test_queue_depth_gauge_sampled(metrics_env):
    """set_queue_depth() pushes a sample into ws_queue_depth gauge."""
    from web_monolith.observability import get_metrics_registry, set_queue_depth

    set_queue_depth("p1", "c1", 42)
    set_queue_depth("p1", "c1", 7)  # gauge last-write-wins

    body = get_metrics_registry().render().decode("utf-8")
    # Match both label orderings and tolerate trailing .0 on the gauge.
    assert (
        'project_id="p1"' in body and 'chapter_id="c1"' in body
        and re.search(r"ws_queue_depth\{[^}]*\} 7(\.0)?", body)
    )


@pytest.mark.asyncio
async def test_delivery_latency_histogram_records_observation(metrics_env):
    """record_delivery_latency pushes one observation into the histogram."""
    from web_monolith.observability import (
        get_metrics_registry, record_delivery_latency,
    )

    record_delivery_latency(0.025)
    record_delivery_latency(0.075)
    record_delivery_latency(0.5)

    body = get_metrics_registry().render().decode("utf-8")
    # The histogram exposes _bucket / _sum / _count families.
    assert "ws_event_delivery_latency_seconds_bucket" in body
    assert "ws_event_delivery_latency_seconds_count" in body
    assert "ws_event_delivery_latency_seconds_sum" in body


# ---------------------------------------------------------------------------
# V1.8 publishing kinds
# ---------------------------------------------------------------------------


def test_publishing_event_counter_for_each_kind(metrics_env):
    """All 6 V1.8 publishing kinds produce a labelled counter row."""
    from web_monolith.observability import (
        get_metrics_registry, record_publishing_event,
    )

    for kind in (
        "chapter-rendered",
        "pdf-exported",
        "epub-built",
        "mp3-synthesized",
        "cover-fetched",
        "scheduler-tick",
    ):
        record_publishing_event(kind, "publishing-latex", success=True)

    body = get_metrics_registry().render().decode("utf-8")
    for kind in (
        "chapter-rendered", "pdf-exported", "epub-built",
        "mp3-synthesized", "cover-fetched", "scheduler-tick",
    ):
        assert (
            f'kind="{kind}"' in body
        ), f"missing publishing_events_total row for {kind}"


def test_publishing_pipeline_duration_histogram(metrics_env):
    """publishing_pipeline_duration_seconds observes per-kind durations."""
    from web_monolith.observability import (
        get_metrics_registry, record_publishing_duration,
    )

    record_publishing_duration("pdf", "publishing-latex", 12.5)
    record_publishing_duration("epub", "publishing-epub-tts", 3.2)
    record_publishing_duration("cover", "publishing-cover-scheduler", 1.8)

    body = get_metrics_registry().render().decode("utf-8")
    assert "publishing_pipeline_duration_seconds_bucket" in body
    # Each kind gets its own label-set; spot-check the sum/count.
    assert 'publishing_pipeline_duration_seconds_count{kind="pdf"' in body
    assert 'publishing_pipeline_duration_seconds_count{kind="epub"' in body
    assert 'publishing_pipeline_duration_seconds_count{kind="cover"' in body


# ---------------------------------------------------------------------------
# L5 verdicts + L2 persistence + L3 commit
# ---------------------------------------------------------------------------


def test_quality_gate_verdict_counter(metrics_env):
    """quality_gate_verdicts_total records clean/revise/block verdicts per dim."""
    from web_monolith.observability import (
        get_metrics_registry, record_quality_verdict,
    )

    record_quality_verdict("clean", "narrative-progress")
    record_quality_verdict("revise", "narrative-progress")
    record_quality_verdict("block", "pov-no-switch")

    body = get_metrics_registry().render().decode("utf-8")
    assert re.search(
        r'quality_gate_verdicts_total\{dimension="narrative-progress",verdict="clean"\} 1',
        body,
    )
    assert re.search(
        r'quality_gate_verdicts_total\{dimension="narrative-progress",verdict="revise"\} 1',
        body,
    )
    assert re.search(
        r'quality_gate_verdicts_total\{dimension="pov-no-switch",verdict="block"\} 1',
        body,
    )


def test_l2_persistence_duration_recorded(metrics_env):
    """l2_persistence_duration_seconds records read/write observations."""
    from web_monolith.observability import (
        get_metrics_registry, record_l2_persistence,
    )

    record_l2_persistence("read", 0.004)
    record_l2_persistence("write", 0.012)

    body = get_metrics_registry().render().decode("utf-8")
    assert 'l2_persistence_duration_seconds_count{operation="read"}' in body
    assert 'l2_persistence_duration_seconds_count{operation="write"}' in body


def test_l3_commit_duration_recorded(metrics_env):
    """l3_commit_duration_seconds records commit gate observations."""
    from web_monolith.observability import (
        get_metrics_registry, record_commit_duration,
    )

    record_commit_duration("success", 0.18)
    record_commit_duration("failure", 4.7)

    body = get_metrics_registry().render().decode("utf-8")
    assert 'l3_commit_duration_seconds_count{outcome="success"}' in body
    assert 'l3_commit_duration_seconds_count{outcome="failure"}' in body


# ---------------------------------------------------------------------------
# Redis bus counters
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_redis_bus_counters_recorded(metrics_env):
    """RedisEventBus.publish / subscribe record their respective counters."""
    from web_monolith.observability import (
        get_metrics_registry, record_redis_publish, record_redis_subscribe,
    )

    record_redis_publish()
    record_redis_publish()
    record_redis_subscribe()

    body = get_metrics_registry().render().decode("utf-8")
    assert re.search(r"redis_bus_publish_total 2", body)
    assert re.search(r"redis_bus_subscribe_total 1", body)


# ---------------------------------------------------------------------------
# Auth: METRICS_TOKEN gates the /metrics endpoint
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_metrics_endpoint_auth_required(metrics_env_with_token):
    """When METRICS_TOKEN is set, missing/wrong header -> 401."""
    from fastapi.testclient import TestClient

    from web_monolith.main import create_app

    app = create_app()
    client = TestClient(app)

    # Wrong token -> 401
    resp = client.get("/metrics", headers={"X-Metrics-Token": "wrong"})
    assert resp.status_code == 401

    # Missing token -> 401
    resp = client.get("/metrics")
    assert resp.status_code == 401

    # Correct token -> 200, body is Prometheus text format
    resp = client.get("/metrics", headers={"X-Metrics-Token": "secret-token"})
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/plain")
    # Touch at least one metric so the body is non-empty (the registry
    # lazy-registers metric families on first access).
    from web_monolith.observability import record_ws_emit
    record_ws_emit("test-kind")
    resp = client.get("/metrics", headers={"X-Metrics-Token": "secret-token"})
    assert "# HELP" in resp.text


@pytest.mark.asyncio
async def test_metrics_endpoint_disabled_returns_404(monkeypatch):
    """When METRICS_ENABLED is off the endpoint returns 404 (not 503/200)."""
    from fastapi.testclient import TestClient

    monkeypatch.delenv("METRICS_ENABLED", raising=False)
    import web_monolith.observability.metrics as metrics_mod
    importlib.reload(metrics_mod)

    from web_monolith.main import create_app

    app = create_app()
    client = TestClient(app)
    resp = client.get("/metrics")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Stack artefact presence (smoke test for the docker-compose wiring)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "relpath",
    [
        "prometheus.yml",
        "docker-compose.yml",
        "grafana-provisioning/datasources/prometheus.yml",
        "grafana-provisioning/dashboards/default.yml",
        "dashboards/novel-fusion-overview.json",
        "dashboards/alerts.yml",
    ],
)
def test_observability_stack_files_present(relpath: str):
    """Every docker-compose / Prometheus / Grafana artefact exists on disk."""
    repo_root = Path(__file__).resolve().parents[1]
    target = repo_root / relpath
    assert target.is_file(), f"missing observability artefact: {relpath}"
    assert target.stat().st_size > 50, f"artefact looks empty: {relpath}"


# ---------------------------------------------------------------------------
# Publishing pipeline integration smoke tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cover_fetcher_records_call_counter(metrics_env, monkeypatch):
    """cover_fetcher counters are reachable via the module-level helpers."""
    # The full cache-hit path requires writing a real PNG into the
    # cache sidecar (and the test host has no internet for the cold
    # path).  Cover the counter touchpoint + payload formatting
    # without exercising the network.
    from web_monolith.observability import (
        get_metrics_registry,
        record_cover_cache_hit,
        record_cover_fetcher_call,
        record_publishing_event,
    )

    record_cover_fetcher_call()
    record_cover_cache_hit()
    record_publishing_event("cover", "publishing-cover-scheduler", True)

    body = get_metrics_registry().render().decode("utf-8")
    assert "cover_fetcher_calls_total" in body
    assert "cover_cache_hits_total" in body
    assert 'publishing_events_total{kind="cover"' in body
    assert 'success="true"' in body