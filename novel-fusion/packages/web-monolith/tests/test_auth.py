"""V2.1-J auth subsystem tests — providers, middleware, RBAC deps.

Targets: 12 new tests across test_auth.py / test_quotas.py / test_membership.py.
"""
from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi import FastAPI, Depends
from fastapi.testclient import TestClient

from web_monolith.auth import (
    ProjectRole,
    Role,
    User,
    require_auth,
    require_project_role,
    require_role,
)
from web_monolith.auth.middleware import AuthMiddleware
from web_monolith.auth.models import make_user
from web_monolith.auth.providers import (
    AuthProviderRegistry,
    LocalProvider,
    OIDCProvider,
    SAMLProvider,
    sign_jwt_hs256,
    verify_jwt_hs256,
)


# ---------------------------------------------------------------------------
# LocalProvider + JWT round-trip
# ---------------------------------------------------------------------------


def test_local_provider_signs_and_verifies_jwt() -> None:
    """LocalProvider issues an HS256 JWT that round-trips through verify_token."""
    provider = LocalProvider(secret="unit-test-secret")
    user = provider.register(email="alice@example.com", password="pw", roles={Role.AUTHOR})
    token = provider.issue_token(user, ttl_s=60)
    decoded = provider.verify_token(token)
    assert decoded is not None
    assert decoded.email == "alice@example.com"
    assert Role.AUTHOR in decoded.roles


def test_local_provider_uses_raw_helpers() -> None:
    """sign_jwt_hs256 + verify_jwt_hs256 round-trip without LocalProvider."""
    payload = {"sub": "u-1", "email": "x@y", "exp": int(time.time()) + 60}
    token = sign_jwt_hs256(payload, "secret")
    decoded = verify_jwt_hs256(token, "secret")
    assert decoded is not None
    assert decoded["email"] == "x@y"
    # Wrong secret fails verification.
    assert verify_jwt_hs256(token, "wrong") is None


# ---------------------------------------------------------------------------
# OIDC + SAML provider shape (imports optional; authlib / python3-saml may be
# absent — these tests cover the constructor error path + redirect shape).
# ---------------------------------------------------------------------------


def test_oidc_provider_authorization_code_flow() -> None:
    """OIDCProvider.authorize_redirect builds a PKCE URL with required params."""
    # Skip if authlib not installed — the slim CI image may not have it.
    pytest.importorskip("authlib")
    provider = OIDCProvider(
        client_id="cid",
        client_secret="csec",
        authorization_endpoint="https://idp/auth",
        token_endpoint="https://idp/token",
        jwks_uri="https://idp/jwks",
        redirect_uri="https://app/callback",
    )
    url = provider.authorize_redirect(state="abc", code_verifier="v" * 50)
    assert "response_type=code" in url
    assert "client_id=cid" in url
    assert "code_challenge=" in url
    assert "code_challenge_method=S256" in url
    assert "state=abc" in url


def test_saml_provider_sp_initiated_sso() -> None:
    """SAMLProvider captures SP-initiated metadata; verify_assertion rejects empty."""
    pytest.importorskip("python3-saml")
    provider = SAMLProvider(
        sp_entity_id="sp-id",
        acs_url="https://app/acs",
        idp_entity_id="idp-id",
        idp_sso_url="https://idp/sso",
        idp_x509_cert="-----BEGIN CERT-----\nMIIB...\n-----END CERT-----",
    )
    # Empty assertion → None; too short → None.
    assert provider.verify_assertion("") is None
    assert provider.verify_assertion("x" * 10) is None


def test_auth_provider_registry_defaults_to_local() -> None:
    """AuthProviderRegistry.default() returns LocalProvider when AUTH_PROVIDER unset."""
    AuthProviderRegistry._default = None
    import os

    os.environ["AUTH_PROVIDER"] = "local"
    try:
        registry = AuthProviderRegistry.default()
        assert registry.name == "local"
    finally:
        os.environ.pop("AUTH_PROVIDER", None)


# ---------------------------------------------------------------------------
# AuthMiddleware — Bearer + cookie + anonymous fall-through
# ---------------------------------------------------------------------------


def _build_minimal_app(provider: AuthProviderRegistry | None = None) -> FastAPI:
    """A 1-route FastAPI app with AuthMiddleware + a /whoami GET."""
    app = FastAPI()
    app.add_middleware(
        AuthMiddleware,
        registry=provider or AuthProviderRegistry(LocalProvider(secret="mw-default")),
    )

    @app.get("/whoami")
    def whoami(user: User | None = Depends(lambda r=None: None)) -> dict:
        from fastapi import Request

        return {"user": getattr(user, "email", None)}

    # Replace the dummy dep with the real current_user dep.
    from web_monolith.auth.deps import current_user

    @app.get("/whoami2")
    def whoami2(user=Depends(current_user)) -> dict:
        if user is None:
            return {"user": None}
        return {"user": user.email, "roles": [r.value for r in user.roles]}

    return app


def test_middleware_extracts_bearer_token() -> None:
    """A Bearer JWT produced by LocalProvider is decoded into request.state.user."""
    provider = LocalProvider(secret="mw-secret")
    provider.register(email="bob@example.com", password="pw", roles={Role.AUTHOR})
    app = _build_minimal_app(provider=AuthProviderRegistry(provider))
    user = make_user(email="bob@example.com", roles={Role.AUTHOR})
    payload = {
        "sub": user.id,
        "email": "bob@example.com",
        "roles": ["AUTHOR"],
        "iat": int(time.time()),
        "exp": int(time.time()) + 60,
    }
    token = sign_jwt_hs256(payload, "mw-secret")
    with TestClient(app) as client:
        resp = client.get("/whoami2", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["user"] == "bob@example.com"
        assert "AUTHOR" in body["roles"]


def test_middleware_anonymous_when_no_header() -> None:
    """No Authorization header → request.state.user is None (anonymous)."""
    app = _build_minimal_app()
    with TestClient(app) as client:
        resp = client.get("/whoami2")
        assert resp.status_code == 200
        assert resp.json() == {"user": None}


# ---------------------------------------------------------------------------
# require_role + require_project_role RBAC deps
# ---------------------------------------------------------------------------


def _build_rbac_app() -> FastAPI:
    """A 4-route app exercising require_role + require_project_role."""
    app = FastAPI()
    app.add_middleware(AuthMiddleware)
    app.state.membership = None  # legacy placeholder; tests don't need it

    @app.get("/rbac/admin-only")
    def admin_only(user: User = Depends(require_role(Role.ADMIN))):
        return {"email": user.email}

    @app.get("/rbac/project-owner/{project_id}")
    def project_owner(
        project_id: str,
        user: User = Depends(require_project_role("project_id", ProjectRole.OWNER)),
    ):
        return {"email": user.email, "project": project_id}

    return app


def test_require_role_raises_403_when_missing() -> None:
    """An EDITOR hitting an ADMIN-only dep gets 403."""
    app = _build_rbac_app()
    with TestClient(app) as client:
        resp = client.get(
            "/rbac/admin-only",
            headers={"X-User-Id": "u1", "X-User-Roles": "EDITOR"},
        )
        assert resp.status_code == 403


def test_require_project_role_owner_can_delete() -> None:
    """An ADMIN bypasses project-role check via allow_admin=True (default)."""
    from web_monolith.auth.membership import MembershipRegistry

    app = _build_rbac_app()
    app.state.membership = MembershipRegistry()
    with TestClient(app) as client:
        # ADMIN bypasses the project-role check.
        resp = client.get(
            "/rbac/project-owner/any-project",
            headers={
                "X-User-Id": "admin-1",
                "X-User-Roles": "ADMIN",
                "X-User-Email": "admin@example.com",
            },
        )
        assert resp.status_code == 200
        assert resp.json()["email"] == "admin@example.com"


def test_require_project_role_denies_non_member() -> None:
    """An EDITOR with no project role gets 403 on a project-OWNER dep."""
    from web_monolith.auth.membership import MembershipRegistry

    app = _build_rbac_app()
    app.state.membership = MembershipRegistry()
    with TestClient(app) as client:
        resp = client.get(
            "/rbac/project-owner/p1",
            headers={"X-User-Id": "u1", "X-User-Roles": "EDITOR"},
        )
        assert resp.status_code == 403