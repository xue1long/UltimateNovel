"""/governance — 输入治理（Planner + Composer + RuleStacker）。

Task 2.2 落地接口：

* ``GET  /projects/{pid}/author_intent``       — 读取 ``author_intent.md``
* ``PUT  /projects/{pid}/author_intent``       — 更新 ``author_intent.md``
* ``GET  /projects/{pid}/current_focus``       — 读取 ``current_focus.md``
* ``PUT  /projects/{pid}/current_focus``       — 更新 ``current_focus.md``
* ``POST /projects/{pid}/governance/plan``     — 仅跑 Planner，返回 ChapterIntent
* ``POST /projects/{pid}/governance/compose``  — 仅跑 Composer，返回 ContextPackage
* ``POST /projects/{pid}/governance/full``     — 全流水线，返回 ChapterTrace
* ``GET  /projects/{pid}/governance/trace/{cid}`` — 读取历史 trace
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from ..deps import get_llm, get_memory
from ..schemas_governance import (
    ChapterIntent,
    ChapterTrace,
    ContextPackage,
    RuleStack,
)
from ..services.author_intent import (
    read_author_intent,
    read_current_focus,
    write_author_intent,
    write_current_focus,
)
from ..services.input_governance import (
    InputGovernance,
    read_chapter_trace,
)

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/projects", tags=["输入治理"])


# ---------------------------------------------------------------------------
# 请求/响应模型
# ---------------------------------------------------------------------------

class _GovModel(BaseModel):
    """路由层 model — 同样禁用多余字段。"""

    model_config = ConfigDict(extra="forbid")


class MarkdownWrap(_GovModel):
    """Markdown 文件读写包装 — body 字段承载原文。"""

    body: str = Field(
        default="",
        description="Markdown 文件原文",
    )


class PlanRequest(_GovModel):
    """``POST /governance/plan`` 请求体。"""

    chapter_id: str = Field(..., min_length=1, max_length=64, description="章节 ID")
    author_intent_text: str | None = Field(
        None, description="作者意图（可选，不传则从 author_intent.md 读取）",
    )
    current_focus_text: str | None = Field(
        None, description="当前焦点（可选，不传则从 current_focus.md 读取）",
    )


class ComposeRequest(_GovModel):
    """``POST /governance/compose`` 请求体 — 接收 ChapterIntent. """

    intent: ChapterIntent = Field(..., description="Planner 输出的章节意图")


class FullRequest(_GovModel):
    """``POST /governance/full`` 请求体。"""

    chapter_id: str = Field(..., min_length=1, max_length=64, description="章节 ID")
    author_intent_text: str | None = Field(
        None, description="作者意图（可选，不传则从 author_intent.md 读取）",
    )
    current_focus_text: str | None = Field(
        None, description="当前焦点（可选，不传则从 current_focus.md 读取）",
    )


def _build_governance(llm: Any, memory: Any) -> InputGovernance:
    """Helper — 路由层一键组装 ``InputGovernance``。"""
    return InputGovernance(llm=llm, memory=memory)


# ---------------------------------------------------------------------------
# Author Intent / Current Focus 路由
# ---------------------------------------------------------------------------

@router.get(
    "/{project_id}/author_intent",
    response_model=MarkdownWrap,
    summary="获取作者意图 Markdown",
    description="读取 ``author_intent.md`` — 不存在时返回默认占位内容。",
)
def get_author_intent(
    project_id: str,
    memory: Any = Depends(get_memory),
) -> MarkdownWrap:
    return MarkdownWrap(body=read_author_intent(project_id, memory=memory))


@router.put(
    "/{project_id}/author_intent",
    response_model=MarkdownWrap,
    summary="更新作者意图 Markdown",
    description="原子写入 ``author_intent.md``。",
)
def put_author_intent(
    project_id: str,
    payload: MarkdownWrap,
    memory: Any = Depends(get_memory),
) -> MarkdownWrap:
    body = write_author_intent(project_id, payload.body, memory=memory)
    return MarkdownWrap(body=body)


@router.get(
    "/{project_id}/current_focus",
    response_model=MarkdownWrap,
    summary="获取当前焦点 Markdown",
    description="读取 ``current_focus.md`` — 不存在时返回默认占位内容。",
)
def get_current_focus(
    project_id: str,
    memory: Any = Depends(get_memory),
) -> MarkdownWrap:
    return MarkdownWrap(body=read_current_focus(project_id, memory=memory))


@router.put(
    "/{project_id}/current_focus",
    response_model=MarkdownWrap,
    summary="更新当前焦点 Markdown",
    description="原子写入 ``current_focus.md``。",
)
def put_current_focus(
    project_id: str,
    payload: MarkdownWrap,
    memory: Any = Depends(get_memory),
) -> MarkdownWrap:
    body = write_current_focus(project_id, payload.body, memory=memory)
    return MarkdownWrap(body=body)


# ---------------------------------------------------------------------------
# Planner / Composer / Full 治理流水线路由
# ---------------------------------------------------------------------------

@router.post(
    "/{project_id}/governance/plan",
    response_model=ChapterIntent,
    summary="运行 Planner → ChapterIntent",
    description=(
        "把「作者意图」「当前焦点」+ 7 个真相文件作为 Planner Agent 输入，"
        "返回结构化的 ChapterIntent。LLM 不可用时自动降级到启发式实现。"
    ),
)
async def governance_plan(
    project_id: str,
    payload: PlanRequest,
    llm: Any = Depends(get_llm),
    memory: Any = Depends(get_memory),
) -> ChapterIntent:
    gov = _build_governance(llm, memory)
    return await gov.plan_chapter(
        project_id=project_id,
        chapter_id=payload.chapter_id,
        author_intent_text=payload.author_intent_text,
        current_focus_text=payload.current_focus_text,
    )


@router.post(
    "/{project_id}/governance/compose",
    response_model=ContextPackage,
    summary="运行 Composer → ContextPackage",
    description=(
        "接收 ChapterIntent，从 7 个真相文件筛选相关角色 / 物品 / 伏笔 / 摘要，"
        "并组装 WorldRules，输出 ContextPackage。"
    ),
)
async def governance_compose(
    project_id: str,
    payload: ComposeRequest,
    llm: Any = Depends(get_llm),
    memory: Any = Depends(get_memory),
) -> ContextPackage:
    gov = _build_governance(llm, memory)
    return await gov.compose_context(project_id, payload.intent)


@router.post(
    "/{project_id}/governance/full",
    response_model=ChapterTrace,
    summary="运行完整流水线 → ChapterTrace",
    description=(
        "顺序执行 Planner → Composer → RuleStacker，自动落盘 ChapterTrace 到 "
        "``<truth>/chapter_traces/{chapter_id}.json``，返回完整 trace。"
    ),
)
async def governance_full(
    project_id: str,
    payload: FullRequest,
    llm: Any = Depends(get_llm),
    memory: Any = Depends(get_memory),
) -> ChapterTrace:
    gov = _build_governance(llm, memory)
    return await gov.execute_full_pipeline(
        project_id=project_id,
        chapter_id=payload.chapter_id,
        author_intent_text=payload.author_intent_text,
        current_focus_text=payload.current_focus_text,
    )


@router.get(
    "/{project_id}/governance/trace/{chapter_id}",
    response_model=ChapterTrace,
    summary="读取历史 ChapterTrace",
    description=(
        "从 ``<truth>/chapter_traces/{chapter_id}.json`` 读取上次全流水线产物。"
        "不存在时返回 404。"
    ),
)
def read_trace(
    project_id: str,
    chapter_id: str,
    memory: Any = Depends(get_memory),
) -> ChapterTrace:
    trace = read_chapter_trace(project_id, chapter_id, memory=memory)
    if trace is None:
        raise HTTPException(
            status_code=404,
            detail=f"未找到 '{project_id}/{chapter_id}' 的 ChapterTrace",
        )
    return trace


# 重新导出 — 让路由模块 ``__all__`` 友好
governance_router = router

__all__ = ["router", "governance_router"]
