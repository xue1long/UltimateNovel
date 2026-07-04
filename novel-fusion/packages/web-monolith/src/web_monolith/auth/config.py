"""Runtime configuration for the V2.3 external-IdP integration.

This module is the single source of truth for IdP settings; the auth
provider classes (:class:`OktaProvider`, :class:`Auth0Provider`,
:class:`AzureADProvider`) read from the typed dataclasses defined here
instead of inspecting env vars directly.  That indirection lets the
unit tests construct providers with explicit values, and lets ops
override a single knob (e.g. ``IDP_ADMIN_GROUP``) without rewriting code.

HARD constraint: real IdP credentials are **never** bundled.  Every secret
here is read at runtime from an env var or a file path the operator
points at via ``IDP_CLIENT_SECRET_PATH`` (preferred — avoids leaking
the secret through ``/proc/<pid>/environ`` to anyone who can read it).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Literal

# Default admin-group claim value used to map to Role.ADMIN.  Operators
# can override via the env var below; the value lives here so the
# JITProvisioner + SCIM webhook agree on the mapping without circular
# imports.
DEFAULT_ADMIN_GROUP = "novel-fusion-admins"
DEFAULT_SCOPES = ("openid", "profile", "email", "groups")
DEFAULT_CLOCK_SKEW_TOLERANCE_S = 300
DEFAULT_WEBHOOK_SHARED_SECRET_PATH = "~/.novel-fusion/scim_webhook_secret"
DEFAULT_JWKS_ROTATION_S = 6 * 3600

IdPProviderName = Literal["okta", "auth0", "azure_ad", "local"]


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _read_secret_file(path: str) -> str:
    """Read a secret from ``path`` (expand ``~``); empty if missing.

    The IdP integration prefers file-backed secrets so the operator can
    mount a Kubernetes ``Secret`` (or HashiCorp Vault sidecar) without
    leaking through ``/proc/<pid>/environ``.
    """
    if not path:
        return ""
    try:
        import os as _os

        expanded = _os.path.expanduser(path)
        with open(expanded, "r", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


@dataclass
class IdPConfig:
    """Typed view over the V2.3 IdP environment variables.

    Construction goes through :meth:`from_env` so the unit tests can
    pass keyword arguments and bypass the env var path entirely.
    """

    idp_provider: IdPProviderName = "local"
    idp_issuer_url: str = ""
    idp_client_id: str = ""
    idp_client_secret: str = ""
    idp_client_secret_path: str = ""
    idp_audience: str = ""
    idp_redirect_uri: str = ""
    idp_scopes: tuple[str, ...] = DEFAULT_SCOPES
    idp_admin_group: str = DEFAULT_ADMIN_GROUP
    clock_skew_tolerance_s: int = DEFAULT_CLOCK_SKEW_TOLERANCE_S
    jwks_rotation_s: int = DEFAULT_JWKS_ROTATION_S
    webhook_shared_secret: str = ""
    webhook_shared_secret_path: str = DEFAULT_WEBHOOK_SHARED_SECRET_PATH
    scim_webhook_enabled: bool = False
    # Optional M2M credentials (Okta SCIM / Auth0 Management API / Azure Graph).
    m2m_client_id: str = ""
    m2m_client_secret: str = ""
    m2m_audience: str = ""
    # Azure AD specific.
    azure_tenant_id: str = ""
    azure_b2c_user_flow: str = ""

    # -- field metadata (kept ad-hoc to avoid dataclasses.field overhead) ----

    @property
    def effective_client_secret(self) -> str:
        """Resolve the client secret — file path wins over env var.

        Both are optional; an empty result means the provider must run
        with a public-client flow (PKCE-only, no client secret), which
        is the V2.3 default for Okta SPA + Azure AD SPA.
        """
        if self.idp_client_secret_path:
            secret = _read_secret_file(self.idp_client_secret_path)
            if secret:
                return secret
        return self.idp_client_secret

    @property
    def effective_webhook_secret(self) -> str:
        """Resolve the SCIM webhook shared secret (file > env)."""
        if self.webhook_shared_secret:
            return self.webhook_shared_secret
        if self.webhook_shared_secret_path:
            secret = _read_secret_file(self.webhook_shared_secret_path)
            if secret:
                return secret
        return ""

    # -- constructors --------------------------------------------------------

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "IdPConfig":
        """Build an :class:`IdPConfig` from ``os.environ`` (or a stub for tests)."""
        e = env if env is not None else os.environ
        scopes_raw = e.get("IDP_SCOPES", "")
        if scopes_raw:
            scopes = tuple(s.strip() for s in scopes_raw.split(",") if s.strip())
        else:
            scopes = DEFAULT_SCOPES
        return cls(
            idp_provider=_normalize_provider(e.get("IDP_PROVIDER", "local")),
            idp_issuer_url=e.get("IDP_ISSUER_URL", ""),
            idp_client_id=e.get("IDP_CLIENT_ID", ""),
            idp_client_secret=e.get("IDP_CLIENT_SECRET", ""),
            idp_client_secret_path=e.get("IDP_CLIENT_SECRET_PATH", ""),
            idp_audience=e.get("IDP_AUDIENCE", ""),
            idp_redirect_uri=e.get("IDP_REDIRECT_URI", ""),
            idp_scopes=scopes,
            idp_admin_group=e.get("IDP_ADMIN_GROUP", DEFAULT_ADMIN_GROUP),
            clock_skew_tolerance_s=_env_int(
                "IDP_CLOCK_SKEW_TOLERANCE_S", DEFAULT_CLOCK_SKEW_TOLERANCE_S
            ),
            jwks_rotation_s=_env_int("IDP_JWKS_ROTATION_S", DEFAULT_JWKS_ROTATION_S),
            webhook_shared_secret=e.get("IDP_WEBHOOK_SHARED_SECRET", ""),
            webhook_shared_secret_path=e.get(
                "IDP_WEBHOOK_SHARED_SECRET_PATH", DEFAULT_WEBHOOK_SHARED_SECRET_PATH
            ),
            scim_webhook_enabled=_env_bool("IDP_SCIM_WEBHOOK_ENABLED", False),
            m2m_client_id=e.get("IDP_M2M_CLIENT_ID", ""),
            m2m_client_secret=e.get("IDP_M2M_CLIENT_SECRET", ""),
            m2m_audience=e.get("IDP_M2M_AUDIENCE", ""),
            azure_tenant_id=e.get("AZURE_TENANT_ID", ""),
            azure_b2c_user_flow=e.get("AZURE_B2C_USER_FLOW", ""),
        )

    def to_dict(self) -> dict[str, object]:
        """JSON-serialisable snapshot (for audit + diagnostics; secrets redacted)."""
        return {
            "idp_provider": self.idp_provider,
            "idp_issuer_url": self.idp_issuer_url,
            "idp_client_id": self.idp_client_id,
            "idp_client_secret_set": bool(self.effective_client_secret),
            "idp_client_secret_path_set": bool(self.idp_client_secret_path),
            "idp_audience": self.idp_audience,
            "idp_redirect_uri": self.idp_redirect_uri,
            "idp_scopes": list(self.idp_scopes),
            "idp_admin_group": self.idp_admin_group,
            "clock_skew_tolerance_s": self.clock_skew_tolerance_s,
            "jwks_rotation_s": self.jwks_rotation_s,
            "webhook_shared_secret_set": bool(self.effective_webhook_secret),
            "webhook_shared_secret_path": self.webhook_shared_secret_path,
            "scim_webhook_enabled": self.scim_webhook_enabled,
            "m2m_client_id_set": bool(self.m2m_client_id),
            "m2m_audience": self.m2m_audience,
            "azure_tenant_id": self.azure_tenant_id,
            "azure_b2c_user_flow": self.azure_b2c_user_flow,
        }


def _normalize_provider(raw: str) -> IdPProviderName:
    """Lowercase + trim; fall back to ``local`` for anything unknown."""
    value = raw.strip().lower()
    if value in {"okta", "auth0", "azure_ad", "local"}:
        return value  # type: ignore[return-value]
    return "local"


# ---------------------------------------------------------------------------
# Group → Role mapping — used by JITProvisioner and SCIM webhook so the
# admin group semantics are defined once.
# ---------------------------------------------------------------------------

# Operators can extend this map at runtime by mutating :data:`GROUP_ROLE_MAP`.
GROUP_ROLE_MAP: dict[str, str] = {
    "novel-fusion-admins": "ADMIN",
    "novel-fusion-editors": "EDITOR",
    "novel-fusion-reviewers": "REVIEWER",
    "novel-fusion-authors": "AUTHOR",
}


def map_group_to_role(group: str, *, admin_group: str | None = None) -> str | None:
    """Map an IdP group name to a :class:`Role` value.

    Returns ``None`` when the group has no mapping (the caller decides
    whether to log + skip, or grant a default role).  The optional
    ``admin_group`` argument overrides the default for environments where
    the admin group has been renamed.
    """
    if admin_group and group == admin_group:
        return "ADMIN"
    return GROUP_ROLE_MAP.get(group)


__all__ = [
    "IdPConfig",
    "IdPProviderName",
    "DEFAULT_ADMIN_GROUP",
    "DEFAULT_SCOPES",
    "DEFAULT_CLOCK_SKEW_TOLERANCE_S",
    "DEFAULT_JWKS_ROTATION_S",
    "GROUP_ROLE_MAP",
    "map_group_to_role",
]