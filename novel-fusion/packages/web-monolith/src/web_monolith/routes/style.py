"""/projects/{pid}/style — Task 3.1 风格分析端点。

* ``POST /projects/{pid}/style/analyze``  — 读取最近 3 章 → 抽指纹 → 生成指南 → 持久化
* ``GET  /projects/{pid}/style/profile``  — 返回上次持久化的 StyleProfile
* ``POST /projects/{pid}/style/imitate``  — 将风格指南作为 header 注入待写文本
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from ..deps import get_llm, get_memory
from ..schemas_style import StyleProfile
from ..services.style_analysis import StyleAnalyzer

router = APIRouter(prefix="/projects", tags=["风格分析"])


class ImitateRequest(BaseModel):
    """风格注入请求体 — POST /projects/{pid}/style/imitate。"""

    model_config = ConfigDict(extra="forbid")

    text: str = Field("", description="待风格化的文本")


class ImitateResponse(BaseModel):
    """风格注入响应 — 返回带风格指南 header 的包装文本。"""

    model_config = ConfigDict(extra="forbid")

    wrapped: str = Field(..., description="已注入风格指南的文本")
    style_guide_chars: int = Field(0, description="注入的风格指南字符数")


def _build_analyzer(request: Request) -> StyleAnalyzer:
    """Construct a StyleAnalyzer wired to the app's L1 + L2 adapters."""
    llm = request.app.state.llm if hasattr(request.app.state, "llm") else None
    memory = request.app.state.memory if hasattr(request.app.state, "memory") else None
    if llm is None or memory is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="LLM/Memory 适配器未初始化",
        )
    tenant_id = getattr(request.state, "tenant_id", None) or "default"
    return StyleAnalyzer(llm=llm, memory=memory, tenant_id=tenant_id)


@router.post(
    "/{project_id}/style/analyze",
    response_model=StyleProfile,
    status_code=status.HTTP_200_OK,
    summary="运行风格分析",
    description=(
        "读取项目最近 3 章正文，提取统计指纹（句长 / TTR / 对话占比 / 修辞模式 等），"
        "调用 L1 适配器生成 Markdown 风格指南，并持久化为 style_profile.json。"
    ),
)
def analyze_style(
    project_id: str,
    request: Request,
    _memory=Depends(get_memory),
    _llm=Depends(get_llm),
) -> StyleProfile:
    project = _memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目 '{project_id}' 不存在",
        )
    analyzer = _build_analyzer(request)
    profile = analyzer.analyze(project_id)
    return profile


@router.get(
    "/{project_id}/style/profile",
    response_model=StyleProfile,
    summary="查询已持久化的风格档案",
    description=(
        "返回上次运行 ``POST .../style/analyze`` 后持久化的 StyleProfile。"
        "如果从未分析过则返回 404。"
    ),
)
def get_style_profile(
    project_id: str,
    request: Request,
    _memory=Depends(get_memory),
) -> StyleProfile:
    project = _memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目 '{project_id}' 不存在",
        )
    analyzer = _build_analyzer(request)
    profile = analyzer.load_profile(project_id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目 '{project_id}' 尚未运行风格分析",
        )
    return profile


@router.post(
    "/{project_id}/style/imitate",
    response_model=ImitateResponse,
    status_code=status.HTTP_200_OK,
    summary="风格注入（Phase 1）",
    description=(
        "将项目的风格指南作为 Markdown header 注入到 ``text`` 之前。"
        "完整的 LLM 改写需要调用方在拿到 ``wrapped`` 后再单独调用 L1。"
    ),
)
def imitate_style(
    project_id: str,
    payload: ImitateRequest,
    request: Request,
    _memory=Depends(get_memory),
) -> ImitateResponse:
    project = _memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目 '{project_id}' 不存在",
        )
    analyzer = _build_analyzer(request)
    profile = analyzer.load_profile(project_id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                f"项目 '{project_id}' 尚未运行风格分析，"
                "请先调用 POST /style/analyze"
            ),
        )
    wrapped = analyzer.imitate_style(profile, payload.text)
    return ImitateResponse(
        wrapped=wrapped,
        style_guide_chars=len(profile.llm_style_guide or ""),
    )


__all__ = ["router", "ImitateRequest", "ImitateResponse"]