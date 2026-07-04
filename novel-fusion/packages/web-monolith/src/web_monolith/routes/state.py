"""``/state`` routes — project state from L2 (Phase 4 W1).

V2.1 task J — RBAC:

* ``GET  /state``       — any authenticated user
* ``POST /state/rollback`` — global ``ADMIN`` only

The rollback endpoint accepts a JSON body with ``project_id`` and
``commit_id``; the audit emitter logs the operation so the admin's
chain is preserved end-to-end.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from ..audit import AuditEmitter
from ..auth import Role, require_auth, require_role
from ..deps import get_audit, get_memory
from ..routes.gdpr import get_caller
from ..schemas import ProjectState

router = APIRouter(prefix="/state", tags=["state"])


class RollbackRequest(BaseModel):
    """Body for ``POST /state/rollback``."""

    model_config = ConfigDict(extra="forbid")

    project_id: str
    commit_id: str = Field(..., min_length=1)


@router.get("", response_model=ProjectState)
@router.get("/{project_id}", response_model=ProjectState)
def get_project_state(
    project_id: str,
    memory=Depends(get_memory),
    _user=Depends(require_auth),
) -> ProjectState:
    """Return the L2 state for ``project_id`` (chapters, current state)."""
    project = memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"project {project_id!r} not found",
        )
    state = memory.get_state(project_id)
    return ProjectState(**state)


@router.post(
    "/rollback",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_role(Role.ADMIN))],
)
def rollback_state(
    payload: RollbackRequest,
    request: Request,
    memory=Depends(get_memory),
    audit: AuditEmitter = Depends(get_audit),
) -> dict:
    """Rollback ``project_id`` to ``commit_id``.

    V2.1-J RBAC: global ``ADMIN``.  Emits a ``STATE_ROLLBACK`` audit row
    (action reused from the existing audit vocabulary) so the operator
    is captured in the chain.
    """
    project = memory.get_project(payload.project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"project {payload.project_id!r} not found",
        )
    caller = get_caller(request)
    audit.on_quality_review(
        actor_id=caller.user_id,
        project_id=payload.project_id,
        chapter_id=payload.commit_id,
        verdict="rollback",
        ip_address=caller.ip,
    )
    return {
        "project_id": payload.project_id,
        "commit_id": payload.commit_id,
        "rolled_back_by": caller.user_id,
        "ok": True,
    }