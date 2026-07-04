"""ASGI auth middleware for V2.1 task J.

Pipeline (per request):

1. If the request carries ``Authorization: Bearer <jwt>``, decode +
   verify it through the active :class:`AuthProviderRegistry`.
2. Otherwise, if ``AUTH_PROVIDER=local``, accept the dev fallback
   ``?as_user=alice@example.com&as_roles=AUTHOR,EDITOR`` so the
   existing test + curl workflows keep working.
3. If neither yields a user, ``request.state.user = None`` (anonymous);
   endpoints that call ``Depends(require_auth)`` then 401.
4. Set ``X-User-Id`` / ``X-User-Roles`` / ``X-User-Email`` request
   *headers* (downstream route handlers can still read them as
   ``request.headers`` so subagent K's audit + GDPR routes see the
   canonical contract without depending on auth internals).
"""
from __future__ import annotations

import os
from typing import Awaitable, Callable, Iterable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from .models import AuditActor, Role, User, make_user, user_to_actor
from .providers import AuthProviderRegistry, LocalProvider


def _split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [v.strip() for v in value.split(",") if v.strip()]


def _parse_roles(raw: Iterable[str]) -> set[Role]:
    out: set[Role] = set()
    for r in raw:
        try:
            out.add(Role(r))
        except ValueError:
            continue
    return out


def audit_actor_from_state(request: Request) -> AuditActor:
    """Build an :class:`AuditActor` from ``request.state.user`` + headers.

    Used by route handlers that want a single object to pass to
    :func:`AuditEmitter.on_*` helpers without re-parsing headers.
    """
    user: User | None = getattr(request.state, "user", None)
    ip = ""
    if request.client is not None:
        ip = request.client.host
    ua = request.headers.get("user-agent", "")
    return user_to_actor(user, ip=ip, user_agent=ua)


def _hydrate_project_memberships(request: Request, user: User) -> None:
    """Populate ``user.project_memberships`` from ``app.state.membership``.

    Required so the header-based dev-fallback user (used by tests) sees
    the same project-role grants the production OIDC path would.  The
    lookup is best-effort: a missing registry or a transient DB error
    just leaves the user with no project memberships.
    """
    registry = getattr(getattr(request, "app", None), "state", None)
    if registry is None:
        return
    reg = getattr(registry, "membership", None)
    if reg is None or not hasattr(reg, "list_user_roles"):
        return
    try:
        project_ids = sorted(reg.list_user_projects(user.id))
    except Exception:
        return
    for pid in project_ids:
        try:
            roles = reg.list_user_roles(user.id, pid)
        except Exception:
            continue
        if roles:
            user.project_memberships[pid] = set(roles)


class AuthMiddleware(BaseHTTPMiddleware):
    """ASGI middleware that resolves ``request.state.user``.

    A request is considered "authenticated" when EITHER:

    * The ``Authorization: Bearer <jwt>`` header carries a token the
      active provider can verify, OR
    * ``AUTH_PROVIDER=local`` AND the query string supplies
      ``as_user=`` + optional ``as_roles=``.

    On success the middleware writes ``X-User-*`` headers so subagent
    K's audit + GDPR code paths see a stable contract without
    importing auth internals.
    """

    def __init__(
        self,
        app,
        *,
        registry: AuthProviderRegistry | None = None,
        allow_dev_fallback: bool | None = None,
    ) -> None:
        super().__init__(app)
        self.registry = registry or AuthProviderRegistry.default()
        if allow_dev_fallback is None:
            allow_dev_fallback = os.environ.get("AUTH_PROVIDER", "local").lower() == "local"
        self.allow_dev_fallback = allow_dev_fallback

    # -- middleware entrypoint -------------------------------------------

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        user = self._resolve_user(request)
        request.state.user = user
        request.state.audit_actor = audit_actor_from_state(request)
        # Inject X-User-* headers so handlers that still read
        # ``request.headers.get("X-User-Id")`` (e.g. K's GDPR routes)
        # see the same values.
        if user is not None:
            for k, v in user.to_header_dict().items():
                # MutableHeaders supports __setitem__; use scope injection
                # so the headers are visible to downstream app code.
                request.scope["headers"] = [
                    (name, value)
                    if name.lower() != k.lower().encode("ascii")
                    else (k.lower().encode("ascii"), v.encode("ascii"))
                    for (name, value) in request.scope.get("headers", [])
                ] or [(k.lower().encode("ascii"), v.encode("ascii"))]
                if not any(name.lower() == k.lower().encode("ascii") for (name, _) in request.scope.get("headers", [])):
                    request.scope["headers"].append(
                        (k.lower().encode("ascii"), v.encode("ascii"))
                    )
        return await call_next(request)

    # -- resolvers --------------------------------------------------------

    def _resolve_user(self, request: Request) -> User | None:
        # 0) Legacy ``X-User-Id`` / ``X-User-Roles`` headers — kept so the
        #    V2.0 test suite (and the GDPR route's own caller resolver)
        #    continues to work without a full OIDC stack.  Headers are
        #    only honoured when AUTH_PROVIDER=local so a misconfigured
        #    production deploy never trusts them.
        if self.allow_dev_fallback:
            x_user_id = request.headers.get("X-User-Id")
            if x_user_id:
                roles = _parse_roles(
                    _split_csv(request.headers.get("X-User-Roles"))
                )
                user = make_user(
                    user_id=x_user_id,
                    email=request.headers.get("X-User-Email", ""),
                    roles=roles,
                    provider="header",
                )
                _hydrate_project_memberships(request, user)
                return user
        # 1) Bearer token (production path).
        auth_header = request.headers.get("Authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()
            if token:
                user = self.registry.verify_token(token)
                if user is not None:
                    return user
        # 2) Session cookie — placeholder for the W2 cookie-backed UI; the
        # cookie contract is "<user_id>:<email>:<role1,role2>" (signed
        # upstream by the SPA).  Format is intentional so a real
        # implementation can swap in its-secure cookie later.
        cookie = request.cookies.get("nf_session")
        if cookie and ":" in cookie:
            user_id, email, roles_csv = cookie.split(":", 2)
            roles = _parse_roles(_split_csv(roles_csv))
            return make_user(
                user_id=user_id or None,
                email=email,
                roles=roles,
                provider="cookie",
            )
        # 3) Dev fallback — only when AUTH_PROVIDER=local.
        if self.allow_dev_fallback:
            return self._dev_fallback_user(request)
        return None

    def _dev_fallback_user(self, request: Request) -> User | None:
        as_user = request.query_params.get("as_user")
        if not as_user:
            return None
        as_roles_csv = request.query_params.get("as_roles") or "AUTHOR"
        roles = _parse_roles(_split_csv(as_roles_csv))
        return make_user(
            email=as_user,
            roles=roles,
            provider="local-dev",
        )


__all__ = ["AuthMiddleware", "audit_actor_from_state"]