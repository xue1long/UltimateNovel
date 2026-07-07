"""/hooks — 伏笔治理 (Hook Governance) 端点 (Task 5.2)。

* ``POST /projects/{pid}/hooks/admit``                  — 伏笔入场闸
* ``POST /projects/{pid}/hooks/arbitrate/{hook_id}``    — 伏笔仲裁
* ``GET  /projects/{pid}/hooks/health``                — 生命周期健康度
* ``PUT  /projects/{pid}/hooks/policy``                 — 更新治理策略
* ``GET  /projects/{pid}/hooks/brief``                  — Writer 系统提示简报

治理器 ``HookGovernance`` 是本地确定性算法，不依赖 LLM；策略变更与
入场都直接读写 ``pending_hooks`` 真相文件。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field

from ..deps import get_memory
from ..schemas_hooks import (
    HookAdmission,
    HookArbiterDecision,
    HookLifecycle,
    HookPolicy,
)
from ..services.hook_governance import HookGovernance

router = APIRouter(prefix="/projects", tags=["伏笔治理"])


# ---------------------------------------------------------------------------
# 路由层 Pydantic 模型
# ---------------------------------------------------------------------------

class _HookRouteModel(BaseModel):
    """路由层 model — 同样禁用多余字段。"""

    model_config = ConfigDict(extra="forbid")


class HookAdmitRequest(_HookRouteModel):
    """``POST /hooks/admit`` 请求体 — 同时承载伏笔与策略。"""

    hook: HookAdmission = Field(..., description="入场闸请求")
    policy: HookPolicy = Field(..., description="治理策略 (callers 端持有完整副本)")


class HookArbitrateRequest(_HookRouteModel):
    """``POST /hooks/arbitrate/{hook_id}`` 请求体。"""

    current_chapter: int = Field(..., ge=1, description="当前章节号")
    policy: HookPolicy = Field(..., description="治理策略")


class HookPolicyPut(_HookRouteModel):
    """``PUT /hooks/policy`` 请求体 — 不含 project_id (path 参数)。"""

    policy: HookPolicy = Field(..., description="新治理策略")


class HookAdmitResponse(_HookRouteModel):
    """``POST /hooks/admit`` 返回体 — 入场闸裁定。"""

    admission: HookAdmission = Field(..., description="闸口裁定")
    persisted: bool = Field(
        ..., description="是否已将 admitted 伏笔写入 pending_hooks 真相文件",
    )


class HookHealthResponse(_HookRouteModel):
    """``GET /hooks/health`` 返回体。"""

    project_id: str = Field(..., description="项目 ID")
    current_chapter: int = Field(..., description="检查时的当前章节号")
    policy: HookPolicy = Field(..., description="当前生效策略 (默认)")
    lifecycles: list[HookLifecycle] = Field(default_factory=list, description="所有伏笔健康度")


# ---------------------------------------------------------------------------
# 默认策略 (项目未自定义时使用)
# ---------------------------------------------------------------------------

def _default_policy(project_id: str) -> HookPolicy:
    """生成默认 HookPolicy — 当 caller 未传入策略时的兜底。"""
    return HookPolicy(project_id=project_id)


def _build_governance(memory: Any) -> HookGovernance:
    return HookGovernance(memory=memory)


def _ensure_project(memory: Any, project_id: str) -> None:
    proj = memory.get_project(project_id)
    if proj is None:
        raise HTTPException(404, f"项目 {project_id} 不存在")


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.post(
    "/{project_id}/hooks/admit",
    response_model=HookAdmitResponse,
    summary="伏笔入场闸",
    description=(
        "将新伏笔提交给入场闸，决定 admit/defer/reject。"
        "admit 时会写入 ``pending_hooks`` 真相文件。"
    ),
)
def admit_hook(
    project_id: str,
    payload: HookAdmitRequest,
    memory: Any = Depends(get_memory),
) -> HookAdmitResponse:
    _ensure_project(memory, project_id)
    # caller 传入的 policy.project_id 必须匹配路径参数 (防止误写)
    if payload.policy.project_id != project_id:
        raise HTTPException(
            422,
            f"policy.project_id='{payload.policy.project_id}' 与路径 '{project_id}' 不一致",
        )
    gov = _build_governance(memory)
    decision = gov.admit_hook(payload.hook, payload.policy)
    persisted = decision.admission_status == "admitted"
    return HookAdmitResponse(admission=decision, persisted=persisted)


@router.post(
    "/{project_id}/hooks/arbitrate/{hook_id}",
    response_model=HookArbiterDecision,
    summary="伏笔仲裁器",
    description="对单条伏笔给出本章建议动作: advance / pay_off / defer / abandon。",
)
def arbitrate_hook(
    project_id: str,
    hook_id: str,
    payload: HookArbitrateRequest,
    memory: Any = Depends(get_memory),
) -> HookArbiterDecision:
    _ensure_project(memory, project_id)
    if payload.policy.project_id != project_id:
        raise HTTPException(
            422,
            f"policy.project_id='{payload.policy.project_id}' 与路径 '{project_id}' 不一致",
        )
    gov = _build_governance(memory)
    return gov.arbitrate(hook_id, payload.current_chapter, payload.policy)


@router.get(
    "/{project_id}/hooks/health",
    response_model=HookHealthResponse,
    summary="伏笔健康度",
    description=(
        "遍历 ``pending_hooks`` 中所有伏笔，标注 overdue / at_risk / "
        "orphaned / healthy，并计算 stall 持续章数。"
    ),
)
def hooks_health(
    project_id: str,
    current_chapter: int = 1,
    memory: Any = Depends(get_memory),
) -> HookHealthResponse:
    _ensure_project(memory, project_id)
    policy = _default_policy(project_id)
    gov = _build_governance(memory)
    lifecycles = gov.monitor_health(project_id, current_chapter, policy)
    return HookHealthResponse(
        project_id=project_id,
        current_chapter=current_chapter,
        policy=policy,
        lifecycles=lifecycles,
    )


@router.put(
    "/{project_id}/hooks/policy",
    response_model=HookPolicy,
    summary="更新伏笔治理策略",
    description=(
        "更新策略副本；策略字段 ``auto_abandon_stalled`` 等。"
        "实际生效需要 caller 在后续 admit / arbitrate / health 请求中"
        "携带最新 policy (本端点不持久化, 缓存策略由 caller 端持有)。"
    ),
)
def update_policy(
    project_id: str,
    payload: HookPolicyPut,
    memory: Any = Depends(get_memory),
) -> HookPolicy:
    _ensure_project(memory, project_id)
    if payload.policy.project_id != project_id:
        raise HTTPException(
            422,
            f"policy.project_id='{payload.policy.project_id}' 与路径 '{project_id}' 不一致",
        )
    # 策略不做持久化 (随 caller 会话生命期存在),
    # 仅做基本校验后回显, 由 caller 端持有完整副本。
    return payload.policy


@router.get(
    "/{project_id}/hooks/brief",
    summary="Writer 简报 (Markdown)",
    description=(
        "返回 Markdown 格式的活跃伏笔摘要，**直接 prepend 到 Writer Agent "
        "的系统提示** (Task 4.1 集成点)。"
    ),
    response_class=PlainTextResponse,
)
def hooks_brief(
    project_id: str,
    current_chapter: int = 1,
    memory: Any = Depends(get_memory),
) -> PlainTextResponse:
    _ensure_project(memory, project_id)
    policy = _default_policy(project_id)
    gov = _build_governance(memory)
    md = gov.generate_brief(project_id, current_chapter, policy)
    return PlainTextResponse(md, media_type="text/markdown; charset=utf-8")


# 重新导出 — 路由模块 ``__all__`` 友好
hooks_router = router
__all__ = ["router", "hooks_router"]
