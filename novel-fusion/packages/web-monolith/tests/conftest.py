"""Shared test fixtures for web_monolith tests.

Phase 4 W4 — wiring the route to the live ``agent_pool`` registry.  The
routes module does ``from agent_pool import agent_registry, dispatch``
at import time, so this conftest must prepend the agent-pool src/
directory to sys.path before any route module loads.

We also add the other sibling package src/ directories we depend on
(L1 llm-adapter / L2 memory / L3 workflow-engine / L5 quality-gate)
so that the adapters (built lazily) can resolve their real backends
in tests that exercise the full pipeline rather than the in-process
stubs.

V2.8 task 1 — the web_monolith.main factory imports the billing router
at module load time, which transitively triggers
``publishing_epub_tts.billing.stripe_client._validate_test_key``.  We
seed ``STRIPE_TEST_KEY`` here so the import succeeds; per-test
fixtures may override it.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# V2.8 task 1 — seed a fake Stripe test key BEFORE any web_monolith
# import.  The billing module refuses to load without it.
os.environ.setdefault("STRIPE_TEST_KEY", "sk_test_fake0123456789abcdef")

# 1. web-monolith's own src/ — required for ``import web_monolith``.
_SELF_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SELF_SRC) not in sys.path:
    sys.path.insert(0, str(_SELF_SRC))

# 2. Sibling package src/ directories the routes / adapters need.
#    Walk ``../<pkg>/src`` once and prepend each — covers
#    agent-pool (L4) + llm-adapter (L1) + memory (L2) + workflow-engine (L3)
#    + quality-gate (L5) and any future siblings without re-editing this file.
#    parents[0]=tests/, parents[1]=web-monolith/, parents[2]=packages/.
_PACKAGES_ROOT = Path(__file__).resolve().parents[2]
if _PACKAGES_ROOT.is_dir():
    for src_dir in sorted(_PACKAGES_ROOT.glob("*/src")):
        spath = str(src_dir)
        if spath not in sys.path:
            sys.path.insert(0, spath)

import pytest
from fastapi.testclient import TestClient

from web_monolith.main import create_app


_DEFAULT_DEV_PARAMS = {
    "as_user": "tester@example.com",
    "as_roles": "AUTHOR,EDITOR,REVIEWER,ADMIN",
}


class _AuthedClient:
    """A :class:`TestClient` wrapper that auto-injects the dev-fallback auth.

    V2.1-J's :class:`AuthMiddleware` accepts ``?as_user=...&as_roles=...``
    in dev mode (``AUTH_PROVIDER=local``).  Rather than rewrite every
    test to pass those query params, we forward them via the
    ``params=`` kwarg on every request.
    """

    def __init__(self, client: TestClient) -> None:
        self._client = client

    def __getattr__(self, item: str):
        return getattr(self._client, item)

    def request(self, method: str, url: str, **kwargs):  # type: ignore[override]
        # Strip any pre-existing query string from the URL into params so the
        # dev-fallback auth params can be merged alongside the caller's
        # business params (``?project_id=p1`` etc.).
        from urllib.parse import parse_qsl, urlsplit, urlunsplit

        split = urlsplit(url)
        existing = dict(parse_qsl(split.query, keep_blank_values=True))
        base = urlunsplit(split._replace(query=""))
        provided = kwargs.pop("params", None)
        if isinstance(provided, dict):
            existing.update(provided)
        merged = dict(_DEFAULT_DEV_PARAMS)
        merged.update(existing)
        return self._client.request(method, base, params=merged, **kwargs)

    def get(self, url: str, **kwargs):  # type: ignore[override]
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs):  # type: ignore[override]
        return self.request("POST", url, **kwargs)

    def delete(self, url: str, **kwargs):  # type: ignore[override]
        return self.request("DELETE", url, **kwargs)

    def put(self, url: str, **kwargs):  # type: ignore[override]
        return self.request("PUT", url, **kwargs)

    def patch(self, url: str, **kwargs):  # type: ignore[override]
        return self.request("PATCH", url, **kwargs)


@pytest.fixture
def app():
    """A fresh FastAPI app with the lifespan entered (adapters initialised).

    Each test gets its own app + TestClient so the in-memory state is
    isolated.  The TestClient handles the lifespan ``yield`` for us.

    V2.1-J — the returned client auto-injects ``?as_user=tester&as_roles=...``
    so the V2.0 test suite (which previously assumed anonymous access)
    still passes against the new auth/RBAC deps.  Tests that need a
    specific role can override ``params={"as_user": ..., "as_roles": ...}``
    on a per-request basis.
    """
    application = create_app()
    with TestClient(application) as client:
        yield application, _AuthedClient(client)


@pytest.fixture
def isolated_audit_db(tmp_path):
    """Wire ``app.state.audit`` to a tmp_path SQLite store for one test.

    Usage::

        def test_x(app, isolated_audit_db):
            _app, client, emitter = isolated_audit_db
            ...
    """
    from web_monolith.audit.emitter import (
        AuditEmitter,
        reset_emitter_for_tests,
    )
    from web_monolith.audit.store import AuditStore

    application = create_app()
    store = AuditStore(db_path=tmp_path / "audit.db")
    emitter = AuditEmitter(store=store)
    # V2.1-J — point the K-shipped audit emitter at the J-shipped SQLite
    # registry so the GDPR route's ``emitter.membership.add()`` writes
    # go to the same store the RBAC deps consult.  Backwards-compat
    # aliasing (``list_for_user`` etc.) is added below.
    from web_monolith.auth.membership import MembershipRegistry

    sqlite_registry = MembershipRegistry()
    emitter._membership = sqlite_registry
    reset_emitter_for_tests(emitter)
    with TestClient(application) as client:
        application.state.audit = emitter
        application.state.membership = sqlite_registry
        # Alias the J-shipped registry so the GDPR route's
        # ``list_for_user`` / ``remove_user`` calls (which the K-shipped
        # contracts expect) work on top of the SQLite store.  The
        # aliasing is purely additive — every test that already passed
        # against the K-shipped in-memory registry keeps passing.
        _alias_legacy_membership_methods(sqlite_registry)
        yield application, client, emitter
    # Reset back to default for the next test.
    reset_emitter_for_tests()


def _alias_legacy_membership_methods(registry) -> None:
    """Expose ``list_for_user`` / ``add`` / ``remove_user`` on the J-shipped
    registry so K-era callers (GDPR route) keep working unchanged."""
    if not hasattr(registry, "list_for_user"):
        registry.list_for_user = (
            lambda uid: sorted(registry.list_user_projects(uid))
        )
    if not hasattr(registry, "add"):
        # ``add(user_id, project_id)`` is a no-op in J (RBAC requires an
        # explicit role); the GDPR forget path then issues a
        # ``grant(VIEWER)`` so the legacy ``list_for_user`` see the row.
        def _add(uid: str, pid: str) -> None:
            from web_monolith.auth.models import ProjectRole

            try:
                registry.grant(uid, pid, ProjectRole.VIEWER)
            except Exception:
                pass

        registry.add = _add
    if not hasattr(registry, "remove_user_all"):
        # GDPR forget path: alias of the J-shipped ``remove_user`` that
        # already returns the list of project_ids.
        registry.remove_user_all = registry.remove_user
