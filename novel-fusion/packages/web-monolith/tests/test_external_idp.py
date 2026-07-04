"""V2.3 task 2 — External IdP integration tests (subagent O).

Targets: 8 new tests covering the production OIDC providers (Okta /
Auth0 / Azure AD), JIT provisioning, SCIM webhook signature + event
handling, and IdP clock skew detection.

The tests deliberately avoid the network: the discovery module is
injected with a :class:`StaticFetcher` so we can supply canned
``/.well-known/openid-configuration`` and ``/jwks.json`` payloads, and
the provider classes use those endpoints without leaving the process.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from web_monolith.auth import (
    Auth0Provider,
    AzureADProvider,
    IdPConfig,
    JITProvisioner,
    OktaProvider,
    Role,
    compute_scim_signature,
    discover_oidc_provider,
    handle_scim_event,
    import_from_local_csv,
    map_group_to_role,
    verify_scim_signature,
)
from web_monolith.auth.discovery import (
    _StaticFetcher,
    _set_fetcher,
    check_token_clock_skew,
    clock_skew_check,
    clear_discovery_cache,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


# A small canned well-known config; the JWKS is computed dynamically
# from the RSA keypair so signature verification actually exercises
# the cryptography code path.
WELL_KNOWN_OKTA = {
    "issuer": "https://dev-12345.okta.com",
    "authorization_endpoint": "https://dev-12345.okta.com/oauth2/v1/authorize",
    "token_endpoint": "https://dev-12345.okta.com/oauth2/v1/token",
    "jwks_uri": "https://dev-12345.okta.com/oauth2/v1/keys",
    "userinfo_endpoint": "https://dev-12345.okta.com/oauth2/v1/userinfo",
    "end_session_endpoint": "https://dev-12345.okta.com/oauth2/v1/logout",
    "scopes_supported": ["openid", "profile", "email", "groups"],
    "id_token_signing_alg_values_supported": ["RS256"],
}

WELL_KNOWN_AUTH0 = {
    "issuer": "https://novel-fusion.auth0.com/",
    "authorization_endpoint": "https://novel-fusion.auth0.com/authorize",
    "token_endpoint": "https://novel-fusion.auth0.com/oauth/token",
    "jwks_uri": "https://novel-fusion.auth0.com/.well-known/jwks.json",
    "userinfo_endpoint": "https://novel-fusion.auth0.com/userinfo",
    "end_session_endpoint": "https://novel-fusion.auth0.com/v2/logout",
    "scopes_supported": ["openid", "profile", "email", "groups"],
    "id_token_signing_alg_values_supported": ["RS256"],
}

WELL_KNOWN_AZURE = {
    "issuer": "https://login.microsoftonline.com/common/v2.0",
    "authorization_endpoint": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
    "token_endpoint": "https://login.microsoftonline.com/common/oauth2/v2.0/token",
    "jwks_uri": "https://login.microsoftonline.com/common/discovery/v2.0/keys",
    "userinfo_endpoint": "https://graph.microsoft.com/oidc/userinfo",
    "scopes_supported": ["openid", "profile", "email"],
    "id_token_signing_alg_values_supported": ["RS256"],
}


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    pad = "=" * ((4 - len(data) % 4) % 4)
    return base64.urlsafe_b64decode((data + pad).encode("ascii"))


def _generate_rsa_keypair() -> tuple[dict, bytes]:
    """Return a (jwk_dict, private_pem_bytes) pair for testing.

    The JWK has empty ``d``/``p``/``q`` because the providers only need
    the public components to verify signatures.  The private PEM is
    used by the tests to sign mock JWTs.
    """
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
    except Exception:
        return {}, b""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub = key.public_key().public_numbers()
    import math

    n_bytes = pub.n.to_bytes((pub.n.bit_length() + 7) // 8, "big")
    e_bytes = pub.e.to_bytes((pub.e.bit_length() + 7) // 8, "big")
    jwk = {
        "kid": "test-key-1",
        "kty": "RSA",
        "alg": "RS256",
        "use": "sig",
        "n": _b64url(n_bytes),
        "e": _b64url(e_bytes),
    }
    return jwk, pem


def _sign_jwt_rs256(payload: dict, private_pem: bytes, *, kid: str = "test-key-1") -> str:
    """Sign ``payload`` as an RS256 JWT using ``private_pem``."""
    if not private_pem:
        return ""
    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding
    except Exception:
        return ""
    header = {"alg": "RS256", "typ": "JWT", "kid": kid}
    h_b = _b64url(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b = _b64url(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = (h_b + "." + p_b).encode("ascii")
    key = serialization.load_pem_private_key(private_pem, password=None)
    sig = key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{h_b}.{p_b}.{_b64url(sig)}"


@pytest.fixture
def rsa_keys() -> dict:
    """Return a ``{"jwk": ..., "private_pem": ...}`` fixture for JWT signing."""
    jwk, pem = _generate_rsa_keypair()
    return {"jwk": jwk, "private_pem": pem}


@pytest.fixture
def okta_discovery(rsa_keys: dict):
    """Install a static fetcher with Okta well-known + matching JWKS."""
    fetcher = _StaticFetcher()
    fetcher.register_discovery(
        f"{WELL_KNOWN_OKTA['issuer']}/.well-known/openid-configuration",
        WELL_KNOWN_OKTA,
    )
    fetcher.register_jwks(WELL_KNOWN_OKTA["jwks_uri"], {"keys": [rsa_keys["jwk"]]})
    _set_fetcher(fetcher)
    clear_discovery_cache()
    clear_discovery_cache.__module__  # silence linter
    from web_monolith.auth import discovery as _disc
    _disc._fetch_jwks.cache_clear()  # type: ignore[attr-defined]
    yield WELL_KNOWN_OKTA
    clear_discovery_cache()
    from web_monolith.auth import discovery as _disc2
    _disc2._fetch_jwks.cache_clear()  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# Test 1 — Okta discovery parses well-known config
# ---------------------------------------------------------------------------


def test_okta_discovery_parses_well_known_config(okta_discovery: dict) -> None:
    """``discover_oidc_provider`` returns a typed :class:`OIDCDiscovery` from
    Okta's ``/.well-known/openid-configuration`` with the expected
    endpoints + scopes."""
    disc = discover_oidc_provider(WELL_KNOWN_OKTA["issuer"])
    assert disc.issuer == WELL_KNOWN_OKTA["issuer"]
    assert disc.authorization_endpoint == WELL_KNOWN_OKTA["authorization_endpoint"]
    assert disc.token_endpoint == WELL_KNOWN_OKTA["token_endpoint"]
    assert disc.jwks_uri == WELL_KNOWN_OKTA["jwks_uri"]
    assert "groups" in disc.scopes_supported
    assert "RS256" in disc.id_token_signing_alg_values_supported


# ---------------------------------------------------------------------------
# Test 2 — Okta Authorization Code + PKCE flow
# ---------------------------------------------------------------------------


def test_okta_pkce_authorization_code_flow(okta_discovery: dict) -> None:
    """``OktaProvider.authorize_redirect`` builds a PKCE URL with all
    required parameters: response_type=code, client_id, redirect_uri,
    scope, state, code_challenge, code_challenge_method=S256."""
    cfg = IdPConfig(
        idp_provider="okta",
        idp_issuer_url=WELL_KNOWN_OKTA["issuer"],
        idp_client_id="okta-client-id",
        idp_redirect_uri="https://app.novel-fusion.example/auth/callback",
        idp_scopes=("openid", "profile", "email", "groups"),
        idp_admin_group="novel-fusion-admins",
    )
    provider = OktaProvider(config=cfg, discovery=okta_discovery)
    url = provider.authorize_redirect(state="state-abc", code_verifier="v" * 50)
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    assert parsed.scheme == "https"
    assert qs["response_type"] == ["code"]
    assert qs["client_id"] == ["okta-client-id"]
    assert qs["redirect_uri"] == [cfg.idp_redirect_uri]
    assert qs["state"] == ["state-abc"]
    assert qs["code_challenge_method"] == ["S256"]
    assert "code_challenge" in qs
    # PKCE S256: code_challenge must be 43 chars (base64url SHA-256).
    assert len(qs["code_challenge"][0]) == 43


# ---------------------------------------------------------------------------
# Test 3 — Auth0 Universal Login with custom claims
# ---------------------------------------------------------------------------


def test_auth0_universal_login_with_custom_claims(rsa_keys: dict) -> None:
    """Auth0's namespaced claims (``https://novel-fusion.app/roles``) map
    correctly to :class:`Role` values via the shared
    :func:`_claim_roles_from_payload` helper."""
    from web_monolith.auth.providers import _verify_token_basic

    fetcher = _StaticFetcher()
    fetcher.register_discovery(
        f"{WELL_KNOWN_AUTH0['issuer'].rstrip('/')}/.well-known/openid-configuration",
        WELL_KNOWN_AUTH0,
    )
    fetcher.register_jwks(WELL_KNOWN_AUTH0["jwks_uri"], {"keys": [rsa_keys["jwk"]]})
    _set_fetcher(fetcher)
    from web_monolith.auth import discovery as _disc
    _disc._fetch_jwks.cache_clear()  # type: ignore[attr-defined]
    clear_discovery_cache()

    now = int(time.time())
    claims = {
        "iss": WELL_KNOWN_AUTH0["issuer"],
        "sub": "auth0|alice",
        "email": "alice@example.com",
        "name": "Alice Editor",
        "https://novel-fusion.app/roles": ["novel-fusion-editors", "novel-fusion-authors"],
        "iat": now,
        "exp": now + 3600,
    }
    token = _sign_jwt_rs256(claims, rsa_keys["private_pem"])
    assert token  # signing must succeed (cryptography installed)
    payload = _verify_token_basic(
        token,
        expected_issuer=claims["iss"],
        jwks_uri=WELL_KNOWN_AUTH0["jwks_uri"],
        clock_skew_s=300,
    )
    assert payload is not None
    assert payload["email"] == "alice@example.com"

    cfg = IdPConfig(
        idp_provider="auth0",
        idp_issuer_url=claims["iss"],
        idp_client_id="auth0-client",
        idp_admin_group="novel-fusion-admins",
    )
    provider = Auth0Provider(config=cfg, discovery=None)
    user = provider.verify_token(token)
    assert user is not None
    assert user.email == "alice@example.com"
    assert Role.EDITOR in user.roles
    assert Role.AUTHOR in user.roles
    assert user.provider == "auth0"


# ---------------------------------------------------------------------------
# Test 4 — Azure AD MSAL token exchange (shape verification)
# ---------------------------------------------------------------------------


def test_azure_ad_msal_token_exchange(rsa_keys: dict) -> None:
    """``AzureADProvider`` builds the right authority URL for B2C and
    standard Azure AD; ``verify_token`` accepts a properly-signed
    RS256 JWT from the Microsoft issuer."""
    from web_monolith.auth.providers import _verify_token_basic

    fetcher = _StaticFetcher()
    fetcher.register_discovery(
        f"{WELL_KNOWN_AZURE['issuer']}/.well-known/openid-configuration",
        WELL_KNOWN_AZURE,
    )
    fetcher.register_jwks(WELL_KNOWN_AZURE["jwks_uri"], {"keys": [rsa_keys["jwk"]]})
    _set_fetcher(fetcher)
    from web_monolith.auth import discovery as _disc
    _disc._fetch_jwks.cache_clear()  # type: ignore[attr-defined]
    clear_discovery_cache()

    cfg = IdPConfig(
        idp_provider="azure_ad",
        idp_issuer_url=WELL_KNOWN_AZURE["issuer"],
        idp_client_id="azure-client",
        idp_audience="api://novel-fusion",
        azure_tenant_id="common",
    )
    provider = AzureADProvider(config=cfg, discovery=WELL_KNOWN_AZURE)

    # B2C authority when a user flow is configured.
    cfg_b2c = IdPConfig(
        idp_provider="azure_ad",
        idp_issuer_url="mytenant.onmicrosoft.com",
        idp_client_id="azure-b2c-client",
        azure_tenant_id="mytenant",
        azure_b2c_user_flow="B2C_1_signupsignin",
    )
    provider_b2c = AzureADProvider(config=cfg_b2c, discovery=None)
    auth_url = provider_b2c.authorize_redirect(state="st", code_verifier="v" * 50)
    assert "b2clogin.com" in auth_url
    assert "B2C_1_signupsignin" in auth_url

    # MSAL may or may not be installed in CI; the important contract
    # is that ``exchange_code`` returns ``None`` (the live exchange
    # lives in production wiring, not in the provider) rather than
    # crashing.  When MSAL IS present, the slim stub still bails out
    # so unit tests don't accidentally hit the network.
    assert provider_b2c.exchange_code("code-123", "v" * 50) is None
    assert provider_b2c.exchange_code("", "") is None

    # Now sign a valid token + verify the standard path.
    now = int(time.time())
    claims = {
        "iss": WELL_KNOWN_AZURE["issuer"],
        "sub": "oid-abc",
        "oid": "oid-abc",
        "email": "bob@example.com",
        "name": "Bob Reviewer",
        "groups": ["novel-fusion-reviewers"],
        "aud": "azure-client",
        "iat": now,
        "exp": now + 3600,
    }
    token = _sign_jwt_rs256(claims, rsa_keys["private_pem"])
    user = provider.verify_token(token)
    assert user is not None
    assert user.email == "bob@example.com"
    assert user.provider == "azure_ad"
    assert Role.REVIEWER in user.roles


# ---------------------------------------------------------------------------
# Test 5 — JIT provisioner creates user on first login
# ---------------------------------------------------------------------------


def test_jit_provisioner_creates_user_on_first_login(tmp_path: Path) -> None:
    """``JITProvisioner.provision`` creates a new row on the first call
    and returns a :class:`User` with the expected role mapping."""
    cfg = IdPConfig(idp_provider="okta", idp_admin_group="novel-fusion-admins")
    provisioner = JITProvisioner(db_path=tmp_path / "jit.db", config=cfg)
    user = provisioner.provision(
        email="carol@example.com",
        display_name="Carol Admin",
        provider="okta",
        provider_sub="okta|carol",
        groups=["novel-fusion-admins", "novel-fusion-editors"],
    )
    assert user.email == "carol@example.com"
    assert Role.ADMIN in user.roles
    assert Role.EDITOR in user.roles
    # Idempotency: a second ``lookup`` returns the same user_id.
    again = provisioner.lookup(provider="okta", provider_sub="okta|carol")
    assert again is not None
    assert again.id == user.id


# ---------------------------------------------------------------------------
# Test 6 — JIT provisioner is idempotent on re-login
# ---------------------------------------------------------------------------


def test_jit_provisioner_idempotent_on_relogin(tmp_path: Path) -> None:
    """Re-logging in the same user updates ``last_login_at`` + roles
    without creating a duplicate row."""
    cfg = IdPConfig(idp_provider="okta", idp_admin_group="novel-fusion-admins")
    provisioner = JITProvisioner(db_path=tmp_path / "jit.db", config=cfg)
    u1 = provisioner.provision(
        email="dave@example.com",
        display_name="Dave Author",
        provider="okta",
        provider_sub="okta|dave",
        groups=["novel-fusion-authors"],
    )
    u2 = provisioner.provision(
        email="dave@example.com",
        display_name="Dave Editor",
        provider="okta",
        provider_sub="okta|dave",
        groups=["novel-fusion-editors"],
    )
    # Same id (deterministic hash), role updated to reflect new group.
    assert u1.id == u2.id
    assert Role.EDITOR in u2.roles
    assert Role.AUTHOR not in u2.roles
    # Idempotency: the SQLite row count for this (provider, sub) is 1.
    with provisioner._connect() as conn:  # type: ignore[attr-defined]
        rows = conn.execute(
            "SELECT COUNT(*) AS n FROM jit_users WHERE provider='okta' AND provider_sub='okta|dave'"
        ).fetchone()
    assert rows["n"] == 1


# ---------------------------------------------------------------------------
# Test 7 — SCIM webhook user.created event
# ---------------------------------------------------------------------------


def test_scim_webhook_user_created_event(tmp_path: Path) -> None:
    """``handle_scim_event`` provisions a user on ``user.created`` and
    the HMAC-SHA256 signature round-trips through the constant-time
    comparator."""
    cfg = IdPConfig(idp_provider="okta", idp_admin_group="novel-fusion-admins")
    provisioner = JITProvisioner(db_path=tmp_path / "jit.db", config=cfg)
    secret = "scim-shared-secret-1234567890"
    payload = {
        "event": "user.created",
        "user": {
            "id": "okta|eve",
            "email": "eve@example.com",
            "displayName": "Eve Reviewer",
            "groups": ["novel-fusion-reviewers"],
        },
    }
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    sig = compute_scim_signature(body, secret)
    # Round-trip: signature must verify via the constant-time path.
    assert verify_scim_signature(body, sig, secret)
    # Tampered body → invalid.
    tampered = body + b"x"
    assert not verify_scim_signature(tampered, sig, secret)
    # Wrong secret → invalid.
    assert not verify_scim_signature(body, sig, "wrong-secret")

    result = handle_scim_event(payload, provisioner=provisioner)
    assert result["ok"] is True
    assert result["event"] == "user.created"
    assert result["action"] == "upserted"
    user = provisioner.lookup(provider="okta", provider_sub="okta|eve")
    assert user is not None
    assert user.email == "eve@example.com"
    assert Role.REVIEWER in user.roles


# ---------------------------------------------------------------------------
# Test 8 — IdP clock skew detection
# ---------------------------------------------------------------------------


def test_idp_clock_skew_detection() -> None:
    """``check_token_clock_skew`` returns the absolute delta between
    the IdP's ``auth_time`` claim and the local clock; the
    ``clock_skew_check`` helper returns zero when no IdP-issued
    timestamp is available (cold-cache case)."""
    now = int(time.time())
    # 30s skew — within the 5min default tolerance.
    delta_30 = check_token_clock_skew(
        auth_time=now - 30, local_now=now, tolerance_s=300
    )
    assert delta_30.total_seconds() == pytest.approx(30.0)
    # 600s skew — well past the tolerance, but the helper still
    # returns the absolute delta (the caller decides what to do).
    delta_600 = check_token_clock_skew(
        auth_time=now - 600, local_now=now, tolerance_s=300
    )
    assert delta_600.total_seconds() == pytest.approx(600.0)
    # Cold cache: no auth_time → zero delta, never a denial.
    assert clock_skew_check("https://dev-12345.okta.com").total_seconds() == 0.0
    # ``map_group_to_role`` works for the renamed admin group case.
    cfg = IdPConfig(idp_admin_group="my-custom-admins")
    assert map_group_to_role("my-custom-admins", admin_group=cfg.idp_admin_group) == "ADMIN"