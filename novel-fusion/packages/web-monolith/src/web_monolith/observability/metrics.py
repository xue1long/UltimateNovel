"""Metrics registry for the L7 web monolith (V1.9 / ADR-0026).

Design
------
* Singleton :class:`MetricsRegistry` wraps :class:`CollectorRegistry`.
* Every accessor (``record_ws_emit`` etc.) is **opt-in** via the
  ``METRICS_ENABLED`` env var.  When disabled (the dev default) the call
  is a no-op — no Prometheus client import is required, no allocations
  happen, no Python logging happens.  This keeps unit tests fast.
* When enabled, every accessor delegates to the singleton's
  Counter/Histogram/Gauge; the histogram buckets match the V1.8 latency
  budget (target < 100ms for delivery, < 200ms for L3 commit, etc.).

Hard guard rails (V1.9 mandate)
--------------------------------
* :mod:`prometheus_client` is imported lazily so a missing optional dep
  degrades gracefully — every accessor returns without raising.
* The metric ``/metrics`` endpoint requires the ``X-Metrics-Token``
  header to match ``METRICS_TOKEN`` (production deployment convention).
  Dev installs without the env var expose the endpoint unconditionally.

Bucket selection rationale
--------------------------
* ``ws_event_delivery_latency_seconds`` — 5ms … 1s, 8 buckets.  Target
  p95 < 100ms sits in bucket 4 (0.05s); anything worse lights up.
* ``l2_persistence_duration_seconds`` — 1ms … 2s, 10 buckets.  state.json
  read/write should hover in the 1–10ms band for local SSD.
* ``l3_commit_duration_seconds`` — 50ms … 30s, 12 buckets.  p95 < 5s
  budget (see ``alerts.yml`` ``L3CommitTooSlow``).
* ``publishing_pipeline_duration_seconds`` — 0.5s … 600s, 14 buckets.
  PDF/EPUB/TTS span three orders of magnitude.
"""
from __future__ import annotations

import os
import threading
from typing import Any

# Lazy import — the prometheus_client package is optional (we don't want
# the WS EventBus tests to drag it in).  When the package is missing,
# every accessor is a no-op and ``render_metrics_text`` returns an empty
# string so the /metrics endpoint still 200s.
try:
    from prometheus_client import (
        CollectorRegistry,
        Counter,
        Gauge,
        Histogram,
        generate_latest,
        CONTENT_TYPE_LATEST,
    )
    _PROM = True
except ImportError:  # pragma: no cover - exercised in slim CI
    CollectorRegistry = None  # type: ignore[assignment]
    Counter = None  # type: ignore[assignment]
    Gauge = None  # type: ignore[assignment]
    Histogram = None  # type: ignore[assignment]
    generate_latest = None  # type: ignore[assignment]
    CONTENT_TYPE_LATEST = "text/plain; version=0.0.4; charset=utf-8"
    _PROM = False


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------


def is_metrics_enabled() -> bool:
    """Return True iff the operator opted in via ``METRICS_ENABLED``.

    Default is ``False`` — keeps dev/CI surfaces clean and avoids
    import-time Prometheus registration surprises.
    """
    flag = os.environ.get("METRICS_ENABLED", "").strip().lower()
    return flag in ("1", "true", "yes", "on")


def _metrics_token() -> str | None:
    """Return the configured ``METRICS_TOKEN`` or ``None`` when unset.

    A non-empty token forces every ``/metrics`` request to carry the
    ``X-Metrics-Token`` header.  When unset the endpoint is open (dev).
    """
    return os.environ.get("METRICS_TOKEN", "").strip() or None


def metrics_token_configured() -> bool:
    """Public predicate for the FastAPI dependency injection."""
    return _metrics_token() is not None


def check_metrics_token(provided: str | None) -> bool:
    """Return True iff the supplied token matches the configured one.

    Always True when no token is configured (dev mode).
    """
    expected = _metrics_token()
    if expected is None:
        return True
    if not provided:
        return False
    return provided == expected


# ---------------------------------------------------------------------------
# Bucket presets — keep in sync with ADR-0026 §3 + alerts.yml thresholds
# ---------------------------------------------------------------------------

_DELIVERY_LATENCY_BUCKETS = (
    0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 1.0,
)

_L2_PERSISTENCE_BUCKETS = (
    0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 2.0,
)

_L3_COMMIT_BUCKETS = (
    0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 3.0, 5.0, 8.0, 13.0, 21.0, 30.0,
)

_PUBLISHING_DURATION_BUCKETS = (
    0.5, 1.0, 2.5, 5.0, 10.0, 20.0, 30.0, 60.0,
    120.0, 180.0, 300.0, 450.0, 600.0,
)


# ---------------------------------------------------------------------------
# MetricsRegistry — singleton
# ---------------------------------------------------------------------------


class MetricsRegistry:
    """Process-wide Prometheus registry for the V1.9 publishing stack.

    Lazily constructs every Counter/Histogram/Gauge on first use so the
    import cost stays zero for non-instrumented paths.
    """

    _instance: "MetricsRegistry | None" = None
    _instance_lock = threading.Lock()

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # Re-bind attribute names so type checkers see them.
        self._registry: Any = None
        if _PROM:
            self._registry = CollectorRegistry()
        # Counters
        self._ws_events_emitted: Any = None
        self._ws_events_delivered: Any = None
        self._publishing_events: Any = None
        self._quality_gate_verdicts: Any = None
        self._redis_bus_publish: Any = None
        self._redis_bus_subscribe: Any = None
        self._cover_cache_hits: Any = None
        self._cover_fetcher_calls: Any = None
        # Histograms
        self._delivery_latency: Any = None
        self._publishing_duration: Any = None
        self._l2_persistence_duration: Any = None
        self._l3_commit_duration: Any = None
        # Gauge
        self._queue_depth: Any = None

    # ---- singleton plumbing -------------------------------------------------

    @classmethod
    def instance(cls) -> "MetricsRegistry":
        """Return the process-wide singleton (thread-safe lazy init)."""
        if cls._instance is None:
            with cls._instance_lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    @classmethod
    def reset(cls) -> None:
        """Drop the singleton — test helper only.

        Production code should never call this.  After a reset, the next
        :meth:`instance` call rebuilds the registry with a fresh
        :class:`CollectorRegistry` (so the test process doesn't carry
        duplicate-registration warnings across test boundaries).
        """
        with cls._instance_lock:
            cls._instance = None

    # ---- lazy metric constructors ------------------------------------------

    def _ensure_ws_events_emitted(self) -> Any:
        if self._ws_events_emitted is None and _PROM:
            self._ws_events_emitted = Counter(
                "ws_events_emitted_total",
                "ProgressEvent created via ws.emit() / emit_publishing_event().",
                labelnames=("kind",),
                registry=self._registry,
            )
        return self._ws_events_emitted

    def _ensure_ws_events_delivered(self) -> Any:
        if self._ws_events_delivered is None and _PROM:
            self._ws_events_delivered = Counter(
                "ws_events_delivered_total",
                "WS EventBus.publish() delivery count (per target queue).",
                labelnames=("kind", "target"),
                registry=self._registry,
            )
        return self._ws_events_delivered

    def _ensure_queue_depth(self) -> Any:
        if self._queue_depth is None and _PROM:
            self._queue_depth = Gauge(
                "ws_queue_depth",
                "Per-(project, chapter) subscriber queue depth (sampled every 10s).",
                labelnames=("project_id", "chapter_id"),
                registry=self._registry,
            )
        return self._queue_depth

    def _ensure_delivery_latency(self) -> Any:
        if self._delivery_latency is None and _PROM:
            self._delivery_latency = Histogram(
                "ws_event_delivery_latency_seconds",
                "Wall-clock latency from publish() to client recv (target <100ms p95).",
                buckets=_DELIVERY_LATENCY_BUCKETS,
                registry=self._registry,
            )
        return self._delivery_latency

    def _ensure_publishing_events(self) -> Any:
        if self._publishing_events is None and _PROM:
            self._publishing_events = Counter(
                "publishing_events_total",
                "V1.8 publishing-kind ProgressEvent count.",
                labelnames=("kind", "package", "success"),
                registry=self._registry,
            )
        return self._publishing_events

    def _ensure_publishing_duration(self) -> Any:
        if self._publishing_duration is None and _PROM:
            self._publishing_duration = Histogram(
                "publishing_pipeline_duration_seconds",
                "Wall-clock duration of L8 publishing operations (PDF/EPUB/TTS/cover).",
                labelnames=("kind", "package"),
                buckets=_PUBLISHING_DURATION_BUCKETS,
                registry=self._registry,
            )
        return self._publishing_duration

    def _ensure_quality_verdicts(self) -> Any:
        if self._quality_gate_verdicts is None and _PROM:
            self._quality_gate_verdicts = Counter(
                "quality_gate_verdicts_total",
                "L5 Evaluator verdicts by dimension.",
                labelnames=("verdict", "dimension"),
                registry=self._registry,
            )
        return self._quality_gate_verdicts

    def _ensure_l2_persistence(self) -> Any:
        if self._l2_persistence_duration is None and _PROM:
            self._l2_persistence_duration = Histogram(
                "l2_persistence_duration_seconds",
                "state.json read/write latency (L2 persistent adapter).",
                labelnames=("operation",),
                buckets=_L2_PERSISTENCE_BUCKETS,
                registry=self._registry,
            )
        return self._l2_persistence_duration

    def _ensure_l3_commit(self) -> Any:
        if self._l3_commit_duration is None and _PROM:
            self._l3_commit_duration = Histogram(
                "l3_commit_duration_seconds",
                "L3 workflow commit gate wall-clock duration (target p95 < 200ms).",
                labelnames=("outcome",),
                buckets=_L3_COMMIT_BUCKETS,
                registry=self._registry,
            )
        return self._l3_commit_duration

    def _ensure_redis_publish(self) -> Any:
        if self._redis_bus_publish is None and _PROM:
            self._redis_bus_publish = Counter(
                "redis_bus_publish_total",
                "RedisEventBus.publish() call count.",
                registry=self._registry,
            )
        return self._redis_bus_publish

    def _ensure_redis_subscribe(self) -> Any:
        if self._redis_bus_subscribe is None and _PROM:
            self._redis_bus_subscribe = Counter(
                "redis_bus_subscribe_total",
                "RedisEventBus.subscribe() call count.",
                registry=self._registry,
            )
        return self._redis_bus_subscribe

    def _ensure_cover_cache_hits(self) -> Any:
        if self._cover_cache_hits is None and _PROM:
            self._cover_cache_hits = Counter(
                "cover_cache_hits_total",
                "Cover fetcher short-circuited via the on-disk prompt cache.",
                registry=self._registry,
            )
        return self._cover_cache_hits

    def _ensure_cover_fetcher_calls(self) -> Any:
        if self._cover_fetcher_calls is None and _PROM:
            self._cover_fetcher_calls = Counter(
                "cover_fetcher_calls_total",
                "Cover fetcher total invocations (cache hit + miss).",
                registry=self._registry,
            )
        return self._cover_fetcher_calls

    # ---- public mutators ---------------------------------------------------

    def ws_events_emitted(self, kind: str) -> None:
        c = self._ensure_ws_events_emitted()
        if c is not None:
            try:
                c.labels(kind=str(kind)).inc()
            except Exception:  # noqa: BLE001 — metric must never crash caller
                pass

    def ws_events_delivered(self, kind: str, target: str) -> None:
        c = self._ensure_ws_events_delivered()
        if c is not None:
            try:
                c.labels(kind=str(kind), target=str(target)).inc()
            except Exception:  # noqa: BLE001
                pass

    def set_queue_depth(self, project_id: str, chapter_id: str, depth: int) -> None:
        g = self._ensure_queue_depth()
        if g is not None:
            try:
                g.labels(project_id=str(project_id), chapter_id=str(chapter_id)).set(float(depth))
            except Exception:  # noqa: BLE001
                pass

    def observe_delivery_latency(self, seconds: float) -> None:
        h = self._ensure_delivery_latency()
        if h is not None:
            try:
                h.observe(float(seconds))
            except Exception:  # noqa: BLE001
                pass

    def publishing_event(
        self, kind: str, package: str, success: bool,
    ) -> None:
        c = self._ensure_publishing_events()
        if c is not None:
            try:
                c.labels(
                    kind=str(kind),
                    package=str(package),
                    success="true" if success else "false",
                ).inc()
            except Exception:  # noqa: BLE001
                pass

    def observe_publishing_duration(
        self, kind: str, package: str, seconds: float,
    ) -> None:
        h = self._ensure_publishing_duration()
        if h is not None:
            try:
                h.labels(kind=str(kind), package=str(package)).observe(float(seconds))
            except Exception:  # noqa: BLE001
                pass

    def quality_verdict(self, verdict: str, dimension: str) -> None:
        c = self._ensure_quality_verdicts()
        if c is not None:
            try:
                c.labels(verdict=str(verdict), dimension=str(dimension)).inc()
            except Exception:  # noqa: BLE001
                pass

    def observe_l2_persistence(self, operation: str, seconds: float) -> None:
        h = self._ensure_l2_persistence()
        if h is not None:
            try:
                h.labels(operation=str(operation)).observe(float(seconds))
            except Exception:  # noqa: BLE001
                pass

    def observe_l3_commit(self, outcome: str, seconds: float) -> None:
        h = self._ensure_l3_commit()
        if h is not None:
            try:
                h.labels(outcome=str(outcome)).observe(float(seconds))
            except Exception:  # noqa: BLE001
                pass

    def redis_publish(self) -> None:
        c = self._ensure_redis_publish()
        if c is not None:
            try:
                c.inc()
            except Exception:  # noqa: BLE001
                pass

    def redis_subscribe(self) -> None:
        c = self._ensure_redis_subscribe()
        if c is not None:
            try:
                c.inc()
            except Exception:  # noqa: BLE001
                pass

    def cover_cache_hit(self) -> None:
        c = self._ensure_cover_cache_hits()
        if c is not None:
            try:
                c.inc()
            except Exception:  # noqa: BLE001
                pass

    def cover_fetcher_call(self) -> None:
        c = self._ensure_cover_fetcher_calls()
        if c is not None:
            try:
                c.inc()
            except Exception:  # noqa: BLE001
                pass

    # ---- rendering ---------------------------------------------------------

    def render(self) -> bytes:
        """Render the registry in Prometheus text exposition format."""
        if not _PROM or self._registry is None:
            return b""
        try:
            return generate_latest(self._registry)
        except Exception:  # noqa: BLE001
            return b""

    @property
    def content_type(self) -> str:
        return CONTENT_TYPE_LATEST

    @property
    def prometheus_available(self) -> bool:
        """Public predicate — tests use it to skip when prometheus_client missing."""
        return _PROM


# ---------------------------------------------------------------------------
# Module-level convenience — every accessor is opt-in via METRICS_ENABLED
# ---------------------------------------------------------------------------


def get_metrics_registry() -> MetricsRegistry:
    """Return the process-wide :class:`MetricsRegistry` singleton."""
    return MetricsRegistry.instance()


def _guard() -> MetricsRegistry | None:
    """Return the registry iff metrics are enabled and prom is importable.

    Every module-level helper below short-circuits when this returns
    ``None`` — keeping the disabled path zero-cost.
    """
    if not is_metrics_enabled():
        return None
    reg = get_metrics_registry()
    if not reg.prometheus_available:
        return None
    return reg


def record_ws_emit(kind: str) -> None:
    """Increment ``ws_events_emitted_total{kind=...}`` (opt-in)."""
    reg = _guard()
    if reg is not None:
        reg.ws_events_emitted(kind)


def record_ws_delivery(kind: str, target: str = "in-memory") -> None:
    """Increment ``ws_events_delivered_total{kind=...,target=...}`` (opt-in)."""
    reg = _guard()
    if reg is not None:
        reg.ws_events_delivered(kind, target)


def set_queue_depth(project_id: str, chapter_id: str, depth: int) -> None:
    """Set the ``ws_queue_depth{project_id,chapter_id}`` gauge (opt-in)."""
    reg = _guard()
    if reg is not None:
        reg.set_queue_depth(project_id, chapter_id, depth)


def record_delivery_latency(seconds: float) -> None:
    """Observe ``ws_event_delivery_latency_seconds`` (opt-in)."""
    reg = _guard()
    if reg is not None:
        reg.observe_delivery_latency(seconds)


def record_publishing_event(
    kind: str, package: str, success: bool,
) -> None:
    """Increment ``publishing_events_total{kind,package,success}`` (opt-in)."""
    reg = _guard()
    if reg is not None:
        reg.publishing_event(kind, package, success)


def record_publishing_duration(
    kind: str, package: str, seconds: float,
) -> None:
    """Observe ``publishing_pipeline_duration_seconds{kind,package}`` (opt-in)."""
    reg = _guard()
    if reg is not None:
        reg.observe_publishing_duration(kind, package, seconds)


def record_quality_verdict(verdict: str, dimension: str) -> None:
    """Increment ``quality_gate_verdicts_total{verdict,dimension}`` (opt-in)."""
    reg = _guard()
    if reg is not None:
        reg.quality_verdict(verdict, dimension)


def record_l2_persistence(operation: str, seconds: float) -> None:
    """Observe ``l2_persistence_duration_seconds{operation}`` (opt-in)."""
    reg = _guard()
    if reg is not None:
        reg.observe_l2_persistence(operation, seconds)


def record_commit_duration(outcome: str, seconds: float) -> None:
    """Observe ``l3_commit_duration_seconds{outcome}`` (opt-in)."""
    reg = _guard()
    if reg is not None:
        reg.observe_l3_commit(outcome, seconds)


def record_redis_publish() -> None:
    """Increment ``redis_bus_publish_total`` (opt-in)."""
    reg = _guard()
    if reg is not None:
        reg.redis_publish()


def record_redis_subscribe() -> None:
    """Increment ``redis_bus_subscribe_total`` (opt-in)."""
    reg = _guard()
    if reg is not None:
        reg.redis_subscribe()


def record_cover_cache_hit() -> None:
    """Increment ``cover_cache_hits_total`` (opt-in)."""
    reg = _guard()
    if reg is not None:
        reg.cover_cache_hit()


def record_cover_fetcher_call() -> None:
    """Increment ``cover_fetcher_calls_total`` (opt-in)."""
    reg = _guard()
    if reg is not None:
        reg.cover_fetcher_call()


def render_metrics_text() -> bytes:
    """Render the Prometheus exposition payload (always returns bytes)."""
    return get_metrics_registry().render()


__all__ = [
    "MetricsRegistry",
    "is_metrics_enabled",
    "metrics_token_configured",
    "check_metrics_token",
    "get_metrics_registry",
    "record_ws_emit",
    "record_ws_delivery",
    "set_queue_depth",
    "record_delivery_latency",
    "record_publishing_event",
    "record_publishing_duration",
    "record_quality_verdict",
    "record_l2_persistence",
    "record_commit_duration",
    "record_redis_publish",
    "record_redis_subscribe",
    "record_cover_cache_hit",
    "record_cover_fetcher_call",
    "render_metrics_text",
]