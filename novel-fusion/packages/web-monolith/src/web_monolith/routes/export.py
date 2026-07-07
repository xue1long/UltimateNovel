"""/projects/{id}/export — 章节批量导出（Task 2.1）。

单端点：

* ``POST /projects/{project_id}/export`` — 按所选格式（epub / txt / md）
  将项目的若干章节合并为一个可下载文件并返回 ``FileResponse``。

实现要点
--------

* 复用 ``publishing_epub_tts.unified_export`` 调度器 — EPUB 路径走
  久经考验的 ``epub.build`` 流水线，TXT / MD 由调度器内置的纯文本
  拼接函数生成。
* 通过 ``memory.list_chapters(project_id)`` 拉取章节元数据；当请求
  携带的 ``chapters`` 列表非空时按列表顺序过滤并保留顺序。
* 返回 ``fastapi.responses.Response`` 而不是自定义 ``FileResponse``
  以避免在临时目录落地文件 — EPUB 在导出过程中使用
  ``tempfile.NamedTemporaryFile``（仅写入过程使用，发送响应前已
  ``unlink``），TXT/MD 直接以 ``bytes`` 返回，全程零磁盘残留。
* 错误路径：

  - 项目不存在 → ``404``
  - 章节列表为空 → ``400``
  - 请求体中任意 ``chapter_id`` 在该项目下找不到 → ``400`` 列出缺失 ID
  - 格式不支持 → 不会触发，因为 Pydantic ``Literal["epub","txt","md"]`` 已校验
  - ``ebooklib`` / ``lxml`` 未安装 → ``501``
"""
from __future__ import annotations

import logging
import urllib.parse

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response

from publishing_epub_tts import (
    EbooklibNotInstalledError,
    ExportRequest as DomainExportRequest,
    UnsupportedExportFormatError,
    unified_export,
)

from ..auth import require_auth
from ..deps import get_memory
from ..schemas import ExportRequest

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/projects", tags=["导出"])


@router.post(
    "/{project_id}/export",
    status_code=status.HTTP_200_OK,
    response_class=Response,
    summary="导出项目章节为 epub / txt / md",
    description=(
        "按所选格式将项目章节合并为一个可下载文件并以 "
        "``Content-Disposition: attachment`` 返回。EPUB 走 ebooklib 流水线；"
        "TXT 为带 ``# 章节标题`` 分隔符的纯文本；MD 直接拼装章节原文并补"
        " ``# 书名`` 标题与 YAML front-matter。需要登录；任何已认证用户均可"
        " 导出其有访问权的项目。"
    ),
)
def export_project(
    project_id: str,
    payload: ExportRequest,
    memory=Depends(get_memory),
    _user=Depends(require_auth),
) -> Response:
    # -- project existence check -------------------------------------------
    project = memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目 '{project_id}' 不存在",
        )

    # -- gather chapters ----------------------------------------------------
    all_chapters = memory.list_chapters(project_id)
    if not all_chapters:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"项目 '{project_id}' 没有任何章节可导出",
        )

    if payload.chapters:
        # Preserve the requested order; reject unknown ids so the
        # caller doesn't silently get an incomplete export.
        by_id = {c["chapter_id"]: c for c in all_chapters}
        missing = [cid for cid in payload.chapters if cid not in by_id]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"以下章节在项目 '{project_id}' 中不存在: "
                    f"{', '.join(missing)}"
                ),
            )
        selected = [by_id[cid] for cid in payload.chapters]
    else:
        # No explicit list → export everything in storage order.
        selected = list(all_chapters)

    if not selected:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="导出请求至少需要指定一个章节",
        )

    # -- build the export --------------------------------------------------
    default_title = project.get("name") or project_id
    domain_req = DomainExportRequest(
        format=payload.format,
        chapters=selected,
        title=payload.title or default_title,
        author=payload.author,
        project_id=project_id,
    )

    try:
        result = unified_export(domain_req)
    except EbooklibNotInstalledError as exc:
        # The publishing optional extra isn't installed on this host.
        # Surface as 501 Not Implemented so the UI can prompt the
        # operator to install ebooklib instead of looking like a bug.
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail=(
                f"EPUB 导出不可用: {exc}. "
                "请安装 'novel-fusion-publishing-epub-tts[epub]' extras。"
            ),
        ) from exc
    except UnsupportedExportFormatError as exc:
        # Should be unreachable thanks to the Pydantic Literal, but
        # kept as a defensive guard so a future schema drift doesn't
        # crash the route.
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    _log.info(
        "export project_id=%s format=%s chapters=%d bytes=%d filename=%s",
        project_id, result.format, len(selected), len(result.body), result.filename,
    )

    # Content-Disposition with non-ASCII filenames: per RFC 5987 we
    # send ``filename=`` (latin-1 fallback, ASCII-only) + the
    # ``filename*=UTF-8''<percent-encoded>`` form so modern browsers
    # render the original characters.  Starlette encodes header
    # values as latin-1, which would crash on raw CJK filenames.
    ascii_fallback = _ascii_fallback_filename(result.filename)
    disposition = (
        f'attachment; filename="{ascii_fallback}"; '
        f"filename*=UTF-8''{urllib.parse.quote(result.filename)}"
    )

    return Response(
        content=result.body,
        media_type=result.media_type,
        headers={
            "Content-Disposition": disposition,
            "X-Export-Format": result.format,
            "X-Export-Chapter-Count": str(len(selected)),
        },
    )


def _ascii_fallback_filename(name: str) -> str:
    """Return an ASCII-only filename for legacy ``filename=`` headers.

    Starlette encodes header values as latin-1, so a raw CJK filename
    raises UnicodeEncodeError.  We keep the file extension (which is
    ASCII like ``.epub``) and replace every non-ASCII run with a
    single hyphen.  Modern clients ignore this and use the
    ``filename*=`` form, so the fallback only needs to be ASCII-safe.
    """
    import re

    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", name)
    return cleaned.strip("-") or "export"


__all__ = ["router"]