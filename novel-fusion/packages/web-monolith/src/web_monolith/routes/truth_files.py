"""真相文件 CRUD — InkOS 风格 7 文件长期记忆管理。

- GET  /projects/{pid}/truth          → 索引（7 个文件的元信息）
- GET  /projects/{pid}/truth/{name}    → JSON 内容
- GET  /projects/{pid}/truth/{name}.md → Markdown 投影
- PUT  /projects/{pid}/truth/{name}    → 更新 JSON
- POST /projects/{pid}/truth/init      → 初始化全部 7 个文件
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from ..schemas_truth import (
    TRUTH_FILE_LABELS,
    TRUTH_FILE_MODELS,
    TRUTH_FILE_NAMES,
    TruthFileIndex,
    TruthFileInfo,
)

router = APIRouter(prefix="/projects", tags=["真相文件"])


@router.get("/{project_id}/truth", response_model=TruthFileIndex)
async def list_truth_files(project_id: str, request: Request):
    """获取项目全部 7 个真相文件的索引与元信息。"""
    memory = request.app.state.memory
    proj = memory.get_project(project_id)
    if proj is None:
        raise HTTPException(404, f"项目 {project_id} 不存在")
    files_info = memory.list_truth_files(project_id)
    return TruthFileIndex(project_id=project_id, files=files_info)


@router.get("/{project_id}/truth/{name}")
async def read_truth_file(project_id: str, name: str, request: Request):
    """读取单个真相文件的 JSON 内容。"""
    memory = request.app.state.memory
    if name not in TRUTH_FILE_NAMES:
        raise HTTPException(400, f"无效的真相文件名: {name}，有效值: {TRUTH_FILE_NAMES}")
    proj = memory.get_project(project_id)
    if proj is None:
        raise HTTPException(404, f"项目 {project_id} 不存在")
    data = memory.read_truth_file(project_id, name)
    if data is None:
        # 文件不存在时自动初始化
        memory.init_truth_files(project_id)
        data = memory.read_truth_file(project_id, name)
    return data


@router.get("/{project_id}/truth/{name}.md")
async def read_truth_file_markdown(project_id: str, name: str, request: Request):
    """读取单个真相文件的 Markdown 人类可读投影。"""
    from fastapi.responses import PlainTextResponse

    memory = request.app.state.memory
    if name not in TRUTH_FILE_NAMES:
        raise HTTPException(400, f"无效的真相文件名: {name}，有效值: {TRUTH_FILE_NAMES}")
    data = memory.read_truth_file(project_id, name)
    if data is None:
        memory.init_truth_files(project_id)
        data = memory.read_truth_file(project_id, name)
    model_cls = TRUTH_FILE_MODELS[name]
    instance = model_cls(**data)
    md = instance.to_markdown()
    return PlainTextResponse(md, media_type="text/markdown; charset=utf-8")


@router.put("/{project_id}/truth/{name}")
async def update_truth_file(project_id: str, name: str, body: dict, request: Request):
    """更新单个真相文件（Pydantic 校验后落盘）。"""
    memory = request.app.state.memory
    if name not in TRUTH_FILE_NAMES:
        raise HTTPException(400, f"无效的真相文件名: {name}，有效值: {TRUTH_FILE_NAMES}")
    proj = memory.get_project(project_id)
    if proj is None:
        raise HTTPException(404, f"项目 {project_id} 不存在")
    try:
        memory.write_truth_file(project_id, name, body)
    except Exception as exc:
        raise HTTPException(422, f"数据校验失败: {exc}") from exc
    return {"status": "ok", "name": name}


@router.post("/{project_id}/truth/init")
async def init_truth_files(project_id: str, request: Request):
    """初始化项目全部 7 个真相文件（已存在的文件不会被覆盖）。"""
    memory = request.app.state.memory
    proj = memory.get_project(project_id)
    if proj is None:
        raise HTTPException(404, f"项目 {project_id} 不存在")
    memory.init_truth_files(project_id)
    files_info = memory.list_truth_files(project_id)
    return TruthFileIndex(project_id=project_id, files=files_info)
