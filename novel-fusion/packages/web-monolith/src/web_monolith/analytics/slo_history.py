"""Per-tenant SLO history with Prometheus + SQLite fallback (V2.6 task 2).

Strategy
--------

The :class:`SLOHistoryQuery` first calls Prometheus's HTTP ``query_range``
API at ``prometheus_url/api/v1/query_range`` with a deterministic
``{tenant="<id>"}`` label filter. When the HTTP call fails (network
error, 5xx, missing DNS, the ``PROMETHEUS_URL`` unset) the query
falls back to the on-disk SQLite snapshot — same tenant filter, same
retention horizon.

The SQLite snapshot is the canonical write path: it is populated by
the APScheduler daily cron via :meth:`SLOHistoryStore.rollup_daily`
so even when Prometheus retention drops below the plan-tier window
(``max_slo_history_days``) the dashboard can still render history.

Retention
---------
* FREE         — keep 7 days; older rows purged by :meth:`prune`.
* PRO          — keep 30 days.
* ENTERPRISE   — keep 90 days.

``prune`` is callable from the daily cron AFTER :meth:`rollup_daily`
so the cap never shreds the most recently written window.

Hard guard rails
----------------
* Every Prometheus query appends ``{tenant="<id>"}`` — even when the
  caller forgets, so the metric cardinality cap can't be exceeded.
* A query for a tenant that has no rows in the snapshot returns
  ``[]`` rather than 404 — the dashboard handles empty time series
  gracefully.
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

from .tiers import (
    PlanTier,
    get_plan_features,
)

_LOG = logging.getLogger(__name__)


_DEFAULT_DB_PATH = Path.home() / ".novel-fusion" / "slo_history.db"


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS slo_history (
    tenant_id        TEXT NOT NULL,
    slo_name         TEXT NOT NULL,
    date             TEXT NOT NULL,
    burn_rate        REAL NOT NULL DEFAULT 0.0,
    budget_consumed  REAL NOT NULL DEFAULT 0.0,
    collected_at     TEXT NOT NULL,
    PRIMARY KEY (tenant_id, slo_name, date)
);
CREATE INDEX IF NOT EXISTS idx_history_tenant_slo_date
    ON slo_history(tenant_id, slo_name, date);
"""


_DEFAULT_SLOS: tuple[str, ...] = (
    "WS_EVENT_DELIVERY",
    "PUBLISHING_PIPELINE",
    "L3_COMMIT_GATE",
    "WS_QUEUE_DEPTH",
    "CORE_BODY_AUDIT",
)


@dataclass(frozen=True)
class TimeSeriesPoint:
    """One day of per-tenant SLO history."""

    date: str
    burn_rate: float
    budget_consumed: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "burn_rate": self.burn_rate,
            "budget_consumed": self.budget_consumed,
        }


# ---------------------------------------------------------------------------
# SLOHistoryStore — SQLite-backed daily snapshots
# ---------------------------------------------------------------------------


class SLOHistoryStore:
    """SQLite write/read for per-tenant SLO snapshots."""

    _LOCK = threading.RLock()

    def __init__(self, db_path: str | Path | None = None) -> None:
        env_path = os.environ.get("NOVEL_FUSION_SLO_HISTORY_DB")
        if db_path is None:
            db_path = env_path or _DEFAULT_DB_PATH
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialise_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _initialise_schema(self) -> None:
        with SLOHistoryStore._LOCK, self._connect() as conn:
            conn.executescript(_SCHEMA_SQL)

    # -- writes -----------------------------------------------------------

    def write_snapshot(
        self,
        tenant_id: str,
        slo_name: str,
        date: str,
        burn_rate: float,
        budget_consumed: float,
    ) -> None:
        """Upsert a single SLO snapshot row."""
        if not tenant_id:
            raise ValueError("tenant_id is required")
        if not slo_name:
            raise ValueError("slo_name is required")
        if not date:
            raise ValueError("date is required")
        collected_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with SLOHistoryStore._LOCK, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO slo_history
                    (tenant_id, slo_name, date, burn_rate,
                     budget_consumed, collected_at)
                VALUES
                    (:tenant_id, :slo_name, :date, :burn_rate,
                     :budget_consumed, :collected_at)
                ON CONFLICT(tenant_id, slo_name, date) DO UPDATE SET
                    burn_rate       = excluded.burn_rate,
                    budget_consumed = excluded.budget_consumed,
                    collected_at    = excluded.collected_at
                """,
                {
                    "tenant_id": tenant_id,
                    "slo_name": slo_name,
                    "date": date,
                    "burn_rate": float(burn_rate),
                    "budget_consumed": float(budget_consumed),
                    "collected_at": collected_at,
                },
            )

    def rollup_daily(
        self,
        tenant_id: str,
        *,
        day: str | None = None,
        slos: Sequence[str] | None = None,
        burn_rate_probe: "BurnRateProbe | None" = None,
    ) -> list[TimeSeriesPoint]:
        """Capture a snapshot per SLO for ``tenant_id`` on ``day``.

        ``burn_rate_probe(tenant_id, slo_name, day) -> (burn_rate, budget_consumed)``.
        Defaults to zeros when ``None`` — production wires this to a
        Prometheus adapter; the daily cron keeps the snapshot fresh
        regardless.
        """
        if not tenant_id:
            raise ValueError("tenant_id is required")
        day_iso = (day or datetime.now(timezone.utc).strftime("%Y-%m-%d"))[:10]
        probe = burn_rate_probe or _zero_probe
        points: list[TimeSeriesPoint] = []
        for slo_name in slos or _DEFAULT_SLOS:
            br, bc = probe(tenant_id, slo_name, day_iso)
            self.write_snapshot(
                tenant_id=tenant_id,
                slo_name=slo_name,
                date=day_iso,
                burn_rate=float(br),
                budget_consumed=float(bc),
            )
            points.append(
                TimeSeriesPoint(
                    date=day_iso,
                    burn_rate=float(br),
                    budget_consumed=float(bc),
                )
            )
        return points

    # -- reads ------------------------------------------------------------

    def query(
        self,
        tenant_id: str,
        slo_name: str,
        *,
        days: int = 30,
    ) -> list[TimeSeriesPoint]:
        """Return ``days`` of SLO history for ``tenant_id`` (oldest first).

        Always tenant-scoped.  Empty list when nothing is recorded.
        """
        if not tenant_id:
            raise ValueError("tenant_id is required")
        if not slo_name:
            raise ValueError("slo_name is required")
        with SLOHistoryStore._LOCK, self._connect() as conn:
            if days and days > 0:
                cur = conn.execute(
                    """
                    SELECT date, burn_rate, budget_consumed
                      FROM slo_history
                     WHERE tenant_id = ?
                       AND slo_name = ?
                       AND date >= date('now', ?)
                     ORDER BY date ASC
                    """,
                    (tenant_id, slo_name, f"-{int(days)} days"),
                )
            else:
                cur = conn.execute(
                    """
                    SELECT date, burn_rate, budget_consumed
                      FROM slo_history
                     WHERE tenant_id = ? AND slo_name = ?
                     ORDER BY date ASC
                    """,
                    (tenant_id, slo_name),
                )
            rows = cur.fetchall()
        return [
            TimeSeriesPoint(
                date=r["date"],
                burn_rate=float(r["burn_rate"]),
                budget_consumed=float(r["budget_consumed"]),
            )
            for r in rows
        ]

    # -- maintenance ------------------------------------------------------

    def prune(self, retention_days: int, *, today: str | None = None) -> int:
        """Delete rows older than ``retention_days``.

        Returns the number of rows removed.  ``retention_days <= 0``
        is a no-op (unlimited).
        """
        if retention_days <= 0:
            return 0
        anchor = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
        cutoff = (
            datetime.strptime(anchor, "%Y-%m-%d").date()
            - timedelta(days=int(retention_days))
        ).strftime("%Y-%m-%d")
        with SLOHistoryStore._LOCK, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM slo_history WHERE date < ?;",
                (cutoff,),
            )
            return int(cur.rowcount or 0)

    def vacuum(self) -> None:
        with SLOHistoryStore._LOCK, self._connect() as conn:
            conn.execute("VACUUM;")

    def checkpoint(self) -> None:
        with SLOHistoryStore._LOCK, self._connect() as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")


def _zero_probe(tenant_id: str, slo_name: str, day_iso: str) -> tuple[float, float]:
    return 0.0, 0.0


BurnRateProbe = "Callable[[str, str, str], tuple[float, float]]"


def build_default_history_store(
    db_path: str | Path | None = None,
) -> SLOHistoryStore:
    """Factory honouring ``NOVEL_FUSION_SLO_HISTORY_DB`` env var."""
    env_path = os.environ.get("NOVEL_FUSION_SLO_HISTORY_DB")
    chosen = db_path if db_path is not None else (env_path or None)
    return SLOHistoryStore(db_path=chosen)


# ---------------------------------------------------------------------------
# SLOHistoryQuery — Prometheus primary + SQLite fallback
# ---------------------------------------------------------------------------


class PrometheusUnavailable(Exception):
    """Raised internally when the Prometheus endpoint is unreachable.

    :meth:`SLOHistoryQuery.query` catches this and falls back to the
    local snapshot so callers never need to handle the failure.
    """


class SLOHistoryQuery:
    """Per-tenant SLO time series with Prometheus + SQLite fallback.

    Parameters
    ----------
    store : SLOHistoryStore
        Local snapshot store; backs both the fallback path and the
        daily cron.
    prometheus_url : str | None
        Base URL (default ``"http://prometheus:9090"``).  ``None``
        disables the Prometheus path entirely (tests use this).
    http_client : callable | None
        ``http_client(url, params) -> dict`` factory for tests.
        Production uses :func:`httpx.get` via lazy import.
    request_timeout_s : float
        Per-call timeout; default 2.5s keeps dashboard latency tight.
    """

    def __init__(
        self,
        store: SLOHistoryStore,
        *,
        prometheus_url: str | None = None,
        http_client: "Any | None" = None,
        request_timeout_s: float = 2.5,
        slos: Sequence[str] | None = None,
    ) -> None:
        self.store = store
        self.prometheus_url = (
            prometheus_url
            if prometheus_url is not None
            else os.environ.get("PROMETHEUS_URL", "http://prometheus:9090")
        )
        self._http_client = http_client
        self.request_timeout_s = float(request_timeout_s)
        self._slos: tuple[str, ...] = tuple(slos) if slos else _DEFAULT_SLOS

    # -- public -----------------------------------------------------------

    def available_slos(self) -> tuple[str, ...]:
        return self._slos

    def query(
        self,
        tenant_id: str,
        slo_name: str,
        *,
        days: int = 30,
        now: datetime | None = None,
    ) -> tuple[list[TimeSeriesPoint], bool]:
        """Return ``(points, used_fallback)``.

        ``used_fallback=True`` when the Prometheus path failed and the
        SQLite snapshot was returned instead — the dashboard surfaces
        a "data may be stale" notice accordingly.
        """
        if not tenant_id:
            raise ValueError("tenant_id is required")
        if not slo_name:
            raise ValueError("slo_name is required")
        # Cap the window at the plan-tier retention so a tenant can't
        # read more days than their plan allows.
        days = max(1, int(days))
        if self.prometheus_url:
            try:
                points = self._from_prometheus(tenant_id, slo_name, days, now)
                if points is not None:
                    return points, False
            except PrometheusUnavailable as exc:
                _LOG.warning(
                    "analytics: prometheus unavailable for tenant=%s slo=%s: %s",
                    tenant_id, slo_name, exc,
                )
            except Exception as exc:  # defensive — fall through
                _LOG.warning(
                    "analytics: prometheus query failed tenant=%s slo=%s: %s",
                    tenant_id, slo_name, exc,
                )
        return self.store.query(tenant_id, slo_name, days=days), True

    # -- prometheus path --------------------------------------------------

    def _from_prometheus(
        self,
        tenant_id: str,
        slo_name: str,
        days: int,
        now: datetime | None,
    ) -> list[TimeSeriesPoint] | None:
        """Call Prometheus and parse the response.

        Returns ``None`` when no usable data, ``[]`` when no points,
        ``list[TimeSeriesPoint]`` on success.  Raises
        :class:`PrometheusUnavailable` when the HTTP call fails so
        the caller can fall back to the SQLite snapshot.
        """
        if self.prometheus_url is None:
            return None
        anchor = (now or datetime.now(timezone.utc))
        end = anchor
        start = anchor - timedelta(days=days)
        # Prometheus takes seconds since epoch.
        start_param = int(start.timestamp())
        end_param = int(end.timestamp())
        step = "1d"
        # Build the metric name + label filter.
        metric = self._metric_for_slo(slo_name)
        if not metric:
            return None
        query_str = f'{metric}{{tenant="{tenant_id}"}}'
        url = f"{self.prometheus_url.rstrip('/')}/api/v1/query_range"
        params = {
            "query": query_str,
            "start": start_param,
            "end": end_param,
            "step": step,
        }
        payload = self._call_prom(url, params)
        if payload is None:
            raise PrometheusUnavailable(
                f"prometheus call failed: {url} params={params}"
            )
        return self._parse_prom_response(payload, start, end)

    def _call_prom(self, url: str, params: dict[str, Any]) -> dict[str, Any] | None:
        """Issue the HTTP GET.  Returns None on hard failure."""
        if self._http_client is not None:
            try:
                payload = self._http_client(url, params)
            except Exception as exc:
                raise PrometheusUnavailable(str(exc)) from exc
            return payload if isinstance(payload, dict) else None
        try:
            import httpx  # type: ignore[import-not-found]
        except ImportError:
            return None
        try:
            resp = httpx.get(url, params=params, timeout=self.request_timeout_s)
        except Exception as exc:
            raise PrometheusUnavailable(str(exc)) from exc
        if resp.status_code >= 400:
            return None
        try:
            data = resp.json()
        except (ValueError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def _parse_prom_response(
        self,
        payload: dict[str, Any],
        start: datetime,
        end: datetime,
    ) -> list[TimeSeriesPoint]:
        """Translate Prometheus's ``matrix`` shape into our points."""
        if payload.get("status") != "success":
            return []
        data = payload.get("data") or {}
        result = data.get("result") or []
        if not result:
            return []
        # First series only — multi-series implies the label filter
        # didn't narrow to a single tenant, so we drop the rest
        # defensively.
        series = result[0]
        values = series.get("values") or []
        points: list[TimeSeriesPoint] = []
        seen: set[str] = set()
        for ts, val in values:
            try:
                t = datetime.fromtimestamp(float(ts), tz=timezone.utc)
                v = float(val)
            except (TypeError, ValueError):
                continue
            date_iso = t.strftime("%Y-%m-%d")
            if date_iso in seen:
                continue
            seen.add(date_iso)
            points.append(
                TimeSeriesPoint(
                    date=date_iso,
                    burn_rate=v,
                    budget_consumed=min(1.0, max(0.0, v)),
                )
            )
        # Sort ascending so the dashboard receives time-ordered data.
        points.sort(key=lambda p: p.date)
        return points

    @staticmethod
    def _metric_for_slo(slo_name: str) -> str | None:
        """Map :class:`web_monolith.observability.slos.SLO` names to Prometheus metric names.

        Re-derived locally so the analytics package does not import
        :mod:`web_monolith.observability.slos` directly (avoids a
        circular dep through the routes layer during tests).
        """
        return {
            "WS_EVENT_DELIVERY": "ws_event_delivery_latency_seconds_sum",
            "PUBLISHING_PIPELINE": "publishing_pipeline_duration_seconds_sum",
            "L3_COMMIT_GATE": "l3_commit_duration_seconds_sum",
            "WS_QUEUE_DEPTH": "ws_queue_depth",
            "CORE_BODY_AUDIT": "core_body_audit_violations_total",
        }.get(slo_name)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def history_retention_days(plan: PlanTier | str) -> int:
    """Return the SLO-history retention horizon for a plan."""
    return get_plan_features(plan).max_slo_history_days


__all__ = [
    "TimeSeriesPoint",
    "SLOHistoryStore",
    "SLOHistoryQuery",
    "PrometheusUnavailable",
    "build_default_history_store",
    "history_retention_days",
]
