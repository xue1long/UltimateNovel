"""/projects/{pid}/fanfic — Task 5.1 同人系统端点。

提供四种创作模式 (canon / au / ooc / cp) 的配置 + 一致性检查：

* ``POST /projects/{pid}/fanfic/config``       — 保存 / 覆盖 FanficConfig
* ``GET  /projects/{pid}/fanfic/config``       — 查询已持久化的 FanficConfig
* ``PUT  /projects/{pid}/fanfic/config``       — 更新（与 POST 等价；保留语义对称）
* ``POST /projects/{pid}/fanfic/check``        — 对单章节做一致性检查
* ``POST /projects/{pid}/fanfic/auto-canon``   — 从 parent_canon 生成 fanfic_canon 草案
* ``POST /projects/{pid}/fanfic/info-boundary``— 对比 fanfic_canon vs parent_canon 产出边界规则

FastAPI 提示：本文件中所有端点都显式把 ``Request`` 标注为 ``fastapi.Request``；
其它依赖通过 ``Depends(...)`` 注入并放在带默认值的位置，避免 FastAPI 把
``request`` 当成 query 参数解析（422 的经典坑）。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from ..deps import get_llm, get_memory
from ..schemas_fanfic import FanficCheckResult, FanficConfig, FanficMode
from ..services.fanfic import FanficService


router = APIRouter(prefix="/projects", tags=["同人系统"])


# ---------------------------------------------------------------------------
# 路由层请求模型
# ---------------------------------------------------------------------------

class _RouteModel(BaseModel):
    """所有路由层 model — 禁用多余字段。"""

    model_config = ConfigDict(extra="forbid")


class FanficCheckRequest(_RouteModel):
    """``POST /projects/{pid}/fanfic/check`` 请求体。"""

    chapter_id: str = Field(..., min_length=1, max_length=64, description="章节 ID")
    chapter_text: str = Field("", description="章节正文（Markdown）")


class AutoCanonRequest(_RouteModel):
    """``POST /projects/{pid}/fanfic/auto-canon`` 请求体。"""

    parent_canon_md: str = Field("", description="原作设定（可选；不传则使用已持久化的 parent_canon_md）")
    mode: FanficMode = Field(FanficMode.AU, description="同人模式：canon/au/ooc/cp")
    use_llm: bool = Field(False, description="是否调用 L1 适配器精炼草案（默认走本地启发式骨架）")


class AutoCanonResponse(_RouteModel):
    """``POST /projects/{pid}/fanfic/auto-canon`` 响应。"""

    fanfic_canon_md: str = Field(..., description="生成的同人设定草案（Markdown）")
    mode: FanficMode = Field(..., description="同人模式")
    used_llm: bool = Field(..., description="是否实际调用了 LLM（False 即为本地骨架）")


class InfoBoundaryRequest(_RouteModel):
    """``POST /projects/{pid}/fanfic/info-boundary`` 请求体。"""

    fanfic_canon: str = Field("", description="同人设定（可选；不传则用已持久化的）")
    parent_canon: str = Field("", description="原作设定（可选；不传则用已持久化的）")


class InfoBoundaryResponse(_RouteModel):
    """``POST /projects/{pid}/fanfic/info-boundary`` 响应。"""

    rules: list[str] = Field(..., description="自动生成的边界规则列表")


# ---------------------------------------------------------------------------
# Service factory
# ---------------------------------------------------------------------------

def _build_service(request: Request) -> FanficService:
    """Construct a :class:`FanficService` from app.state + tenant context."""
    llm = getattr(request.app.state, "llm", None)
    memory = getattr(request.app.state, "memory", None)
    tenant_id = getattr(request.state, "tenant_id", None) or "default"
    return FanficService(memory=memory, llm=llm, tenant_id=tenant_id)


def _validate_path_payload(path_pid: str, payload_pid: str) -> None:
    """确保 URL 路径中的 project_id 与请求体的 project_id 一致。"""
    if path_pid != payload_pid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="路径 project_id 与请求体 project_id 必须一致",
        )


# ---------------------------------------------------------------------------
# POST /projects/{pid}/fanfic/config
# ---------------------------------------------------------------------------

@router.post(
    "/{project_id}/fanfic/config",
    response_model=FanficConfig,
    status_code=status.HTTP_201_CREATED,
    summary="保存/覆盖同人配置",
    description=(
        "持久化 :class:`FanficConfig` 到项目的 ``fanfic_config.json``。"
        "需要项目必须存在（否则 404）。如果已存在配置则覆盖。"
    ),
)
def create_fanfic_config(
    project_id: str,
    payload: FanficConfig,
    request: Request,
    memory: Any = Depends(get_memory),
) -> FanficConfig:
    project = memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目 '{project_id}' 不存在",
        )
    _validate_path_payload(project_id, payload.project_id)
    service = _build_service(request)
    return service.save_config(payload)


# ---------------------------------------------------------------------------
# GET /projects/{pid}/fanfic/config
# ---------------------------------------------------------------------------

@router.get(
    "/{project_id}/fanfic/config",
    response_model=FanficConfig,
    summary="查询同人配置",
    description="返回已持久化的 FanficConfig；不存在则 404。",
)
def get_fanfic_config(
    project_id: str,
    request: Request,
    memory: Any = Depends(get_memory),
) -> FanficConfig:
    project = memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目 '{project_id}' 不存在",
        )
    service = _build_service(request)
    config = service.load_config(project_id)
    if config is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目 '{project_id}' 尚未配置同人系统，请先调用 POST .../fanfic/config",
        )
    return config


# ---------------------------------------------------------------------------
# PUT /projects/{pid}/fanfic/config
# ---------------------------------------------------------------------------

@router.put(
    "/{project_id}/fanfic/config",
    response_model=FanficConfig,
    summary="更新同人配置",
    description="语义上与 POST 等价（覆盖式持久化），保留 RESTful 对称性。",
)
def update_fanfic_config(
    project_id: str,
    payload: FanficConfig,
    request: Request,
    memory: Any = Depends(get_memory),
) -> FanficConfig:
    # 复用 POST 的实现 — 唯一差异是默认状态码；PUT 仍返回 200 OK。
    project = memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目 '{project_id}' 不存在",
        )
    _validate_path_payload(project_id, payload.project_id)
    service = _build_service(request)
    return service.save_config(payload)


# ---------------------------------------------------------------------------
# POST /projects/{pid}/fanfic/check
# ---------------------------------------------------------------------------

@router.post(
    "/{project_id}/fanfic/check",
    response_model=FanficCheckResult,
    status_code=status.HTTP_200_OK,
    summary="单章节同人一致性检查",
    description=(
        "读取已持久化的 :class:`FanficConfig` 并对章节正文运行 4 类检查："
        "CANON/AU 偏离、OOC 角色性格偏离、CP 焦点角色共场、信息边界。"
        "返回 :class:`FanficCheckResult`（含 violations + verdict）。"
    ),
)
def check_fanfic_chapter(
    project_id: str,
    payload: FanficCheckRequest,
    request: Request,
    memory: Any = Depends(get_memory),
) -> FanficCheckResult:
    project = memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目 '{project_id}' 不存在",
        )
    service = _build_service(request)
    config = service.load_config(project_id)
    if config is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                f"项目 '{project_id}' 尚未配置同人系统，"
                "请先调用 POST .../fanfic/config"
            ),
        )
    # If the chapter_text is empty, fall back to the persisted chapter body.
    text = payload.chapter_text
    if not text.strip():
        chap = memory.get_chapter(project_id, payload.chapter_id)
        if chap is not None:
            text = str(chap.get("body_md") or "")
    return service.detect_violations(
        project_id=project_id,
        chapter_id=payload.chapter_id,
        chapter_text=text,
        config=config,
    )


# ---------------------------------------------------------------------------
# POST /projects/{pid}/fanfic/auto-canon
# ---------------------------------------------------------------------------

@router.post(
    "/{project_id}/fanfic/auto-canon",
    response_model=AutoCanonResponse,
    status_code=status.HTTP_200_OK,
    summary="从原作设定生成同人草案",
    description=(
        "基于 parent_canon + mode 生成 fanfic_canon 的初始 Markdown 草案。"
        "默认走本地启发式骨架（无 LLM 成本）；use_llm=True 时调用 L1 适配器。"
        "**不**自动写入 fanfic_config.json — 调用方需把返回的 fanfic_canon_md "
        "回填到 POST .../fanfic/config。"
    ),
)
def auto_canon(
    project_id: str,
    payload: AutoCanonRequest,
    request: Request,
    memory: Any = Depends(get_memory),
    llm: Any = Depends(get_llm),
) -> AutoCanonResponse:
    project = memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目 '{project_id}' 不存在",
        )
    # 优先使用请求体里的 parent_canon_md；否则回退到已持久化的 FanficConfig。
    parent = payload.parent_canon_md
    if not parent.strip():
        service = _build_service(request)
        existing = service.load_config(project_id)
        if existing is not None:
            parent = existing.parent_canon_md
    used_llm = bool(payload.use_llm and llm is not None)
    service = _build_service(request)
    md = service.suggest_canon_from_parent(
        parent, payload.mode, use_llm=used_llm,
    )
    return AutoCanonResponse(
        fanfic_canon_md=md,
        mode=payload.mode,
        used_llm=used_llm,
    )


# ---------------------------------------------------------------------------
# POST /projects/{pid}/fanfic/info-boundary
# ---------------------------------------------------------------------------

@router.post(
    "/{project_id}/fanfic/info-boundary",
    response_model=InfoBoundaryResponse,
    status_code=status.HTTP_200_OK,
    summary="自动生成信息边界规则",
    description=(
        "Diff fanfic_canon vs parent_canon 并产出信息边界规则建议。"
        "规则是自然语言字符串列表，可直接 append 到 FanficConfig.info_boundary_rules。"
    ),
)
def info_boundary(
    project_id: str,
    payload: InfoBoundaryRequest,
    request: Request,
    memory: Any = Depends(get_memory),
) -> InfoBoundaryResponse:
    project = memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目 '{project_id}' 不存在",
        )
    fanfic_canon = payload.fanfic_canon
    parent_canon = payload.parent_canon
    if not fanfic_canon.strip() or not parent_canon.strip():
        # 回退到已持久化的 FanficConfig
        service = _build_service(request)
        existing = service.load_config(project_id)
        if existing is not None:
            fanfic_canon = fanfic_canon or existing.fanfic_canon_md
            parent_canon = parent_canon or existing.parent_canon_md
    service = _build_service(request)
    rules = service.manage_info_boundaries(fanfic_canon, parent_canon)
    return InfoBoundaryResponse(rules=rules)


__all__ = ["router"]