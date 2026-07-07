"""Task 5.4 — Snapshot endpoints.

Endpoints
---------

* ``POST   /projects/{pid}/chapters/{cid}/snapshot``
              Capture a new snapshot for ``{pid}/{cid}``.
* ``GET    /projects/{pid}/chapters/{cid}/snapshots``
              List snapshots for ``{pid}/{cid}`` (or all in the project
              when ``cid`` is missing — `route-discovery friendly`).
* ``POST   /projects/{pid}/snapshots/{sid}/rollback``
              Roll ``{pid}`` back to snapshot ``{sid}``.  Returns
              :class:`RollbackResult` with the list of touched truth
              files so the caller can log/diff what was restored.
* ``DELETE /projects/{pid}/snapshots/{sid}``
              Delete a snapshot file.  404 if missing.
* ``GET    /snapshots/diff?project_id=...&a=...&b=...``
              Compute :class:`SnapshotDiff` between two snapshots.

All endpoints obey the multi-tenant scope set by ``TenantMiddleware``;
``request.state.tenant_id`` is forwarded to ``SnapshotService`` so the
underlying directory layout stays tenant-scoped.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from ..auth import User, require_auth
from ..deps import get_memory
from ..schemas_snapshots import (
    ChapterSnapshot,
    RollbackResult,
    SnapshotCreateRequest,
    SnapshotDiff,
)
from ..services.snapshots import SnapshotService

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/projects", tags=["状态快照"])


# ---------------------------------------------------------------------------
# Service accessor — the service is per-project-tree, so we cache it on
# app.state and let tests monkey-patch ``app.state.snapshots`` to swap
# the storage root.
# ---------------------------------------------------------------------------

def _get_snapshot_service(request: Request, memory: Any = Depends(get_memory)) -> SnapshotService:
    svc = getattr(request.app.state, "snapshots", None)
    if svc is None:
        svc = SnapshotService(memory=memory)
        request.app.state.snapshots = svc
    # Always refresh the memory adapter in case tests swapped ``app.state.memory``
    # after the service was constructed.
    svc._memory = memory
    return svc


def _tenant_id(request: Request) -> str:
    """Resolve the current tenant id — defaults to ``"default"`` when
    the middleware was bypassed (e.g. in unit tests using TestClient
    with no real ASGI middleware enabled)."""
    from ..tenancy import DEFAULT_TENANT_ID
    return getattr(request.state, "tenant_id", None) or DEFAULT_TENANT_ID


# ---------------------------------------------------------------------------
# POST /projects/{pid}/chapters/{cid}/snapshot
# ---------------------------------------------------------------------------

@router.post(
    "/{project_id}/chapters/{chapter_id}/snapshot",
    response_model=ChapterSnapshot,
    status_code=status.HTTP_201_CREATED,
    summary="捕获章节快照",
    description=(
        "为指定项目/章节创建一个全量快照（章节正文 + 工作流状态 + 7 个"
        "真相文件 + 元信息）。快照落盘到 "
        "``<projects_root>/<tenant>/<project>/snapshots/<id>.json``。"
    ),
)
def capture_chapter_snapshot(
    project_id: str,
    chapter_id: str,
    payload: SnapshotCreateRequest | None = None,
    request: Request = None,  # type: ignore[assignment]
    memory: Any = Depends(get_memory),
    _user: User = Depends(require_auth),
) -> ChapterSnapshot:
    project = memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目 '{project_id}' 不存在",
        )
    reason = (payload.reason if payload is not None else "manual") or "manual"
    svc = _get_snapshot_service(request, memory)
    snap = svc.capture(project_id, chapter_id, reason=reason, tenant_id=_tenant_id(request))
    return snap


# ---------------------------------------------------------------------------
# GET /projects/{pid}/chapters/{cid}/snapshots
# ---------------------------------------------------------------------------

@router.get(
    "/{project_id}/chapters/{chapter_id}/snapshots",
    response_model=list[ChapterSnapshot],
    summary="列出章节快照",
    description="返回指定章节的快照，按 created_at 倒序（最新优先）。",
)
def list_chapter_snapshots(
    project_id: str,
    chapter_id: str,
    request: Request,
    memory: Any = Depends(get_memory),
    _user: User = Depends(require_auth),
) -> list[ChapterSnapshot]:
    project = memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目 '{project_id}' 不存在",
        )
    svc = _get_snapshot_service(request, memory)
    return svc.list_snapshots(project_id, chapter_id=chapter_id, tenant_id=_tenant_id(request))


# Also expose the project-wide listing because the spec allows the
# ``chapter_id`` segment to be omitted.  We do this in two routes so the
# OpenAPI tree stays self-documenting.
@router.get(
    "/{project_id}/snapshots",
    response_model=list[ChapterSnapshot],
    summary="列出项目全部快照",
    description="返回项目下所有章节的快照（与 ``/chapters/{cid}/snapshots`` 同语义但 chapter 维度不限）。",
)
def list_project_snapshots(
    project_id: str,
    request: Request,
    memory: Any = Depends(get_memory),
    _user: User = Depends(require_auth),
) -> list[ChapterSnapshot]:
    project = memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目 '{project_id}' 不存在",
        )
    svc = _get_snapshot_service(request, memory)
    return svc.list_snapshots(project_id, chapter_id=None, tenant_id=_tenant_id(request))


# ---------------------------------------------------------------------------
# POST /projects/{pid}/snapshots/{sid}/rollback
# ---------------------------------------------------------------------------

@router.post(
    "/{project_id}/snapshots/{snapshot_id}/rollback",
    response_model=RollbackResult,
    status_code=status.HTTP_200_OK,
    summary="回滚到指定快照",
    description=(
        "把项目下指定快照恢复 — 重写章节正文 + 工作流状态 + 全部 7 个真相文件。"
        "返回 ``RollbackResult`` 列出被恢复的文件名以便审计与 diff。"
    ),
)
def rollback_snapshot(
    project_id: str,
    snapshot_id: str,
    request: Request,
    memory: Any = Depends(get_memory),
    _user: User = Depends(require_auth),
) -> RollbackResult:
    project = memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目 '{project_id}' 不存在",
        )
    svc = _get_snapshot_service(request, memory)
    try:
        return svc.rollback(project_id, snapshot_id, tenant_id=_tenant_id(request))
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


# ---------------------------------------------------------------------------
# DELETE /projects/{pid}/snapshots/{sid}
# ---------------------------------------------------------------------------

@router.delete(
    "/{project_id}/snapshots/{snapshot_id}",
    status_code=status.HTTP_200_OK,
    summary="删除快照",
    description="按 ID 删除一个快照文件。返回 ``{success}`` 便于前端确认。",
)
def delete_snapshot(
    project_id: str,
    snapshot_id: str,
    request: Request,
    memory: Any = Depends(get_memory),
    _user: User = Depends(require_auth),
) -> dict:
    project = memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目 '{project_id}' 不存在",
        )
    svc = _get_snapshot_service(request, memory)
    ok = svc.delete_snapshot(project_id, snapshot_id, tenant_id=_tenant_id(request))
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"快照 '{snapshot_id}' 不存在",
        )
    return {"success": True, "snapshot_id": snapshot_id}


# ---------------------------------------------------------------------------
# GET /snapshots/diff?a=...&b=...
# ---------------------------------------------------------------------------

diff_router = APIRouter(prefix="/snapshots", tags=["状态快照"])


@diff_router.get(
    "/diff",
    response_model=SnapshotDiff,
    summary="对比两个快照",
    description=(
        "对同一项目下的两个快照做结构化 diff — 返回正文字符差异、变化的真相文件、"
        "以及伏笔条目（pending_hooks）的逐条前后对比。"
    ),
)
def diff_snapshots(
    project_id: str = Query(..., min_length=1, description="项目ID"),
    a: str = Query(..., min_length=1, description="左侧快照ID (snapshot_a)"),
    b: str = Query(..., min_length=1, description="右侧快照ID (snapshot_b)"),
    request: Request = None,  # type: ignore[assignment]
    memory: Any = Depends(get_memory),
    _user: User = Depends(require_auth),
) -> SnapshotDiff:
    svc = _get_snapshot_service(request, memory)
    try:
        return svc.diff(project_id, a, b, tenant_id=_tenant_id(request))
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
