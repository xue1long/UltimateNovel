"""Per-tenant analytics routes for V2.6 task 2.

Four endpoints, all tenant-scoped via ``request.state.tenant_id``:

* ``GET  /analytics/usage?days=30``  — return the tenant's usage
                                        snapshot history.
* ``GET  /analytics/slo-history/{slo_name}?days=30``
                                      — return per-tenant SLO time
                                        series (Prometheus first,
                                        SQLite fallback).
* ``GET  /analytics/dashboard-config``
                                      — return the tenant's plan-tier
                                        feature bundle so the SPA
                                        knows which panels to render.
* ``POST /analytics/export/csv?type=usage|slo``
                                      — CSV export, gated by
                                        :class:`PlanFeatures.export_csv`
                                        and rate-limited to 10 calls
                                        per hour per tenant.

Cross-tenant guard rails
------------------------
Every handler reads ``request.state.tenant_id`` and refuses to serve
when the middleware didn't resolve a tenant.  The Prometheus path
appends ``{tenant="<id>"}``; the SQLite path is parameterised on
``tenant_id`` — both independent layers enforce the same scope.

CSV rate limiting
-----------------
A process-local token bucket keyed by tenant id (``max 10 / hour``)
guards :func:`export_csv` so a single tenant cannot fan out exports
in a tight loop.  The bucket is process-local (matching the existing
V2.1 quota-checker pattern) so production can swap in a Redis-backed
limiter without changing the route surface.
"""
from __future__ import annotations

import csv
import io
import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from ..analytics import (
    SLOHistoryQuery,
    SLOHistoryStore,
    Usage,
    UsageCollector,
    get_plan_features,
    plan_to_dict,
)
from ..analytics.slo_history import build_default_history_store
from ..analytics.usage_collector import build_default_usage_collector
from ..analytics.tiers import is_unlimited
from ..deps import get_memory, get_quality_gate
from ..schemas_analytics import BookAudit, TokenUsageStats
from ..services.analytics import compute_book_audit, get_token_usage
from ..tenancy.deps import current_tenant, require_tenant

_LOG = logging.getLogger(__name__)


router = APIRouter(prefix="/analytics", tags=["analytics"])


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------


class UsageResponse(BaseModel):
    """Wire-shape returned by ``/analytics/usage``."""

    model_config = ConfigDict(extra="forbid")

    tenant_id: str
    plan: str
    days: int
    items: list[Usage]


class SLOTimeSeriesResponse(BaseModel):
    """Wire-shape returned by ``/analytics/slo-history/{slo_name}``."""

    model_config = ConfigDict(extra="forbid")

    tenant_id: str
    slo_name: str
    days: int
    used_fallback: bool
    points: list[dict[str, Any]]


class DashboardConfigResponse(BaseModel):
    """Wire-shape returned by ``/analytics/dashboard-config``.

    Mirrors :func:`plan_to_dict` plus a list of canonical SLOs so the
    SPA can lay out the dashboard before the history endpoint
    resolves.
    """

    model_config = ConfigDict(extra="forbid")

    tenant_id: str
    plan: str
    max_dashboard_panels: int
    max_slo_history_days: int
    max_custom_queries_per_day: int
    export_csv: bool
    real_time_stream: bool
    available_slos: list[str]


# ---------------------------------------------------------------------------
# Singleton wiring (per-process)
# ---------------------------------------------------------------------------


_USAGE_LOCK = threading.RLock()
_HISTORY_LOCK = threading.RLock()
_RATE_LOCK = threading.RLock()


_USAGE_COLLECTOR: UsageCollector | None = None
_HISTORY_STORE: SLOHistoryStore | None = None
_HISTORY_QUERY: SLOHistoryQuery | None = None
_RATE_BUCKETS: dict[str, list[float]] = {}


def _get_usage_collector() -> UsageCollector:
    global _USAGE_COLLECTOR
    with _USAGE_LOCK:
        if _USAGE_COLLECTOR is None:
            existing = getattr(
                _get_usage_collector, "_app_state", None,
            )
            _USAGE_COLLECTOR = build_default_usage_collector()
        return _USAGE_COLLECTOR


def _get_history_store() -> SLOHistoryStore:
    global _HISTORY_STORE
    with _HISTORY_LOCK:
        if _HISTORY_STORE is None:
            _HISTORY_STORE = build_default_history_store()
        return _HISTORY_STORE


def _get_history_query() -> SLOHistoryQuery:
    global _HISTORY_QUERY
    with _HISTORY_LOCK:
        if _HISTORY_QUERY is None:
            _HISTORY_QUERY = SLOHistoryQuery(_get_history_store())
        return _HISTORY_QUERY


def set_analytics_collector(collector: UsageCollector | None) -> None:
    """Test helper — swap the global usage collector."""
    global _USAGE_COLLECTOR
    with _USAGE_LOCK:
        _USAGE_COLLECTOR = collector


def set_history_query(query: SLOHistoryQuery | None) -> None:
    """Test helper — swap the global history query."""
    global _HISTORY_QUERY
    with _HISTORY_LOCK:
        _HISTORY_QUERY = query


# ---------------------------------------------------------------------------
# Rate limiting — 10 CSV exports per tenant per hour
# ---------------------------------------------------------------------------


_CSV_LIMIT = 10
_CSV_WINDOW_S = 60 * 60  # 1 hour


def _consume_csv_token(tenant_id: str) -> tuple[bool, datetime]:
    """Return ``(allowed, retry_after)``.

    Token-bucket semantics: the bucket holds up to ``_CSV_LIMIT``
    timestamps; each call appends the current epoch timestamp and
    drops entries older than ``_CSV_WINDOW_S``.  Refill is
    ``min(remaining + elapsed/3600, _CSV_LIMIT)`` rounded down.
    """
    now = time.time()
    retry_after = datetime.now(timezone.utc)
    with _RATE_LOCK:
        bucket = _RATE_BUCKETS.setdefault(tenant_id, [])
        # Drop expired tokens.
        cutoff = now - _CSV_WINDOW_S
        bucket[:] = [t for t in bucket if t >= cutoff]
        if len(bucket) < _CSV_LIMIT:
            bucket.append(now)
            return True, retry_after
        # Over the limit — compute retry_after from the oldest entry.
        oldest = bucket[0]
        wait = (oldest + _CSV_WINDOW_S) - now
        retry_after = datetime.fromtimestamp(
            oldest + _CSV_WINDOW_S, tz=timezone.utc,
        )
        return False, retry_after


def reset_rate_limiters() -> None:
    """Test helper — wipe every tenant's token bucket."""
    with _RATE_LOCK:
        _RATE_BUCKETS.clear()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


def _tenant_from_request(request: Request) -> tuple[str, Any]:
    """Resolve the tenant off ``request.state`` for analytics endpoints.

    Uses :func:`require_tenant` semantics by hand so we can pluck the
    tenant + id without re-raising the FastAPI machinery.
    """
    state = getattr(request, "state", None)
    tenant = None
    if state is not None:
        if isinstance(state, dict):
            tenant = state.get("tenant")
            tenant_id = state.get("tenant_id")
        else:
            tenant = getattr(state, "tenant", None)
            tenant_id = getattr(state, "tenant_id", None)
    if tenant is None:
        # Fallback to the deps helper for tests that build a Request
        # without going through the middleware.
        tenant = current_tenant(request)
        tenant_id = getattr(tenant, "id", None) if tenant is not None else None
    if tenant is None or not getattr(tenant, "id", None):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "TENANT_REQUIRED", "message": "no tenant attached"},
        )
    return str(tenant.id), tenant


@router.get(
    "/usage",
    response_model=UsageResponse,
    summary="Per-tenant usage history (LLM calls / storage / chapters / published runs).",
)
def usage(
    request: Request,
    days: int = Query(30, ge=1, le=365),
) -> UsageResponse:
    """Return the tenant's daily-aggregated usage for the last ``days``."""
    tenant_id, tenant = _tenant_from_request(request)
    features = get_plan_features(tenant.plan)
    # Cap the requested window at the plan's SLO history horizon —
    # a tenant can't request more retention than they pay for.
    days = min(days, features.max_slo_history_days)
    collector = _get_usage_collector()
    rows = collector.query(tenant_id, days=days)
    return UsageResponse(
        tenant_id=tenant_id,
        plan=str(tenant.plan.value if hasattr(tenant.plan, "value") else tenant.plan),
        days=days,
        items=rows,
    )


@router.get(
    "/slo-history/{slo_name}",
    response_model=SLOTimeSeriesResponse,
    summary="Per-tenant SLO history (Prometheus + SQLite fallback).",
)
def slo_history(
    request: Request,
    slo_name: str,
    days: int = Query(30, ge=1, le=365),
) -> SLOTimeSeriesResponse:
    """Return ``days`` of SLO time series for the tenant."""
    tenant_id, tenant = _tenant_from_request(request)
    features = get_plan_features(tenant.plan)
    days = min(days, features.max_slo_history_days)
    query_engine = _get_history_query()
    available = set(query_engine.available_slos())
    if available and slo_name not in available:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "SLO_UNKNOWN",
                "message": f"unknown SLO {slo_name!r}",
                "available": sorted(available),
            },
        )
    points, used_fallback = query_engine.query(tenant_id, slo_name, days=days)
    return SLOTimeSeriesResponse(
        tenant_id=tenant_id,
        slo_name=slo_name,
        days=days,
        used_fallback=used_fallback,
        points=[p.to_dict() for p in points],
    )


@router.get(
    "/dashboard-config",
    response_model=DashboardConfigResponse,
    summary="Plan-tier-specific dashboard configuration for the tenant.",
)
def dashboard_config(request: Request) -> DashboardConfigResponse:
    """Return the dashboard layout envelope for the tenant's plan."""
    tenant_id, tenant = _tenant_from_request(request)
    features = get_plan_features(tenant.plan)
    return DashboardConfigResponse(
        tenant_id=tenant_id,
        plan=str(tenant.plan.value if hasattr(tenant.plan, "value") else tenant.plan),
        max_dashboard_panels=features.max_dashboard_panels,
        max_slo_history_days=features.max_slo_history_days,
        max_custom_queries_per_day=features.max_custom_queries_per_day,
        export_csv=features.export_csv,
        real_time_stream=features.real_time_stream,
        available_slos=list(_get_history_query().available_slos()),
    )


@router.post(
    "/export/csv",
    summary="CSV export of tenant usage or SLO data (gated by plan + rate limited).",
)
def export_csv(
    request: Request,
    type: str = Query("usage", pattern="^(usage|slo)$"),
    days: int = Query(30, ge=1, le=365),
    slo_name: str | None = Query(
        None, description="Required when type=slo"
    ),
):
    """Stream a CSV download to the client.

    403 when the plan forbids CSV export.
    429 when the tenant exceeds 10 exports per hour.
    400 when ``type=slo`` is requested without ``slo_name``.
    """
    tenant_id, tenant = _tenant_from_request(request)
    features = get_plan_features(tenant.plan)
    if not features.export_csv:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "CSV_EXPORT_FORBIDDEN",
                "message": "CSV export is not available on this plan",
            },
        )
    allowed, retry_after = _consume_csv_token(tenant_id)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "EXPORT_RATE_LIMITED",
                "message": "CSV export rate limit (10/hour) exceeded",
                "retry_after": retry_after.isoformat(),
            },
        )
    days = min(days, features.max_slo_history_days)
    if type == "slo":
        if not slo_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "SLO_NAME_REQUIRED",
                    "message": "slo_name query param is required when type=slo",
                },
            )
        query_engine = _get_history_query()
        points, used_fallback = query_engine.query(tenant_id, slo_name, days=days)
        rows = ([p.to_dict() | {"slo_name": slo_name, "tenant_id": tenant_id}
                 for p in points])
        buffer = _render_csv(
            rows,
            headers=("tenant_id", "slo_name", "date",
                     "burn_rate", "budget_consumed"),
        )
    else:
        rows = _get_usage_collector().query(tenant_id, days=days)
        items = [
            {
                "tenant_id": row.tenant_id,
                "date": row.date,
                "llm_calls": row.llm_calls,
                "storage_bytes": row.storage_bytes,
                "chapters": row.chapters,
                "published_runs": row.published_runs,
            }
            for row in rows
        ]
        buffer = _render_csv(
            items,
            headers=("tenant_id", "date", "llm_calls",
                     "storage_bytes", "chapters", "published_runs"),
        )
    from fastapi.responses import PlainTextResponse
    headers = {
        "Content-Disposition": (
            f'attachment; filename="analytics-{type}-{tenant_id}.csv"'
        ),
        "X-Analytics-Used-Fallback": (
            "1" if type == "slo" and used_fallback else "0"
        ),
    }
    return PlainTextResponse(
        buffer,
        media_type="text/csv",
        headers=headers,
    )


def _render_csv(rows: Iterable[dict[str, Any]], *, headers: tuple[str, ...]) -> str:
    """Render an iterable of dicts as a CSV string.

    Uses :mod:`csv` to handle quoting / escaping consistently.
    """
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(list(headers))
    for row in rows:
        writer.writerow([row.get(h, "") for h in headers])
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Task 5.5 — 书籍级分析仪表板 (Analytics Dashboard)
# ---------------------------------------------------------------------------
#
# 两条新路由与既有 /analytics/* 共用同一 router (prefix="/analytics")，不
# 替换任何已有端点；签名为 GET + path param，调用 :func:`compute_book_audit`
# 与 :func:`get_token_usage` 完成聚合。Project 不存在时返回 404 而非
# 200 + 空数据，避免误把"项目名错"当成"空项目"。
# ---------------------------------------------------------------------------


@router.get(
    "/audit/{project_id}",
    response_model=BookAudit,
    summary="书籍级审计 — 合格率 / 高频违规 / 章节排行 / AIGC 趋势",
    tags=["analytics"],
)
def book_audit(
    project_id: str,
    memory=Depends(get_memory),
    quality_gate=Depends(get_quality_gate),
) -> BookAudit:
    """聚合书籍级审计统计 (Task 5.5)。

    来源：
    * ``memory.list_chapters`` — 章节总数 / committed 数
    * ``quality_gate.get_verdict`` — 每章裁定与维度分
    * ``AigcDetector.get_history`` — AIGC 趋势
    """
    project = memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "PROJECT_NOT_FOUND",
                "message": f"项目 {project_id!r} 不存在",
            },
        )
    return compute_book_audit(
        project_id=project_id,
        memory=memory,
        quality_gate=quality_gate,
    )


@router.get(
    "/tokens/{project_id}",
    response_model=TokenUsageStats,
    summary="Token 用量聚合 — 按章节 / 模型分类 / 提供商",
    tags=["analytics"],
)
def token_usage(
    project_id: str,
    memory=Depends(get_memory),
) -> TokenUsageStats:
    """聚合书籍级 Token 用量 (Task 5.5)。

    缺失 usage_log.json 时返回零骨架而不报错，确保仪表板始终可渲染。
    """
    project = memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "PROJECT_NOT_FOUND",
                "message": f"项目 {project_id!r} 不存在",
            },
        )
    return get_token_usage(project_id=project_id, memory=memory)


__all__ = [
    "router",
    "UsageResponse",
    "SLOTimeSeriesResponse",
    "DashboardConfigResponse",
    "set_analytics_collector",
    "set_history_query",
    "reset_rate_limiters",
    "_CSV_LIMIT",
    "_CSV_WINDOW_S",
]
