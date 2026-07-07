"""/import — 章节导入 + 真相文件逆向工程。

* ``POST /projects/{project_id}/import`` — 粘贴小说正文，自动拆章 + 跑三 Agent，
  合并到 7 个真相文件。

设计参照 InkOS 「Truth-Files Reverse-Engineered from Source Text」流程，
但这里只走 deterministic stub（Observer / Reflector / Auditor 已在
``agent_pool`` 中实现为字面 stub）。完整 LLM 重写留给后续 task 2.4 替换。
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status

from ..auth import Role, require_auth, require_role
from ..deps import get_memory
from ..schemas_import import ImportRequest, ImportResult
from ..services.chapter_import import import_novel

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/projects", tags=["章节管理"])


@router.post(
    "/{project_id}/import",
    response_model=ImportResult,
    status_code=status.HTTP_200_OK,
    summary="导入整本小说并逆向工程真相文件",
    description=(
        "把粘贴的小说正文按章切分（中文章节/英文章节/Markdown 标题三套正则），"
        "逐章写入 L2 章节库，并并发调用 Observer/Reflector/Auditor 三个 Agent "
        "做逆向工程。最终把新发现的角色/物品/伏笔合并到 7 个真相文件。"
    ),
    dependencies=[Depends(require_role(Role.AUTHOR))],
)
async def import_project_novel(
    project_id: str,
    payload: ImportRequest,
    request: Request,
    _user=Depends(require_auth),
) -> ImportResult:
    memory = request.app.state.memory
    if memory is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="memory adapter not initialized",
        )

    # Make sure the project exists so truth files have a home.
    proj = memory.get_project(project_id)
    if proj is None:
        try:
            memory.create_project(project_id, description="auto-created by import")
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"无法创建项目 '{project_id}': {exc}",
            ) from exc
    try:
        memory.init_truth_files(project_id)
    except Exception as exc:  # pragma: no cover -- defensive
        _log.warning("init_truth_files failed for %s: %s", project_id, exc)

    try:
        result = await import_novel(project_id, payload, memory)
    except Exception as exc:  # pragma: no cover -- defensive
        _log.exception("import_novel crashed for %s", project_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"导入失败: {exc}",
        ) from exc

    if result.status == "failed":
        # Map "failed" to 422 so clients can distinguish "I gave bad input"
        # from "the system is broken".  When nothing can be salvaged we
        # still return a structured body via the raised HTTPException below.
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error": result.error or "导入失败",
                "imported_chapter_ids": result.imported_chapter_ids,
                "characters_found": result.characters_found,
                "items_found": result.items_found,
            },
        )
    return result


__all__ = ["router"]