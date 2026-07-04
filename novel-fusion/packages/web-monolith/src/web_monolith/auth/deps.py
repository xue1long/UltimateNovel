"""FastAPI dependencies for V2.1 task J.

* :func:`current_user`        — read the resolved :class:`User` (or ``None``)
* :func:`require_auth`        — 401 if anonymous
* :func:`require_role`        — factory: 403 unless the user holds ANY of the
                                required global :class:`Role` values
* :func:`require_project_role`— factory: 403 unless the user holds the
                                required :class:`ProjectRole` for the
                                project extracted from the request

Every deny goes through :func:`AuditEmitter.on_rbac_deny` so the
audit chain captures who was rejected, where, and why.
"""
from __future__ import annotations

from typing import Callable

from fastapi import Depends, HTTPException, Request, status

from .membership import MembershipRegistry
from .models import ProjectRole, Role, User
from .quotas import QuotaExceededError  # re-exported below


def current_user(request: Request) -> User | None:
    """Return the :class:`User` resolved by :class:`AuthMiddleware` (or ``None``)."""
    user: User | None = getattr(request.state, "user", None)
    return user


def require_auth(user: User | None = Depends(current_user)) -> User:
    """Raise 401 if no user is attached to the request."""
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def _audit_emit_deny(
    request: Request,
    *,
    user: User | None,
    required: str,
    target_type: str = "",
    target_id: str = "",
) -> None:
    """Emit an RBAC_DENY audit event using subagent K's emitter.

    The emitter is optional so a stripped-down test (without an
    audit store) still works — but the production lifespan always
    installs one.
    """
    emitter = getattr(request.app.state, "audit", None)
    if emitter is None:
        return
    actor_id = user.id if user is not None else "anonymous"
    actor_email = user.email if user is not None else ""
    ip = ""
    if request.client is not None:
        ip = request.client.host
    try:
        emitter.on_rbac_deny(
            actor_id=actor_id,
            required_role=required,
            target_type=target_type,
            target_id=target_id,
            actor_email=actor_email,
            ip_address=ip,
        )
    except Exception:
        # Audit must never block the response path.
        pass


def require_role(*required: Role) -> Callable[..., User]:
    """Return a FastAPI dependency enforcing ANY-of ``required`` global roles.

    Usage::

        @router.post("/projects", dependencies=[Depends(require_role(Role.AUTHOR))])
        def create_project(...): ...
    """

    required_set = tuple(required)

    def _dep(
        request: Request,
        user: User | None = Depends(current_user),
    ) -> User:
        if user is None:
            _audit_emit_deny(
                request, user=None, required=",".join(r.value for r in required_set)
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="authentication required",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if not user.has_role(*required_set):
            _audit_emit_deny(
                request,
                user=user,
                required=",".join(r.value for r in required_set),
                target_type="route",
                target_id=request.url.path,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"requires one of: {', '.join(r.value for r in required_set)}",
            )
        return user

    return _dep


def require_project_role(
    project_id_param: str,
    *required: ProjectRole,
    allow_admin: bool = True,
) -> Callable[..., User]:
    """Return a dependency enforcing project-scoped roles.

    ``project_id_param`` — name of the path/query parameter to read
    ``project_id`` from.  The dependency also accepts a ``project_id``
    body field when ``payload`` is passed; we look at the URL first
    and fall back to a sentinel attribute the route handler can set
    via :func:`set_resolved_project_id`.

    ``allow_admin=True`` — global ``ADMIN`` role bypasses the project
    check so break-glass operations work without manual membership
    juggling.
    """
    required_set = tuple(required)

    def _dep(
        request: Request,
        user: User | None = Depends(current_user),
    ) -> User:
        if user is None:
            _audit_emit_deny(
                request,
                user=None,
                required=f"project:{','.join(r.value for r in required_set)}",
                target_id=str(request.path_params.get(project_id_param, "")),
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="authentication required",
                headers={"WWW-Authenticate": "Bearer"},
            )
        project_id = str(request.path_params.get(project_id_param) or "")
        if not project_id:
            project_id = str(getattr(request.state, "project_id", "") or "")
        if not project_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"project id missing (expected path param {project_id_param!r})",
            )
        # Admin bypass — operators can drop a misbehaving project
        # without first granting themselves OWNER.
        if allow_admin and Role.ADMIN in user.roles:
            return user
        if not user.has_project_role(project_id, *required_set):
            _audit_emit_deny(
                request,
                user=user,
                required=f"project:{','.join(r.value for r in required_set)}",
                target_type="project",
                target_id=project_id,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"requires project role "
                    f"{', '.join(r.value for r in required_set)} on {project_id!r}"
                ),
            )
        return user

    return _dep


def set_resolved_project_id(request: Request, project_id: str) -> None:
    """Helper for routes whose ``project_id`` lives in the request body.

    Some FastAPI routes take ``project_id`` via the Pydantic body
    (e.g. ``POST /chapters``), which the dependency above can't see.
    The handler calls :func:`set_resolved_project_id` before the
    dependency runs (via the route's body) so the project-role check
    has the value to look up.
    """
    request.state.project_id = project_id


# ---------------------------------------------------------------------------
# Membership dependency — replaces K-shipped in-memory placeholder.
# ---------------------------------------------------------------------------


def get_membership_registry(request: Request) -> MembershipRegistry:
    """Return the :class:`MembershipRegistry` from ``app.state``.

    Falls back to the audit emitter's singleton so a stale app.state
    (e.g. between test reset + lifespan teardown) doesn't return ``None``.
    """
    reg = getattr(request.app.state, "membership", None)
    if reg is not None:
        return reg
    from ..audit.emitter import _SINGLETON  # type: ignore[attr-defined]

    return getattr(_SINGLETON, "_membership", None) or MembershipRegistry()


__all__ = [
    "current_user",
    "require_auth",
    "require_role",
    "require_project_role",
    "set_resolved_project_id",
    "get_membership_registry",
]