"""/scheduler + /notifications — 守护进程调度器与四通道通知。

* ``POST   /scheduler/config``                  — 保存调度配置
* ``GET    /scheduler/config/{project_id}``     — 读取调度配置
* ``POST   /scheduler/start/{project_id}``      — 启动守护进程
* ``POST   /scheduler/stop/{project_id}``       — 停止守护进程
* ``GET    /scheduler/status/{project_id}``     — 查询运行状态
* ``POST   /scheduler/validate-cron``           — 校验 cron 表达式
* ``POST   /notifications/channels``            — 注册通知通道
* ``GET    /notifications/channels/{project_id}``— 列出某项目通道
* ``DELETE /notifications/channels/{channel_id}`` — 删除通道
* ``POST   /notifications/test/{channel_id}``   — 发送测试通知
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status

from ..deps import get_memory
from ..schemas_scheduler import (
    CronValidationRequest,
    CronValidationResponse,
    NotificationChannel,
    NotificationChannelRead,
    NotificationTestResponse,
    SchedulerActionResponse,
    SchedulerConfig,
    SchedulerStatus,
)
from ..services.scheduler import (
    ChapterScheduler,
    cron_is_valid,
    cron_next_runs,
)

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/scheduler", tags=["守护进程调度"])


# ---------------------------------------------------------------------------
# 依赖：取 app.state 上的 scheduler / notifier
# ---------------------------------------------------------------------------

def _get_scheduler(request: Request) -> ChapterScheduler:
    sched = getattr(request.app.state, "scheduler", None)
    if sched is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="守护进程调度器未初始化",
        )
    return sched


def _get_notifier(request: Request) -> Any:
    n = getattr(request.app.state, "notifier", None)
    if n is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="通知服务未初始化",
        )
    return n


# ---------------------------------------------------------------------------
# /scheduler/* — 调度器路由
# ---------------------------------------------------------------------------

@router.post(
    "/config",
    response_model=SchedulerConfig,
    status_code=status.HTTP_201_CREATED,
    summary="保存守护进程调度配置",
    description=(
        "为项目创建或更新 cron 调度配置；启用后可调用 "
        "POST /scheduler/start/{project_id} 启动守护进程。"
    ),
)
def save_scheduler_config(
    payload: SchedulerConfig,
    request: Request,
) -> SchedulerConfig:
    if not cron_is_valid(payload.cron_expression):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"非法 cron 表达式: {payload.cron_expression!r}",
        )
    scheduler = _get_scheduler(request)
    return scheduler.save_config(payload)


@router.get(
    "/config/{project_id}",
    response_model=SchedulerConfig,
    summary="读取调度配置",
    description="返回某项目最近保存的调度配置；不存在返回 404。",
)
def get_scheduler_config(
    project_id: str,
    request: Request,
) -> SchedulerConfig:
    scheduler = _get_scheduler(request)
    cfg = scheduler.get_config(project_id)
    if cfg is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目 '{project_id}' 未配置 scheduler",
        )
    return cfg


@router.post(
    "/start/{project_id}",
    response_model=SchedulerActionResponse,
    summary="启动守护进程",
    description="按上次保存的配置启动调度循环；已在运行则返回 already_running。",
)
def start_scheduler(
    project_id: str,
    request: Request,
) -> SchedulerActionResponse:
    scheduler = _get_scheduler(request)
    try:
        status_v, msg = scheduler.start(project_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    return SchedulerActionResponse(project_id=project_id, status=status_v, message=msg)


@router.post(
    "/stop/{project_id}",
    response_model=SchedulerActionResponse,
    summary="停止守护进程",
    description="取消调度循环的 asyncio.Task；未在运行返回 not_running。",
)
def stop_scheduler(
    project_id: str,
    request: Request,
) -> SchedulerActionResponse:
    scheduler = _get_scheduler(request)
    status_v, msg = scheduler.stop(project_id)
    return SchedulerActionResponse(project_id=project_id, status=status_v, message=msg)


@router.get(
    "/status/{project_id}",
    response_model=SchedulerStatus,
    summary="查询调度状态",
    description="返回守护进程的运行时状态：running/last_run/next_run/连续失败等。",
)
def get_scheduler_status(
    project_id: str,
    request: Request,
) -> SchedulerStatus:
    scheduler = _get_scheduler(request)
    return scheduler.get_status(project_id)


@router.post(
    "/validate-cron",
    response_model=CronValidationResponse,
    summary="校验 cron 表达式",
    description="检查 cron 表达式合法性，并返回接下来 5 次触发时间。",
)
def validate_cron(payload: CronValidationRequest) -> CronValidationResponse:
    if not cron_is_valid(payload.cron_expression):
        return CronValidationResponse(
            valid=False,
            cron_expression=payload.cron_expression,
            next_runs=[],
            error="非法 cron 表达式",
        )
    next_runs = [
        t.strftime("%Y-%m-%dT%H:%M:%SZ")
        for t in cron_next_runs(payload.cron_expression, count=5)
    ]
    return CronValidationResponse(
        valid=True,
        cron_expression=payload.cron_expression,
        next_runs=next_runs,
        error="",
    )


# ---------------------------------------------------------------------------
# /notifications/* — 通知路由（挂在同一个 router 上）
# ---------------------------------------------------------------------------

@router.post(
    "/notifications/channels",
    response_model=NotificationChannelRead,
    status_code=status.HTTP_201_CREATED,
    summary="注册通知通道",
    description=(
        "为项目注册一个 Telegram / Feishu / WeChat / Webhook 通道。"
        "webhook 通道可在 config.secret 传入 HMAC 签名密钥，"
        "发送时会在 X-Signature 头注入 base64(HMAC-SHA256(body, secret))。"
    ),
    tags=["通知服务"],
)
def register_notification_channel(
    payload: NotificationChannel,
    request: Request,
) -> NotificationChannelRead:
    notifier = _get_notifier(request)
    try:
        return notifier.register_channel(payload)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"注册通道失败: {exc}",
        ) from exc


@router.get(
    "/notifications/channels/{project_id}",
    response_model=list[NotificationChannelRead],
    summary="列出项目的所有通知通道",
    description="返回该项目已注册的全部通道；敏感字段（如 secret）不会回显。",
    tags=["通知服务"],
)
def list_notification_channels(
    project_id: str,
    request: Request,
) -> list[NotificationChannelRead]:
    notifier = _get_notifier(request)
    return notifier.list_channels(project_id)


@router.delete(
    "/notifications/channels/{channel_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="删除通知通道",
    description="按 channel_id 删除通道；不存在返回 404。",
    tags=["通知服务"],
)
def delete_notification_channel(
    channel_id: str,
    request: Request,
) -> None:
    notifier = _get_notifier(request)
    if not notifier.unregister_channel(channel_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"通道 '{channel_id}' 不存在",
        )


@router.post(
    "/notifications/test/{channel_id}",
    response_model=NotificationTestResponse,
    summary="发送测试通知",
    description=(
        "向指定通道发送一条 ``event_type=test`` 消息，"
        "用于调试 webhook / IM bot 配置。"
    ),
    tags=["通知服务"],
)
async def send_test_notification(
    channel_id: str,
    request: Request,
) -> NotificationTestResponse:
    notifier = _get_notifier(request)
    # send_test 是同步的；用 to_thread 避免阻塞事件循环
    result = await asyncio.to_thread(notifier.send_test, channel_id)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"通道 '{channel_id}' 不存在",
        )
    return NotificationTestResponse(
        channel_id=result.channel_id,
        success=result.success,
        error=result.error,
        http_status=result.http_status,
    )


# 别名路由：补 ``_`` 前缀的根挂载，方便与现有测试约定保持一致
@router.post(
    "/_scheduler_test_resolve/{project_id}",
    include_in_schema=False,
)
def _scheduler_test_resolve(
    project_id: str,
    request: Request,
) -> dict[str, str]:
    """测试钩子：确认 scheduler 实例已注入且能解析指定项目。"""
    scheduler = _get_scheduler(request)
    cfg = scheduler.get_config(project_id)
    return {"project_id": project_id, "has_config": "yes" if cfg else "no"}


__all__ = ["router"]