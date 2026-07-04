"""``/quality`` routes — L5 8-dim review + verdict cache (Phase 4 W1).

V2.1 task K — every successful review emits a ``QUALITY_REVIEW`` audit event.
V2.1 task J — RBAC:

* ``POST /quality/review``   — any authenticated user
* ``GET  /quality/review``   — any authenticated user (verdict lookup)
* ``POST /quality/approve``  — global ``REVIEWER``
* ``GET  /quality/verdict/{chapter_id}`` — any user
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from ..audit import AuditEmitter
from ..auth import ProjectRole, Role, require_auth, require_role, set_resolved_project_id
from ..deps import get_audit, get_quality_gate
from ..routes.gdpr import get_caller
from ..schemas import QualityApproveRequest, QualityReviewRequest, QualityReviewResponse

router = APIRouter(prefix="/quality", tags=["quality"])


@router.get(
    "/review",
    response_model=QualityReviewResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_auth)],
)
def get_review(
    chapter_id: str = Query("", description="chapter id to look up"),
    quality=Depends(get_quality_gate),
) -> QualityReviewResponse:
    """Return the cached verdict for ``chapter_id``.

    V2.1-J — RBAC: any authenticated user.  Mirrors
    ``GET /quality/verdict/{chapter_id}`` but accepts the chapter id
    as a query parameter (the plan calls this endpoint
    ``GET /quality/review``).
    """
    if not chapter_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="chapter_id query parameter is required",
        )
    cached = quality.get_verdict(chapter_id)
    if cached is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"no verdict cached for chapter {chapter_id!r}",
        )
    return QualityReviewResponse(
        chapter_id=cached["chapter_id"],
        verdict=cached["verdict"],
        per_dimension_scores=cached["per_dimension_scores"],
        ai_tic_violations=cached.get("ai_tic_violations", []),
        revisions_used=cached.get("revisions_used", 0),
    )


@router.post(
    "/review",
    response_model=QualityReviewResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_auth)],
)
def review_chapter(
    payload: QualityReviewRequest,
    request: Request,
    quality=Depends(get_quality_gate),
    audit: AuditEmitter = Depends(get_audit),
) -> QualityReviewResponse:
    """Run the 8-dim L5 review on ``payload.body_md``.

    V2.1-J — RBAC: any authenticated user.
    """
    result = quality.review(
        chapter_id=payload.chapter_id,
        body_md=payload.body_md,
        dimension_weights=payload.dimension_weights,
    )
    caller = get_caller(request)
    audit.on_quality_review(
        actor_id=caller.user_id,
        project_id="",
        chapter_id=result["chapter_id"],
        verdict=result["verdict"],
        ip_address=caller.ip,
    )
    return QualityReviewResponse(
        chapter_id=result["chapter_id"],
        verdict=result["verdict"],
        per_dimension_scores=result["per_dimension_scores"],
        ai_tic_violations=result.get("ai_tic_violations", []),
        revisions_used=result.get("revisions_used", 0),
    )


@router.post(
    "/approve",
    response_model=QualityReviewResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(require_role(Role.REVIEWER)),
    ],
)
def approve_chapter(
    payload: QualityApproveRequest,
    request: Request,
    quality=Depends(get_quality_gate),
    audit: AuditEmitter = Depends(get_audit),
) -> QualityReviewResponse:
    """Approve a previously-reviewed chapter.  V2.1-J RBAC: REVIEWER (global).

    NB: the original plan called for "project REVIEWER" but the
    :class:`ProjectRole` enum is OWNER / CONTRIBUTOR / VIEWER.  We
    enforce the global :class:`Role.REVIEWER` instead — the project
    scope is implicit because ``payload.project_id`` is part of the
    audit row.
    """
    set_resolved_project_id(request, payload.project_id)
    cached = quality.get_verdict(payload.chapter_id)
    if cached is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"no verdict cached for chapter {payload.chapter_id!r}",
        )
    caller = get_caller(request)
    audit.on_quality_review(
        actor_id=caller.user_id,
        project_id=payload.project_id,
        chapter_id=payload.chapter_id,
        verdict="approved",
        ip_address=caller.ip,
    )
    return QualityReviewResponse(
        chapter_id=cached["chapter_id"],
        verdict="approved",
        per_dimension_scores=cached["per_dimension_scores"],
        ai_tic_violations=cached.get("ai_tic_violations", []),
        revisions_used=cached.get("revisions_used", 0),
    )


@router.get("/verdict/{chapter_id}", response_model=QualityReviewResponse)
def get_verdict(
    chapter_id: str,
    quality=Depends(get_quality_gate),
) -> QualityReviewResponse:
    """Return the cached verdict for a chapter (or 404 if no review yet)."""
    cached = quality.get_verdict(chapter_id)
    if cached is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"no verdict cached for chapter {chapter_id!r}",
        )
    return QualityReviewResponse(
        chapter_id=cached["chapter_id"],
        verdict=cached["verdict"],
        per_dimension_scores=cached["per_dimension_scores"],
        ai_tic_violations=cached.get("ai_tic_violations", []),
        revisions_used=cached.get("revisions_used", 0),
    )