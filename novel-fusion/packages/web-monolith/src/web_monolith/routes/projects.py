"""``/projects`` routes — Phase 4 W1 in-memory project store.

* ``POST /projects``               — create
* ``GET  /projects``               — list
* ``GET  /projects/{project_id}``  — fetch one (404 if missing)
* ``DELETE /projects/{project_id}``— delete (V2.1-J: ADMIN OR project OWNER)

V2.1 task K — every successful create emits an audit event.
V2.1 task J — POST requires AUTHOR; DELETE requires ADMIN OR project OWNER.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status

from ..audit import AuditEmitter
from ..auth import ProjectRole, Role, require_auth, require_project_role, require_role
from ..deps import get_audit, get_memory
from ..routes.gdpr import get_caller
from ..schemas import ProjectCreate, ProjectRead

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post(
    "",
    response_model=ProjectRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role(Role.AUTHOR))],
)
def create_project(
    payload: ProjectCreate,
    request: Request,
    memory=Depends(get_memory),
    audit: AuditEmitter = Depends(get_audit),
    user=Depends(require_auth),
) -> ProjectRead:
    """Create a new project.  Body: ``ProjectCreate``.

    V2.1-J — RBAC: AUTHOR (or any higher role).  The new creator is
    automatically granted OWNER on the new project so subsequent
    DELETE / commit / review calls work without manual membership
    provisioning.
    """
    project = memory.create_project(payload.name, payload.description)
    caller = get_caller(request)
    # Auto-add creator to the project membership registry so the GDPR
    # forget endpoint can later drop them without touching auth state.
    audit.membership.add(caller.user_id, project["id"])
    # V2.1-J — also seed the role-aware registry on app.state.
    membership_registry = getattr(request.app.state, "membership", None)
    if membership_registry is not None and hasattr(membership_registry, "grant"):
        try:
            membership_registry.grant(user.id, project["id"], ProjectRole.OWNER)
        except Exception:
            pass
    audit.on_project_create(
        actor_id=caller.user_id,
        project_id=project["id"],
        ip_address=caller.ip,
    )
    return ProjectRead(**project)


@router.get("", response_model=list[ProjectRead])
def list_projects(
    memory=Depends(get_memory),
    _user=Depends(require_auth),
) -> list[ProjectRead]:
    """Return all known projects (any authenticated user)."""
    return [ProjectRead(**p) for p in memory.list_projects()]


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(
    project_id: str,
    memory=Depends(get_memory),
    _user=Depends(require_auth),
) -> ProjectRead:
    """Return a single project or 404 if it does not exist."""
    project = memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"project {project_id!r} not found",
        )
    return ProjectRead(**project)


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[
        Depends(require_project_role("project_id", ProjectRole.OWNER, allow_admin=True))
    ],
)
def delete_project(
    project_id: str,
    request: Request,
    memory=Depends(get_memory),
    audit: AuditEmitter = Depends(get_audit),
    user=Depends(require_auth),
) -> None:
    """Delete a project.  RBAC: ADMIN OR project OWNER.

    Phase 4 W1 ships an in-memory store without a public delete, so
    this endpoint is currently a no-op stub that emits the audit row
    — the persistence layer (V2.2 follow-up) will own the on-disk
    cleanup.
    """
    project = memory.get_project(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"project {project_id!r} not found",
        )
    caller = get_caller(request)
    audit.on_project_delete(
        actor_id=caller.user_id,
        project_id=project_id,
        ip_address=caller.ip,
    )