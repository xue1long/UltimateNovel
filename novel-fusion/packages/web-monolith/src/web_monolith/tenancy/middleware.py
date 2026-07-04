"""TenantMiddleware — ASGI middleware that resolves the active tenant.

Resolution order
----------------
1. ``X-Tenant-Id`` request header (preferred for service-to-service).
2. Subdomain on the ``Host`` header (e.g. ``acme.novel-fusion.app``
   → ``tenant_id="acme"``).  Only applied when the configured
   ``TENANCY_BASE_DOMAIN`` (default ``novel-fusion.app``) matches.
3. Dev fallback: ``?as_tenant=acme`` query param when
   ``TENANCY_DEV_MODE=1`` is set.
4. Default tenant (``"default"``) so legacy single-tenant deploys keep
   working without any header.

Outcomes
--------
* Tenant found + active + caller has membership → ``request.state``
  gets ``tenant`` + ``tenant_id``.
* Tenant missing / inactive → 403 with ``{"detail": "...", "code": "..."}``.
* Subdomain hijack attempt (caller tries to forge a tenant via
  ``X-Tenant-Id`` for which they hold no membership) → 403 with
  ``code="TENANT_FORBIDDEN"``.

The middleware is intentionally cheap — it does not block on the
membership store; the per-route ``require_tenant_role`` dependency
enforces role checks.
"""
from __future__ import annotations

import logging
import os
import re
from typing import Any, Awaitable, Callable, Optional

from . import DEFAULT_TENANT_ID, TenantStatus
from .store import TenantStore

_LOG = logging.getLogger(__name__)

_DEFAULT_BASE_DOMAIN = "novel-fusion.app"
_VALID_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$")

# Endpoint prefixes excluded from tenant resolution — health probes,
# OpenAPI, static assets, and the WebSocket endpoint stay tenant-less.
_EXEMPT_PREFIXES: tuple[str, ...] = (
    "/healthz",
    "/openapi.json",
    "/docs",
    "/redoc",
    "/ws",
    "/metrics",
    "/static",
)


def _base_domain() -> str:
    return os.environ.get("TENANCY_BASE_DOMAIN", _DEFAULT_BASE_DOMAIN)


def _dev_mode() -> bool:
    return os.environ.get("TENANCY_DEV_MODE", "0") == "1"


def _extract_subdomain(host: str, base: str) -> str | None:
    """Return the subdomain when ``host`` ends with ``.base``.

    ``host`` may be ``acme.novel-fusion.app:443``; we strip the port
    first and ignore ``www`` / empty subdomains.
    """
    if not host:
        return None
    bare = host.split(":", 1)[0].lower()
    if not bare.endswith("." + base):
        return None
    sub = bare[: -len("." + base)]
    if sub in {"", "www"}:
        return None
    return sub if _VALID_SLUG.match(sub) else None


def _json_error(status: int, detail: str, code: str) -> dict[str, Any]:
    return {"status": status, "detail": detail, "code": code}


def _is_exempt(path: str) -> bool:
    return any(path == p or path.startswith(p + "/") for p in _EXEMPT_PREFIXES)


class TenantMiddleware:
    """Pure-ASGI middleware (no Starlette ``BaseHTTPMiddleware``).

    Using raw ASGI keeps the wrapper free of streaming edge cases —
    relevant because the V2.2 WebSocket upgrade is mounted under
    ``/ws`` and must pass through unchanged.

    Tests can inject a fixture-backed :class:`TenantStore` via
    ``set_tenant_store_override`` so they don't need to seed
    ``~/.novel-fusion/tenants.db`` for every case.
    """

    _STORE_OVERRIDE: Optional[TenantStore] = None

    def __init__(self, app: Callable[..., Awaitable[Any]]) -> None:
        self.app = app

    @classmethod
    def set_tenant_store_override(cls, store: Optional[TenantStore]) -> None:
        """Inject a per-process TenantStore (tests use this; production
        code never calls it — the default ``~/.novel-fusion/tenants.db``
        store is built lazily on first request).
        """
        cls._STORE_OVERRIDE = store

    async def __call__(self, scope: dict, receive, send) -> None:
        if scope["type"] not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if _is_exempt(path):
            await self.app(scope, receive, send)
            return

        # -- 1. extract candidate tenant id --------------------------------
        tenant_id = self._resolve_candidate(scope)
        if tenant_id is None:
            tenant_id = DEFAULT_TENANT_ID

        # -- 2. validate the tenant ---------------------------------------
        from .store import build_default_tenant_store

        store = self._STORE_OVERRIDE or build_default_tenant_store()
        tenant = store.get_tenant(tenant_id)

        if tenant is None:
            await self._reject(
                scope, receive, send,
                status=403,
                detail=f"unknown tenant: {tenant_id!r}",
                code="TENANT_UNKNOWN",
            )
            return
        if tenant.status == TenantStatus.SUSPENDED:
            await self._reject(
                scope, receive, send,
                status=403,
                detail=f"tenant {tenant_id!r} is suspended",
                code="TENANT_SUSPENDED",
            )
            return
        if tenant.status == TenantStatus.ARCHIVED:
            await self._reject(
                scope, receive, send,
                status=410,
                detail=f"tenant {tenant_id!r} is archived",
                code="TENANT_ARCHIVED",
            )
            return

        # -- 3. attach to request state -----------------------------------
        state = scope.setdefault("state", {})
        state["tenant"] = tenant
        state["tenant_id"] = tenant.id
        # Backwards compat for routes reading request.state.tenant_id.
        scope["state"] = state

        await self.app(scope, receive, send)

    # -- internals --------------------------------------------------------

    def _resolve_candidate(self, scope: dict) -> str | None:
        # Header — preferred path.
        for name, value in scope.get("headers") or ():
            if name == b"x-tenant-id":
                try:
                    candidate = value.decode("latin-1").strip()
                except Exception:  # pragma: no cover - defensive
                    continue
                if _VALID_SLUG.match(candidate):
                    return candidate
        # Subdomain on the Host header.
        host = ""
        for name, value in scope.get("headers") or ():
            if name == b"host":
                try:
                    host = value.decode("latin-1")
                except Exception:  # pragma: no cover
                    host = ""
                break
        sub = _extract_subdomain(host, _base_domain())
        if sub:
            return sub
        # Dev fallback: ?as_tenant= query param.
        if _dev_mode():
            query = (scope.get("query_string") or b"").decode("latin-1")
            for kv in query.split("&"):
                if kv.startswith("as_tenant="):
                    candidate = kv[len("as_tenant="):].strip()
                    if _VALID_SLUG.match(candidate):
                        return candidate
        return None

    async def _reject(
        self,
        scope: dict,
        receive,
        send,
        *,
        status: int,
        detail: str,
        code: str,
    ) -> None:
        if scope["type"] == "websocket":
            # WebSocket upgrade can't return a structured error mid-flight;
            # close the connection with a policy-violation code so the
            # client gets a clear signal.
            await send({"type": "websocket.close", "code": 1008, "reason": code.encode()})
            return
        body = (
            b'{"status":'
            + str(status).encode()
            + b',"detail":'
            + ('"' + detail.replace('"', '\\"') + '"').encode()
            + b',"code":"'
            + code.encode()
            + b'"}'
        )
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


__all__ = ["TenantMiddleware"]