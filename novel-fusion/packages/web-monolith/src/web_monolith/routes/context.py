"""FastAPI routes for Context Orchestration (Task 4.2).

端点
----

* ``POST /projects/{pid}/context/select``       — ChapterGoal → OrchestratedContext
* ``POST /projects/{pid}/context/format``       — ChapterGoal → ContextMarkdownWrap
* ``GET  /projects/{pid}/context/size-estimate?chapter_id={cid}``
  — 估算给定 chapter_id 的最近/最大上下文大小（不真正落盘）

所有路由都依赖 :func:`get_memory` — 真假 LLM 都不影响 Orchestrator 的
本地筛选逻辑。
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from ..deps import get_memory
from ..schemas_context import (
    ChapterGoal,
    ContextMarkdownWrap,
    OrchestratedContext,
)
from ..services.context_orchestration import (
    DEFAULT_HOOK_DEBT_THRESHOLD,
    DEFAULT_RECENT_TRAIL,
    ContextOrchestrator,
    get_context_orchestrator,
)

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/projects", tags=["上下文编排"])


def _build_orchestrator(memory: Any) -> ContextOrchestrator:
    return get_context_orchestrator(memory)


def _ensure_project(memory: Any, project_id: str) -> None:
    """确保项目存在 — 不存在则 404。"""
    try:
        proj = memory.get_project(project_id)
    except Exception as exc:  # pragma: no cover - defensive
        raise HTTPException(500, f"查询项目失败: {exc}") from exc
    if proj is None:
        raise HTTPException(404, f"项目 {project_id} 不存在")


# ===========================================================================
# select — ChapterGoal → OrchestratedContext
# ===========================================================================

@router.post(
    "/{project_id}/context/select",
    response_model=OrchestratedContext,
    summary="编排上下文",
    description=(
        "接收 ChapterGoal，从 7 个真相文件里筛出与本章相关的部分。"
        "返回结构化的 OrchestratedContext — 可直接序列化为 Markdown 注入 "
        "Writer / Composer 的 system prompt。"
    ),
)
async def context_select(
    project_id: str,
    payload: ChapterGoal,
    memory: Any = Depends(get_memory),
) -> OrchestratedContext:
    _ensure_project(memory, project_id)
    orch = _build_orchestrator(memory)
    try:
        ctx = orch.select(project_id=project_id, chapter_goal=payload)
    except Exception as exc:  # pragma: no cover - defensive
        _log.exception("context_select failed for %s", project_id)
        raise HTTPException(500, f"编排失败: {exc}") from exc
    return ctx


# ===========================================================================
# format — ChapterGoal → Markdown 字符串
# ===========================================================================

@router.post(
    "/{project_id}/context/format",
    response_model=ContextMarkdownWrap,
    summary="编排并格式化为 Markdown",
    description=(
        "一步完成 select + format，返回 ContextMarkdownWrap（含 markdown 字段）。"
        "适合「不想保留结构、只要 string」的下游。"
    ),
)
async def context_format(
    project_id: str,
    payload: ChapterGoal,
    memory: Any = Depends(get_memory),
) -> ContextMarkdownWrap:
    _ensure_project(memory, project_id)
    orch = _build_orchestrator(memory)
    try:
        _, wrap = orch.select_and_format(project_id=project_id, chapter_goal=payload)
    except Exception as exc:  # pragma: no cover - defensive
        _log.exception("context_format failed for %s", project_id)
        raise HTTPException(500, f"格式化失败: {exc}") from exc
    return wrap


# ===========================================================================
# size-estimate — 估算 chapter_id 对应的上下文大小
# ===========================================================================

@router.get(
    "/{project_id}/context/size-estimate",
    summary="估算上下文大小",
    description=(
        "给定 ``chapter_id``，跑一次 Orchestrator（用 chapter_id 解析出 chapter_index，"
        "其它字段走保守默认值），返回估算 token 数与字符数。"
        "用于前端在调用 select/format 之前先做预算判断。"
    ),
)
async def context_size_estimate(
    project_id: str,
    chapter_id: str = Query(..., min_length=1, max_length=64),
    memory: Any = Depends(get_memory),
) -> dict[str, Any]:
    _ensure_project(memory, project_id)
    orch = _build_orchestrator(memory)
    # 解析 chapter_index — 抽数字部分
    digits = "".join(ch for ch in chapter_id if ch.isdigit())
    chapter_index = int(digits) if digits else 1
    goal = ChapterGoal(
        chapter_id=chapter_id,
        chapter_index=max(1, chapter_index),
        goal_summary=f"（size-estimate for {chapter_id}）",
        primary_plot_line="A",
        characters_in_scene=[],
        items_involved=[],
        emotional_target="",
    )
    try:
        ctx = orch.select(
            project_id=project_id,
            chapter_goal=goal,
            max_recent_chapters=DEFAULT_RECENT_TRAIL,
            hook_debt_threshold=DEFAULT_HOOK_DEBT_THRESHOLD,
        )
    except Exception as exc:  # pragma: no cover - defensive
        _log.exception("size-estimate failed for %s", project_id)
        raise HTTPException(500, f"估算失败: {exc}") from exc
    md = orch.format_for_agent(ctx)
    return {
        "project_id": project_id,
        "chapter_id": chapter_id,
        "token_estimate": ctx.context_size_estimate,
        "markdown_chars": len(md),
        "filtered_characters": len(ctx.filtered_characters),
        "filtered_items": len(ctx.filtered_items),
        "active_hooks": len(ctx.active_hooks),
        "world_rules": len(ctx.world_rules),
    }


# 重新导出 — 让 routes.__init__ 友好
context_router = router

__all__ = ["router", "context_router"]