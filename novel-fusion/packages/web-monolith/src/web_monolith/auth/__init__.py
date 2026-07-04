"""Authentication + authorisation subsystem for V2.1 task J.

Public surface:

* :mod:`.models`      — :class:`User`, :class:`Role`, :class:`ProjectRole`
* :mod:`.providers`   — :class:`OIDCProvider`, :class:`SAMLProvider`,
                        :class:`LocalProvider`, :class:`AuthProviderRegistry`
* :mod:`.middleware`  — :class:`AuthMiddleware` (ASGI), Bearer + JWKS verification
* :mod:`.deps`        — FastAPI dependencies: ``current_user``, ``require_auth``,
                        ``require_role``, ``require_project_role``
* :mod:`.membership`  — :class:`MembershipRegistry` (SQLite-backed;
                        supersedes the in-memory K-shipped placeholder)
* :mod:`.quotas`      — :class:`QuotaConfig`, :class:`QuotaChecker`,
                        :class:`QuotaResult`, :class:`QuotaExceededError`

Header contract
---------------
The middleware populates ``request.state.user`` (a :class:`User` or
``None``) **and** the canonical headers consumed by subagent K's
audit + GDPR layer:

* ``X-User-Id``    — actor UUID4 hex
* ``X-User-Roles`` — comma-separated :class:`Role` values
* ``X-User-Email`` — actor email (PII — empty for anonymous)

The ``request.state.audit_actor`` namedtuple mirrors the same fields
so handlers can pass a single object to :func:`AuditEmitter.on_*`
helpers without re-reading headers.
"""
from __future__ import annotations

from .config import IdPConfig, map_group_to_role
from .deps import (
    current_user,
    require_auth,
    require_project_role,
    require_role,
    set_resolved_project_id,
)
from .discovery import (
    DEFAULT_CLOCK_SKEW_TOLERANCE_S,
    JWKSet,
    OIDCDiscovery,
    check_token_clock_skew,
    clear_discovery_cache,
    clear_jwks_cache,
    clock_skew_check,
    discover_oidc_provider,
    verify_jwks_signature,
)
from .jit import (
    JITProvisioner,
    SUPPORTED_EVENTS,
    compute_scim_signature,
    handle_scim_event,
    verify_scim_signature,
)
from .membership import MembershipRegistry
from .middleware import AuthMiddleware, audit_actor_from_state
from .migration import import_from_local_csv
from .models import ProjectRole, Role, User
from .providers import (
    AuthProviderRegistry,
    Auth0Provider,
    AzureADProvider,
    LocalProvider,
    OIDCProvider,
    OktaProvider,
    SAMLProvider,
)
from .quotas import (
    QuotaChecker,
    QuotaConfig,
    QuotaExceededError,
    QuotaResult,
)

__all__ = [
    # models
    "Role",
    "ProjectRole",
    "User",
    # providers
    "AuthProviderRegistry",
    "LocalProvider",
    "OIDCProvider",
    "SAMLProvider",
    "OktaProvider",
    "Auth0Provider",
    "AzureADProvider",
    # middleware
    "AuthMiddleware",
    "audit_actor_from_state",
    # deps
    "current_user",
    "require_auth",
    "require_role",
    "require_project_role",
    "set_resolved_project_id",
    # membership
    "MembershipRegistry",
    # quotas
    "QuotaConfig",
    "QuotaChecker",
    "QuotaResult",
    "QuotaExceededError",
    # V2.3 — external IdP integration
    "IdPConfig",
    "map_group_to_role",
    "OIDCDiscovery",
    "JWKSet",
    "discover_oidc_provider",
    "verify_jwks_signature",
    "clock_skew_check",
    "check_token_clock_skew",
    "DEFAULT_CLOCK_SKEW_TOLERANCE_S",
    "clear_discovery_cache",
    "clear_jwks_cache",
    "JITProvisioner",
    "SUPPORTED_EVENTS",
    "compute_scim_signature",
    "verify_scim_signature",
    "handle_scim_event",
    "import_from_local_csv",
]