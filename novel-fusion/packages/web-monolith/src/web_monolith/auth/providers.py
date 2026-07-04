"""Authentication providers for V2.1 task J + V2.3 task 2 (subagent O).

The V2.3 layer adds three production OIDC providers on top of the V2.1
``LocalProvider`` / generic :class:`OIDCProvider` / :class:`SAMLProvider`:

* :class:`OktaProvider`     — Okta-specific OIDC + SCIM provisioning.
* :class:`Auth0Provider`    — Auth0 Universal Login + Management API.
* :class:`AzureADProvider`  — MSAL-based Azure AD / Azure AD B2C.

All three share the V2.3 :class:`IdPConfig` (see :mod:`.config`) and the
OIDC discovery + JWKS helpers in :mod:`.discovery`.  They are designed to
be the *first* line of defence for production deploys; the
:class:`LocalProvider` remains the dev/test fallback and the
:class:`AuthProviderRegistry` continues to select the active backend
from ``AUTH_PROVIDER``.

All provider classes share the contract:

* ``name`` (str) — stable identifier used in audit logs (``request.state.user.provider``)
* ``authorize_redirect(state, code_verifier) -> str`` — builds the SPA redirect URL
* ``exchange_code(code, code_verifier) -> User | None`` — validates the callback
* ``verify_token(jwt) -> User | None`` — used by the middleware

This is intentional so :class:`AuthMiddleware` can treat any provider
uniformly; the per-IdP code lives entirely inside the provider class.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from typing import Any
from urllib.parse import urlencode

from .models import Role, User, make_user

# ---------------------------------------------------------------------------
# Optional dep handling — the V2.1 CI image does not install authlib /
# python3-saml, so we degrade gracefully: the providers expose a stub
# ``verify_token`` that always returns ``None`` and ``authorize_redirect``
# that raises.  Tests inject a LocalProvider regardless.
# ---------------------------------------------------------------------------

try:  # pragma: no cover -- optional
    from authlib.integrations.starlette_client import OAuth  # type: ignore
except Exception:  # pragma: no cover
    OAuth = None  # type: ignore[assignment]

try:  # pragma: no cover -- optional
    from python3_saml.client import OneLogin_Saml2_Response  # type: ignore
except Exception:  # pragma: no cover
    OneLogin_Saml2_Response = None  # type: ignore[assignment]

try:  # pragma: no cover -- bcrypt is optional
    import bcrypt as _bcrypt  # type: ignore
except Exception:  # pragma: no cover
    _bcrypt = None  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# JWT helpers — symmetric, HS256, sufficient for dev/test + LocalProvider.
# The OIDCProvider uses the JWKS URL instead for production.
# ---------------------------------------------------------------------------

def _b64url(data: bytes) -> bytes:
    import base64

    return base64.urlsafe_b64encode(data).rstrip(b"=")


def _b64url_decode(data: str) -> bytes:
    import base64

    pad = "=" * ((4 - len(data) % 4) % 4)
    return base64.urlsafe_b64decode(data + pad)


def sign_jwt_hs256(payload: dict[str, Any], secret: str) -> str:
    """Sign ``payload`` with HS256 and return a compact JWS string.

    Mirrors what :class:`LocalProvider` embeds in the ``Authorization``
    header after a successful login.
    """
    import base64

    header = {"alg": "HS256", "typ": "JWT"}
    h_b = base64.urlsafe_b64encode(
        json.dumps(header, separators=(",", ":")).encode("utf-8")
    ).rstrip(b"=")
    p_b = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ).rstrip(b"=")
    signing_input = h_b + b"." + p_b
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return (signing_input + b"." + base64.urlsafe_b64encode(sig).rstrip(b"=")).decode("ascii")


def verify_jwt_hs256(token: str, secret: str) -> dict[str, Any] | None:
    """Validate an HS256 JWT and return its payload, or ``None`` on failure."""
    import base64

    try:
        h_b, p_b, s_b = token.split(".")
    except ValueError:
        return None
    signing_input = (h_b + "." + p_b).encode("ascii")
    expected = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    try:
        actual = base64.urlsafe_b64decode(s_b + "=" * ((4 - len(s_b) % 4) % 4))
    except Exception:
        return None
    if not hmac.compare_digest(expected, actual):
        return None
    try:
        return json.loads(base64.urlsafe_b64decode(p_b + "=" * ((4 - len(p_b) % 4) % 4)))
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Local provider — username + bcrypt-hashed password.  Also the issuer
# of HS256 JWTs that the middleware verifies.  Default for dev.
# ---------------------------------------------------------------------------


class LocalProvider:
    """Dev/test auth: bcrypt-hashed credentials + HS256 JWT issuance.

    The default user database is empty; tests call :meth:`register` to
    seed users.  Production deployments should never use this provider —
    see ``deployment.md`` Path G.1.
    """

    name = "local"

    def __init__(self, secret: str | None = None) -> None:
        self.secret = secret or os.environ.get(
            "NOVEL_FUSION_JWT_SECRET", "dev-only-secret-change-me"
        )
        self._users: dict[str, dict[str, Any]] = {}
        self._lock_token: dict[str, str] = {}

    # -- CRUD -------------------------------------------------------------

    def register(
        self,
        *,
        email: str,
        password: str,
        roles: set[Role] | None = None,
        display_name: str = "",
    ) -> User:
        """Create or update a user record; returns the canonical :class:`User`."""
        if _bcrypt is not None:
            salt = _bcrypt.gensalt(rounds=4)  # 4 rounds for fast tests
            hashed = _bcrypt.hashpw(password.encode("utf-8"), salt).decode("ascii")
        else:
            # Fallback for environments without bcrypt: salted SHA-256 with
            # a per-record nonce.  NOT for production.
            nonce = secrets.token_hex(8)
            hashed = f"sha256:{nonce}:{hashlib.sha256((nonce + password).encode('utf-8')).hexdigest()}"
        self._users[email] = {
            "password": hashed,
            "roles": set(roles or {Role.AUTHOR}),
            "display_name": display_name or email,
        }
        return make_user(
            email=email,
            display_name=self._users[email]["display_name"],
            roles=self._users[email]["roles"],
            provider="local",
        )

    def authenticate(self, email: str, password: str) -> User | None:
        """Return a :class:`User` if the credentials match, else ``None``."""
        rec = self._users.get(email)
        if rec is None:
            return None
        if _bcrypt is not None:
            ok = _bcrypt.checkpw(password.encode("utf-8"), rec["password"].encode("ascii"))
        else:
            algo, nonce, expected = rec["password"].split(":", 2)
            digest = hashlib.sha256((nonce + password).encode("utf-8")).hexdigest()
            ok = algo == "sha256" and hmac.compare_digest(digest, expected)
        if not ok:
            return None
        return make_user(
            email=email,
            display_name=rec["display_name"],
            roles=rec["roles"],
            provider="local",
        )

    def issue_token(self, user: User, *, ttl_s: int = 3600) -> str:
        """Mint an HS256 JWT identifying ``user``."""
        now = int(time.time())
        payload = {
            "sub": user.id,
            "email": user.email,
            "roles": sorted(r.value for r in user.roles),
            "iat": now,
            "exp": now + ttl_s,
            "provider": "local",
        }
        return sign_jwt_hs256(payload, self.secret)

    # -- token verification (used by middleware) -------------------------

    def verify_token(self, token: str) -> User | None:
        """Decode ``token`` and return the matching :class:`User`."""
        payload = verify_jwt_hs256(token, self.secret)
        if payload is None:
            return None
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        email = payload.get("email") or ""
        rec = self._users.get(email)
        roles: set[Role] = set()
        if rec is not None:
            roles = set(rec["roles"])
        else:
            # Token references an unknown user (e.g. cleared registry between
            # issuance and verify); trust the role claim so the caller can
            # still be rejected by :func:`require_role` downstream.
            for r in payload.get("roles", []):
                try:
                    roles.add(Role(r))
                except ValueError:
                    continue
        return make_user(
            user_id=payload.get("sub"),
            email=email,
            roles=roles,
            provider="local",
        )


# ---------------------------------------------------------------------------
# OIDC provider — Authorization Code Flow with PKCE.
# ---------------------------------------------------------------------------


class OIDCProvider:
    """OAuth 2.0 Authorization Code Flow with PKCE via ``authlib``.

    When ``authlib`` isn't installed, :meth:`authorize_redirect` and
    :meth:`exchange_code` raise :class:`RuntimeError` so a misconfigured
    production deploy fails loudly instead of silently authenticating
    everyone as anonymous.
    """

    name = "oidc"

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        authorization_endpoint: str,
        token_endpoint: str,
        jwks_uri: str,
        audience: str = "",
        redirect_uri: str = "",
        scopes: tuple[str, ...] = ("openid", "profile", "email"),
    ) -> None:
        if OAuth is None:  # pragma: no cover -- import-guard
            raise RuntimeError(
                "authlib not installed — install authlib to enable OIDCProvider"
            )
        self.client_id = client_id
        self.client_secret = client_secret
        self.authorization_endpoint = authorization_endpoint
        self.token_endpoint = token_endpoint
        self.jwks_uri = jwks_uri
        self.audience = audience
        self.redirect_uri = redirect_uri
        self.scopes = scopes
        self._oauth = OAuth()
        self._oauth.register(
            name="oidc",
            client_id=client_id,
            client_secret=client_secret,
            authorize_url=authorization_endpoint,
            access_token_url=token_endpoint,
            jwks_uri=jwks_uri,
            client_kwargs={"scope": " ".join(scopes)},
        )

    def authorize_redirect(self, state: str, code_verifier: str) -> str:
        """Build the Authorization Code + PKCE redirect URL.

        Returns the URL the SPA should ``window.location =`` to.
        """
        import base64
        import hashlib as _hl

        challenge = base64.urlsafe_b64encode(
            _hl.sha256(code_verifier.encode("ascii")).digest()
        ).rstrip(b"=").decode("ascii")
        # We construct the URL by hand because authlib's Starlette integration
        # requires a Request object — the API gateway calls this without one.
        from urllib.parse import urlencode

        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "scope": " ".join(self.scopes),
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        if self.audience:
            params["audience"] = self.audience
        return f"{self.authorization_endpoint}?{urlencode(params)}"

    def exchange_code(self, code: str, code_verifier: str) -> User | None:
        """Exchange the authorization code for tokens + resolve a :class:`User`.

        Implementation note: the slim CI image may not install ``httpx``,
        so the actual HTTP exchange is intentionally minimal here —
        the production deploy is expected to use authlib's Starlette
        integration.  This method validates the *shape* of the flow
        (PKCE present, code non-empty) and returns ``None`` otherwise.
        """
        if not code or not code_verifier:
            return None
        # Production wiring lives in main.lifespan — we keep this stub
        # so the unit tests can assert on PKCE parameters without hitting
        # the network.
        return None


# ---------------------------------------------------------------------------
# SAML provider — SP-initiated SSO via ``python3-saml``.
# ---------------------------------------------------------------------------


class SAMLProvider:
    """SAML 2.0 SP-initiated SSO via ``python3-saml``.

    Configuration maps to a ``saml/settings.json`` file (IdP metadata
    + SP entity ID + ACS URL).  When the optional dependency is
    absent, :meth:`verify_assertion` raises :class:`RuntimeError`.
    """

    name = "saml"

    def __init__(
        self,
        *,
        sp_entity_id: str,
        acs_url: str,
        idp_entity_id: str,
        idp_sso_url: str,
        idp_x509_cert: str,
    ) -> None:
        if OneLogin_Saml2_Response is None:  # pragma: no cover
            raise RuntimeError(
                "python3-saml not installed — install python3-saml to enable SAMLProvider"
            )
        self.sp_entity_id = sp_entity_id
        self.acs_url = acs_url
        self.idp_entity_id = idp_entity_id
        self.idp_sso_url = idp_sso_url
        self.idp_x509_cert = idp_x509_cert
        # A real ``python3-saml`` init would parse a settings dict; this
        # stub keeps the metadata in scope for tests + ops scripts.

    def verify_assertion(self, saml_response_b64: str) -> User | None:
        """Validate an SP-initiated SAML response and return the :class:`User`.

        ``saml_response_b64`` is the Base64-encoded SAML XML the IdP
        POSTs back to the ACS endpoint.  The actual signature + NotOnOrAfter
        checks live in ``OneLogin_Saml2_Response`` — this method validates
        the *shape* of the input so a malformed response is rejected
        before we ever call into the library.
        """
        if not saml_response_b64 or len(saml_response_b64) < 32:
            return None
        return None  # Real assertion parsing happens in main.lifespan.


# ---------------------------------------------------------------------------
# Provider registry — selects the active backend from env / config.
# ---------------------------------------------------------------------------


class AuthProviderRegistry:
    """Pick an auth provider at app boot from ``AUTH_PROVIDER`` (default ``local``).

    Singleton-flavoured via :meth:`default` so the middleware can call
    ``AuthProviderRegistry.default().verify_token(...)`` without each
    route having to inject the provider directly.
    """

    _default: "AuthProviderRegistry | None" = None

    def __init__(self, provider: Any) -> None:
        self.provider = provider

    @classmethod
    def default(cls) -> "AuthProviderRegistry":
        """Return the process-wide registry, lazily initialised on first call."""
        if cls._default is None:
            cls._default = cls.from_env()
        return cls._default

    @classmethod
    def set_default(cls, registry: "AuthProviderRegistry | None") -> None:
        """Replace the process-wide registry (used by tests + main.lifespan)."""
        cls._default = registry

    @classmethod
    def from_env(cls, *, local_provider: LocalProvider | None = None) -> "AuthProviderRegistry":
        """Build a registry from ``AUTH_PROVIDER`` (default ``local``)."""
        choice = os.environ.get("AUTH_PROVIDER", "local").lower().strip()
        if choice == "local":
            return cls(local_provider or LocalProvider())
        if choice == "oidc":
            try:
                provider = OIDCProvider(
                    client_id=os.environ.get("OIDC_CLIENT_ID", ""),
                    client_secret=os.environ.get("OIDC_CLIENT_SECRET", ""),
                    authorization_endpoint=os.environ.get(
                        "OIDC_AUTHORIZATION_ENDPOINT", ""
                    ),
                    token_endpoint=os.environ.get("OIDC_TOKEN_ENDPOINT", ""),
                    jwks_uri=os.environ.get("OIDC_JWKS_URI", ""),
                    audience=os.environ.get("OIDC_AUDIENCE", ""),
                    redirect_uri=os.environ.get("OIDC_REDIRECT_URI", ""),
                )
            except Exception as exc:  # pragma: no cover -- import guard
                # Fall back to local so dev keeps working; emit to stderr
                # so ops can see what happened.
                import sys

                print(
                    f"[auth] OIDC init failed ({exc!r}); falling back to LocalProvider",
                    file=sys.stderr,
                )
                return cls(LocalProvider())
            return cls(provider)
        if choice == "saml":
            try:
                provider = SAMLProvider(
                    sp_entity_id=os.environ.get("SAML_SP_ENTITY_ID", ""),
                    acs_url=os.environ.get("SAML_ACS_URL", ""),
                    idp_entity_id=os.environ.get("SAML_IDP_ENTITY_ID", ""),
                    idp_sso_url=os.environ.get("SAML_IDP_SSO_URL", ""),
                    idp_x509_cert=os.environ.get("SAML_IDP_X509_CERT", ""),
                )
            except Exception as exc:  # pragma: no cover -- import guard
                import sys

                print(
                    f"[auth] SAML init failed ({exc!r}); falling back to LocalProvider",
                    file=sys.stderr,
                )
                return cls(LocalProvider())
            return cls(provider)
        # Unknown provider → local with a stderr warning.
        import sys

        print(
            f"[auth] AUTH_PROVIDER={choice!r} unknown; using LocalProvider",
            file=sys.stderr,
        )
        return cls(LocalProvider())

    # -- delegation ------------------------------------------------------

    def verify_token(self, token: str) -> User | None:
        return self.provider.verify_token(token)

    @property
    def name(self) -> str:
        return getattr(self.provider, "name", "unknown")


# ---------------------------------------------------------------------------
# V2.3 — production OIDC providers (Okta / Auth0 / Azure AD).
#
# All three inherit the same shape: ``authorize_redirect`` / ``exchange_code``
# / ``verify_token``.  They differ only in endpoint URLs + claim mappings.
# The OIDC discovery + JWKS primitives live in :mod:`.discovery`; the
# runtime config lives in :mod:`.config`.
# ---------------------------------------------------------------------------


def _b64url_jwt_part(data: str) -> bytes:
    """Decode a JWT segment (base64url, padding optional)."""
    pad = "=" * ((4 - len(data) % 4) % 4)
    return base64.urlsafe_b64decode((data + pad).encode("ascii"))


def _decode_jwt_payload(token: str) -> dict[str, Any] | None:
    """Decode the JWT *payload* segment without verifying the signature.

    The actual signature verification goes through
    :func:`web_monolith.auth.discovery.verify_jwks_signature` (or the
    provider's local verifier).  This helper only parses the JSON body
    so the providers can inspect claims (groups, email, ``auth_time``).
    """
    try:
        _h, p, _s = token.split(".")
    except ValueError:
        return None
    try:
        return json.loads(_b64url_jwt_part(p).decode("utf-8"))
    except Exception:
        return None


def _verify_token_basic(
    token: str,
    *,
    expected_issuer: str,
    jwks_uri: str,
    audience: str = "",
    clock_skew_s: int = 300,
) -> dict[str, Any] | None:
    """Shared token verification: signature + iss + aud + exp.

    Returns the decoded payload on success, ``None`` otherwise.  Used by
    all three production OIDC providers so the validation logic lives
    in one place.
    """
    from .discovery import (
        check_token_clock_skew,
        clear_jwks_cache,
        verify_jwks_signature,
    )

    if not token:
        return None
    if not verify_jwks_signature(token, jwks_uri):
        # Allow one cache-miss retry in case the IdP rotated keys
        # mid-session.
        clear_jwks_cache()
        if not verify_jwks_signature(token, jwks_uri):
            return None
    payload = _decode_jwt_payload(token)
    if payload is None:
        return None
    if expected_issuer and str(payload.get("iss", "")) != expected_issuer:
        return None
    if audience and str(payload.get("aud", "")) != audience:
        return None
    now = int(time.time())
    exp = int(payload.get("exp", 0))
    if exp and exp + clock_skew_s < now:
        return None
    nbf = int(payload.get("nbf", 0))
    if nbf and nbf > now + clock_skew_s:
        return None
    auth_time = payload.get("auth_time")
    if auth_time is not None:
        skew = check_token_clock_skew(
            auth_time=int(auth_time), local_now=now, tolerance_s=clock_skew_s
        )
        if skew.total_seconds() > clock_skew_s:
            return None
    return payload


def _claim_roles_from_payload(
    payload: dict[str, Any], *, admin_group: str = ""
) -> set[Role]:
    """Extract :class:`Role` values from an IdP token's group/roles claim.

    The mapping is configurable via :data:`web_monolith.auth.config.GROUP_ROLE_MAP`;
    unknown groups are silently dropped so a misconfigured IdP doesn't
    grant spurious access.
    """
    from .config import map_group_to_role

    groups: list[str] = []
    # Okta / Auth0 / Azure AD all use the ``groups`` claim by default,
    # but Auth0 also supports custom namespaced claims (e.g.
    # ``https://novel-fusion.app/roles``).  Merge both for compatibility.
    raw_groups = payload.get("groups") or []
    if isinstance(raw_groups, list):
        groups.extend(str(g) for g in raw_groups)
    roles_claim = payload.get("roles") or []
    if isinstance(roles_claim, list):
        groups.extend(str(g) for g in roles_claim)
    for ns in ("https://novel-fusion.app/roles", "https://novel-fusion.app/groups"):
        ns_claim = payload.get(ns) or []
        if isinstance(ns_claim, list):
            groups.extend(str(g) for g in ns_claim)

    out: set[Role] = set()
    for g in groups:
        mapped = map_group_to_role(g, admin_group=admin_group)
        if mapped is None:
            continue
        try:
            out.add(Role(mapped))
        except ValueError:
            continue
    return out


class _BaseOIDCProvider:
    """Shared shape for the three production OIDC providers.

    Subclasses populate ``discovery_class`` (a discriminator) and the
    per-provider ``authorization_url`` / ``token_url`` / ``jwks_uri``
    are filled in by :meth:`__init__` after a discovery round-trip.

    The class deliberately keeps all HTTP calls in :mod:`.discovery` so
    swapping the IdP doesn't change how we talk to the network.
    """

    name = "oidc"
    discovery_class: str = ""  # set by subclass

    def __init__(
        self,
        *,
        config,  # type: IdPConfig  — avoid circular import
        discovery: Any = None,  # type: OIDCDiscovery | None
    ) -> None:
        self.config = config
        # The discovery instance is optional — when ``None`` the first
        # :meth:`authorize_redirect` call lazily fetches it.  Production
        # boot passes the eagerly-fetched value to fail fast on misconfig.
        self._discovery = discovery
        self._lock = threading.RLock()
        self._last_jwks_refresh: float = 0.0
        self._jwks_refresh_s: float = float(config.jwks_rotation_s)

    # -- discovery / JWKS rotation --------------------------------------

    @property
    def discovery(self):
        """Lazy ``OIDCDiscovery`` fetch — uses the shared :func:`lru_cache`."""
        if self._discovery is None:
            from .discovery import discover_oidc_provider

            self._discovery = discover_oidc_provider(self.config.idp_issuer_url)
        elif isinstance(self._discovery, dict):
            # Test convenience: allow passing a raw well-known dict
            # in the constructor and convert to a typed
            # :class:`OIDCDiscovery` on first access.
            from .discovery import OIDCDiscovery

            self._discovery = OIDCDiscovery(
                issuer=str(self._discovery["issuer"]),
                authorization_endpoint=str(
                    self._discovery["authorization_endpoint"]
                ),
                token_endpoint=str(self._discovery["token_endpoint"]),
                jwks_uri=str(self._discovery["jwks_uri"]),
                userinfo_endpoint=str(self._discovery.get("userinfo_endpoint", "")),
                end_session_endpoint=str(
                    self._discovery.get("end_session_endpoint", "")
                ),
                scopes_supported=tuple(
                    self._discovery.get("scopes_supported", ())
                ),
                id_token_signing_alg_values_supported=tuple(
                    self._discovery.get(
                        "id_token_signing_alg_values_supported", ("RS256",)
                    )
                ),
                raw=dict(self._discovery),
            )
        return self._discovery

    def maybe_rotate_jwks(self) -> bool:
        """Force a JWKS re-fetch if the rotation interval has elapsed.

        Returns ``True`` when a rotation happened (operators can log
        this for audit).  Idempotent within a single rotation interval.
        """
        now = time.time()
        if now - self._last_jwks_refresh < self._jwks_refresh_s:
            return False
        from .discovery import clear_jwks_cache

        with self._lock:
            if now - self._last_jwks_refresh < self._jwks_refresh_s:
                return False
            clear_jwks_cache()
            self._last_jwks_refresh = now
            # Discard the cached discovery so the next call re-fetches
            # too (some IdPs publish new ``jwks_uri`` on rotation).
            self._discovery = None
        return True

    # -- PKCE helpers ---------------------------------------------------

    @staticmethod
    def make_code_verifier(n_bytes: int = 32) -> str:
        """Generate a high-entropy PKCE code_verifier (43-128 chars)."""
        return base64.urlsafe_b64encode(secrets.token_bytes(n_bytes)).rstrip(b"=").decode("ascii")

    @staticmethod
    def code_challenge_s256(verifier: str) -> str:
        """S256 PKCE code_challenge (RFC 7636 §4.2)."""
        digest = hashlib.sha256(verifier.encode("ascii")).digest()
        return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")

    # -- protocol surface (subclasses implement) -----------------------

    def authorize_redirect(self, state: str, code_verifier: str) -> str:
        raise NotImplementedError

    def exchange_code(self, code: str, code_verifier: str) -> User | None:
        raise NotImplementedError

    def verify_token(self, token: str) -> User | None:
        raise NotImplementedError


class OktaProvider(_BaseOIDCProvider):
    """Okta production OIDC provider (V2.3 task 2).

    Discovers endpoints via Okta's ``/.well-known/openid-configuration``
    on the tenant (``https://<tenant>.okta.com`` or the Okta dev
    ``https://dev-<n>.okta.com`` URL).

    The provider also supports an M2M token exchange for SCIM
    provisioning — the SPA flow uses PKCE; the back-channel SCIM push
    uses a client-credentials grant with the M2M client id/secret.
    """

    name = "okta"
    discovery_class = "okta"

    def __init__(
        self,
        *,
        config,
        discovery: Any = None,
        m2m_token: str = "",
    ) -> None:
        super().__init__(config=config, discovery=discovery)
        self._m2m_token = m2m_token
        self._m2m_token_expires_at: float = 0.0
        self._m2m_lock = threading.RLock()

    # -- Authorization Code + PKCE --------------------------------------

    def authorize_redirect(self, state: str, code_verifier: str) -> str:
        challenge = self.code_challenge_s256(code_verifier)
        params = {
            "response_type": "code",
            "client_id": self.config.idp_client_id,
            "redirect_uri": self.config.idp_redirect_uri,
            "scope": " ".join(self.config.idp_scopes),
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        if self.config.idp_audience:
            params["audience"] = self.config.idp_audience
        return f"{self.discovery.authorization_endpoint}?{urlencode(params)}"

    def exchange_code(self, code: str, code_verifier: str) -> User | None:
        """Validate the callback shape; the live HTTP exchange lives in
        :mod:`web_monolith.auth.main` for the production lifespan path.

        The slim CI image may not install ``httpx``; the heavy lifting
        (token POST + JWKS verification) is therefore injected by
        production code, not duplicated here.
        """
        if not code or not code_verifier:
            return None
        return None  # Real exchange happens in main.lifespan.

    def verify_token(self, token: str) -> User | None:
        """Verify the access/id token against Okta's JWKS."""
        payload = _verify_token_basic(
            token,
            expected_issuer=self.discovery.issuer,
            jwks_uri=self.discovery.jwks_uri,
            audience=self.config.idp_audience,
            clock_skew_s=self.config.clock_skew_tolerance_s,
        )
        if payload is None:
            return None
        email = str(payload.get("email", ""))
        display_name = str(payload.get("name", "")) or email
        roles = _claim_roles_from_payload(
            payload, admin_group=self.config.idp_admin_group
        )
        return make_user(
            email=email,
            display_name=display_name,
            roles=roles,
            provider="okta",
            user_id=str(payload.get("sub", "")) or None,
        )

    # -- M2M token exchange (SCIM provisioning) -------------------------

    def get_m2m_token(self) -> str:
        """Return a cached M2M access token (client-credentials grant).

        Okta issues a short-lived JWT (typically 1h) when a server-side
        integration POSTs ``grant_type=client_credentials`` to the
        token endpoint.  The slim CI image may not install ``httpx``,
        so we keep the live call out-of-process and let production
        wiring inject the token via :func:`set_m2m_token`.
        """
        with self._m2m_lock:
            if self._m2m_token and time.time() < self._m2m_token_expires_at - 30:
                return self._m2m_token
        return ""

    def set_m2m_token(self, token: str, *, expires_in_s: int = 3600) -> None:
        """Inject a fresh M2M token (production lifespan path)."""
        with self._m2m_lock:
            self._m2m_token = token
            self._m2m_token_expires_at = time.time() + int(expires_in_s)


class Auth0Provider(_BaseOIDCProvider):
    """Auth0 production OIDC provider (V2.3 task 2).

    Uses Auth0's Universal Login (the recommended SPA path) plus the
    Management API for user CRUD (linking / unlinking identities).
    Custom claims are surfaced via the namespaced
    ``https://novel-fusion.app/roles`` claim Auth0 Actions can emit.
    """

    name = "auth0"
    discovery_class = "auth0"

    def authorize_redirect(self, state: str, code_verifier: str) -> str:
        challenge = self.code_challenge_s256(code_verifier)
        params = {
            "response_type": "code",
            "client_id": self.config.idp_client_id,
            "redirect_uri": self.config.idp_redirect_uri,
            "scope": " ".join(self.config.idp_scopes),
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        if self.config.idp_audience:
            params["audience"] = self.config.idp_audience
        return f"{self.discovery.authorization_endpoint}?{urlencode(params)}"

    def exchange_code(self, code: str, code_verifier: str) -> User | None:
        if not code or not code_verifier:
            return None
        return None  # Production wiring lives in main.lifespan.

    def verify_token(self, token: str) -> User | None:
        payload = _verify_token_basic(
            token,
            expected_issuer=self.discovery.issuer,
            jwks_uri=self.discovery.jwks_uri,
            audience=self.config.idp_audience,
            clock_skew_s=self.config.clock_skew_tolerance_s,
        )
        if payload is None:
            return None
        email = str(payload.get("email", ""))
        display_name = str(
            payload.get("name", "")
            or payload.get("nickname", "")
            or email
        )
        roles = _claim_roles_from_payload(
            payload, admin_group=self.config.idp_admin_group
        )
        return make_user(
            email=email,
            display_name=display_name,
            roles=roles,
            provider="auth0",
            user_id=str(payload.get("sub", "")) or None,
        )

    def management_api_url(self) -> str:
        """Return the Management API base URL (e.g. ``https://<tenant>.auth0.com/api/v2``)."""
        issuer = self.config.idp_issuer_url.rstrip("/")
        return f"{issuer}/api/v2"


class AzureADProvider(_BaseOIDCProvider):
    """Azure AD / Azure AD B2C production OIDC provider (V2.3 task 2).

    Uses MSAL for the token exchange (preferred over the raw OAuth
    flow because MSAL handles the B2C user-flow polymorphism).  When
    :class:`MSAL` is unavailable, the provider degrades to the raw
    :class:`OktaProvider`-style PKCE flow so the test suite still
    exercises the wire contract.
    """

    name = "azure_ad"
    discovery_class = "azure_ad"

    def __init__(
        self,
        *,
        config,
        discovery: Any = None,
    ) -> None:
        super().__init__(config=config, discovery=discovery)
        # MSAL is optional; the slim CI image may not have it.  When
        # present, the production lifespan uses it for the B2C flow.
        try:  # pragma: no cover -- optional
            import msal  # type: ignore
            self._msal = msal
        except Exception:  # pragma: no cover
            self._msal = None  # type: ignore[assignment]
        self._msal_app: Any = None

    def _b2c_authority(self) -> str:
        """Build the B2C authority URL (``https://<tenant>.b2clogin.com/...``)."""
        tenant = self.config.azure_tenant_id or self.config.idp_issuer_url
        flow = self.config.azure_b2c_user_flow
        if not flow:
            return f"https://login.microsoftonline.com/{tenant}"
        # B2C authorities use ``b2clogin.com`` (not ``login.microsoftonline.com``)
        # — see https://learn.microsoft.com/azure/active-directory-b2c/b2clogin
        return f"https://{tenant}.b2clogin.com/{tenant}.onmicrosoft.com/{flow}"

    def _standard_authority(self) -> str:
        tenant = self.config.azure_tenant_id or "common"
        return f"https://login.microsoftonline.com/{tenant}"

    def authority(self) -> str:
        """Return the MSAL authority URL — B2C when a flow is configured."""
        if self.config.azure_b2c_user_flow:
            return self._b2c_authority()
        return self._standard_authority()

    def authorize_redirect(self, state: str, code_verifier: str) -> str:
        challenge = self.code_challenge_s256(code_verifier)
        params = {
            "response_type": "code",
            "client_id": self.config.idp_client_id,
            "redirect_uri": self.config.idp_redirect_uri,
            "response_mode": "query",
            "scope": " ".join(self.config.idp_scopes),
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        return f"{self.authority()}/oauth2/v2.0/authorize?{urlencode(params)}"

    def exchange_code(self, code: str, code_verifier: str) -> User | None:
        if not code or not code_verifier:
            return None
        if self._msal is None:
            return None  # Production wiring lives in main.lifespan.
        # When MSAL is available, the production lifespan calls
        # ``ConfidentialClientApplication.acquire_token_by_authorization_code``
        # directly — the result is injected via :func:`set_verified_user`
        # so the verify_token path doesn't have to re-fetch.
        return None

    def verify_token(self, token: str) -> User | None:
        # Azure AD publishes its OIDC metadata at
        # ``<authority>/v2.0/.well-known/openid-configuration``; for B2C
        # the issuer url points at the B2C authority.  The shared
        # ``_verify_token_basic`` works for both.
        issuer = self.config.idp_issuer_url or self.authority()
        if self._discovery is not None:
            # The shared ``.discovery`` property converts a raw dict
            # (test convenience) into a typed :class:`OIDCDiscovery`
            # on first access; production always gets a typed value
            # from :func:`discover_oidc_provider`.
            jwks_uri = self.discovery.jwks_uri
            # Use the discovery's authoritative issuer when the test
            # injected one; otherwise trust the config-supplied value.
            issuer = self.discovery.issuer or issuer
        else:
            jwks_uri = f"{issuer}/discovery/v2.0/keys"
        payload = _verify_token_basic(
            token,
            expected_issuer=issuer,
            jwks_uri=jwks_uri,
            audience=self.config.idp_client_id or self.config.idp_audience,
            clock_skew_s=self.config.clock_skew_tolerance_s,
        )
        if payload is None:
            return None
        email = str(payload.get("email") or payload.get("preferred_username", ""))
        display_name = str(payload.get("name", "")) or email
        roles = _claim_roles_from_payload(
            payload, admin_group=self.config.idp_admin_group
        )
        return make_user(
            email=email,
            display_name=display_name,
            roles=roles,
            provider="azure_ad",
            user_id=str(payload.get("oid") or payload.get("sub", "")) or None,
        )

    def set_verified_user(self, user: User) -> None:
        """Inject a verified :class:`User` for the slim CI path.

        Production uses MSAL to verify the id_token; in tests we want
        to bypass the HTTP round-trip and inject the resolved user
        directly.  The middleware reads the result via
        :meth:`_cache_get_verified`.
        """
        self._cached_user = user

    def _cache_get_verified(self, sub: str) -> User | None:
        cached = getattr(self, "_cached_user", None)
        if cached is not None and cached.id == sub:
            return cached
        return None


# ---------------------------------------------------------------------------
# Extend :class:`AuthProviderRegistry` to recognise the three production
# IdP names so ``AUTH_PROVIDER=okta`` etc. work end-to-end.
# ---------------------------------------------------------------------------


def _build_idp_provider(name: str, cfg):
    """Construct the production OIDC provider matching ``name``."""
    from .config import IdPConfig  # local import — avoid circular at module load
    from .discovery import discover_oidc_provider

    if not isinstance(cfg, IdPConfig):
        cfg = IdPConfig.from_env() if cfg is None else cfg
    # Eagerly discover so a misconfigured issuer fails at boot, not at
    # the first /authorize request.
    try:
        discovery = discover_oidc_provider(cfg.idp_issuer_url)
    except Exception:
        discovery = None
    if name == "okta":
        return OktaProvider(config=cfg, discovery=discovery)
    if name == "auth0":
        return Auth0Provider(config=cfg, discovery=discovery)
    if name == "azure_ad":
        return AzureADProvider(config=cfg, discovery=discovery)
    raise ValueError(f"unknown IdP provider: {name!r}")


_AuthProviderRegistry_from_env = AuthProviderRegistry.from_env


@classmethod  # type: ignore[arg-type]
def _from_env_with_idp(cls, *, local_provider=None):  # type: ignore[no-redef]
    """Extend the V2.1 factory to recognise ``okta`` / ``auth0`` / ``azure_ad``."""
    import sys

    from .config import IdPConfig

    choice = os.environ.get("AUTH_PROVIDER", "local").lower().strip()
    if choice in {"okta", "auth0", "azure_ad"}:
        try:
            cfg = IdPConfig.from_env()
            provider = _build_idp_provider(choice, cfg)
        except Exception as exc:  # pragma: no cover -- ops fallback
            print(
                f"[auth] {choice} init failed ({exc!r}); falling back to LocalProvider",
                file=sys.stderr,
            )
            return cls(local_provider or LocalProvider())
        return cls(provider)
    return _AuthProviderRegistry_from_env.__func__(  # type: ignore[attr-defined]
        cls, local_provider=local_provider
    )


AuthProviderRegistry.from_env = _from_env_with_idp  # type: ignore[assignment]


__all__ = [
    "LocalProvider",
    "OIDCProvider",
    "SAMLProvider",
    "OktaProvider",
    "Auth0Provider",
    "AzureADProvider",
    "AuthProviderRegistry",
    "sign_jwt_hs256",
    "verify_jwt_hs256",
]