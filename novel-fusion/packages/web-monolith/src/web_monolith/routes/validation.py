"""/quality validation — Task 5.3 Post-Write Validator + Foundation Reviewer。

- ``POST /quality/validate/{chapter_id}`` — 运行 11 条硬规则 + 重复度 + 段落漂移度
- ``POST /quality/foundation/{project_id}`` — 整书结构评审（5 维）

两者均幂等无副作用 — 不写入真相文件、不修改章节状态、不发审计事件。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status

from ..auth import require_auth
from ..deps import get_memory
from ..schemas_validation import (
    FoundationScore,
    PostWriteRequest,
    PostWriteResult,
)
from ..services.foundation_reviewer import FoundationReviewer
from ..services.post_write_validator import PostWriteValidator

router = APIRouter(prefix="/quality", tags=["质量审查", "结构评审"])


@router.post(
    "/validate/{chapter_id}",
    response_model=PostWriteResult,
    status_code=status.HTTP_200_OK,
    summary="写后硬规则校验（Task 5.3）",
    description=(
        "对单章正文运行 11 条硬规则（无 LLM 成本）+ 跨章 4-gram 重复度 + "
        "章节内段落漂移度。返回每条规则的 pass/fail 映射、违规列表与综合 "
        "裁定 pass/revise/block。真相文件（character_matrix / particle_ledger "
        "/ current_state / pending_hooks）读取是 best-effort，缺失时对应规则 "
        "直接 pass。"
    ),
    dependencies=[Depends(require_auth)],
)
def validate_chapter(
    chapter_id: str,
    payload: PostWriteRequest,
    request: Request,
) -> PostWriteResult:
    """Run 11-rule post-write validation on a single chapter."""
    memory = request.app.state.memory
    validator = PostWriteValidator(memory=memory)
    return validator.validate(
        chapter_text=payload.chapter_text,
        chapter_id=chapter_id,
        project_id=payload.project_id,
        target_words=payload.target_words,
    )


@router.post(
    "/foundation/{project_id}",
    response_model=FoundationScore,
    status_code=status.HTTP_200_OK,
    summary="整书结构评审（Task 5.3）",
    description=(
        "聚合项目全部章节 + 真相文件，从 5 个维度评审全书结构性完整性："
        "character_consistency / plot_coherence / foreshadow_integrity / "
        "word_budget_fidelity / tone_consistency。返回加权综合分 (overall)、"
        "改进建议列表 (recommendations) 与各章评分明细 (chapter_scores)。"
    ),
    dependencies=[Depends(require_auth)],
)
def foundation_review(
    project_id: str,
    request: Request,
    _memory=Depends(get_memory),
) -> FoundationScore:
    """Run 5-dimension foundation review across the entire project."""
    memory = request.app.state.memory
    reviewer = FoundationReviewer(memory=memory)
    return reviewer.review(project_id=project_id)


__all__ = ["router"]