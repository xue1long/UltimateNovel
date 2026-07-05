"""V2.8 task 1 — billing routes integration tests (4 tests).

Hermetic: every test pins a fresh in-memory pricing store + fake
stripe SDK into the FastAPI ``dependency_overrides`` map so the
production singletons never get initialised.  The ``STRIPE_TEST_KEY``
env var is set per-test and the fake stripe SDK is installed into
``sys.modules`` so no real HTTP traffic ever leaves the test process.
"""
from __future__ import annotations

import os
import sys
import types
from pathlib import Path

import pytest

_PKG_ROOT = Path(__file__).resolve().parents[2]
for src_dir in sorted(_PKG_ROOT.glob("*/src")):
    spath = str(src_dir)
    if spath not in sys.path:
        sys.path.insert(0, spath)


# ---------------------------------------------------------------------------
# Fake stripe SDK (lives in this test file so we don't touch the real one)
# ---------------------------------------------------------------------------


class _FakeSession:
    def __init__(self, **kwargs):
        self._d = {"id": "cs_test_fake", "url": "https://stripe.test/cs_test_fake", **kwargs}

    def __getitem__(self, k):
        return self._d[k]

    def keys(self):
        return self._d.keys()


class _FakeCheckout:
    class Session:
        @staticmethod
        def create(**kwargs):
            return _FakeSession(**kwargs)


class _FakeAccount:
    @staticmethod
    def create(**kwargs):
        return {"id": "acct_test_fake", **kwargs}


class _FakeWebhook:
    @staticmethod
    def construct_event(payload, sig, secret):
        return {"id": "evt_test_fake", "payload": payload}


def _install_fake_stripe() -> None:
    fake = types.ModuleType("stripe")
    fake.api_key = ""
    fake.checkout = _FakeCheckout()
    fake.Account = _FakeAccount
    fake.Webhook = _FakeWebhook
    sys.modules["stripe"] = fake
    sys.modules.setdefault("stripe.checkout", types.ModuleType("stripe.checkout"))


@pytest.fixture(autouse=True)
def _stripe_env(monkeypatch):
    monkeypatch.setenv("STRIPE_TEST_KEY", "sk_test_fake0123456789abcdef")
    yield


@pytest.fixture
def fake_stripe():
    _install_fake_stripe()
    yield
    sys.modules.pop("stripe", None)
    sys.modules.pop("stripe.checkout", None)


# ---------------------------------------------------------------------------
# App + tenant middleware override
# ---------------------------------------------------------------------------


@pytest.fixture
def billing_app(fake_stripe, tmp_path, monkeypatch):
    """A FastAPI app with private in-memory billing store + a fake stripe SDK."""
    from web_monolith.routes import billing as billing_mod
    billing_mod._reset_singletons_for_tests()

    from web_monolith.tenancy.middleware import TenantMiddleware
    from web_monolith.tenancy.store import TenantStore
    from web_monolith.tenancy import Tenant, TenantPlan, TenantStatus
    tstore_db = tmp_path / "tenants.db"
    tstore = TenantStore(db_path=str(tstore_db))
    tstore.create_tenant(
        Tenant(
            id="acme",
            plan=TenantPlan.PRO,
            status=TenantStatus.ACTIVE,
        )
    )
    TenantMiddleware.set_tenant_store_override(tstore)

    from publishing_epub_tts.billing.pricing import (
        PricingAdmin,
        VoicePricingStore,
    )
    from publishing_epub_tts.billing.stripe_client import StripeTestClient
    from fastapi.testclient import TestClient
    from web_monolith.main import create_app

    pricing_store = VoicePricingStore.in_memory()
    admin = PricingAdmin(store=pricing_store, audit_fn=None)
    # Seed one voice so the checkout endpoint has something to sell.
    admin.set_pricing(
        voice_id="alice",
        owner_tenant_id="acme",
        unit_amount_cents=1999,
        currency="USD",
        actor_id="seed",
    )
    stripe_client = StripeTestClient()

    app = create_app()
    app.dependency_overrides[billing_mod.get_pricing_store] = lambda: pricing_store
    app.dependency_overrides[billing_mod.get_pricing_admin] = lambda: admin
    app.dependency_overrides[billing_mod.get_stripe_client] = lambda: stripe_client
    client = TestClient(app)
    try:
        yield client, pricing_store, admin, stripe_client
    finally:
        TenantMiddleware.set_tenant_store_override(None)
        billing_mod._reset_singletons_for_tests()


# ---------------------------------------------------------------------------
# 1. POST /billing/checkout
# ---------------------------------------------------------------------------


def test_checkout_creates_session_in_test_mode(billing_app):
    """POST /billing/checkout returns 201 + a fake test session."""
    client, _, _, _ = billing_app
    resp = client.post(
        "/billing/checkout",
        headers={"x-tenant-id": "acme"},
        json={"voice_id": "alice", "quantity": 1},
    )
    assert resp.status_code == 201, f"checkout failed: {resp.text}"
    body = resp.json()
    assert body["session_id"] == "cs_test_fake"
    assert body["test_mode"] is True
    assert body["unit_amount_cents"] == 1999
    assert body["voice_id"] == "alice"


def test_checkout_404_for_unknown_voice(billing_app):
    """POST /billing/checkout returns 404 when no pricing exists."""
    client, _, _, _ = billing_app
    resp = client.post(
        "/billing/checkout",
        headers={"x-tenant-id": "acme"},
        json={"voice_id": "unknown", "quantity": 1},
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# 2. GET /billing/invoices/{tenant_id}/{month}
# ---------------------------------------------------------------------------


def test_get_invoice_returns_pdf_bytes(billing_app):
    """GET /billing/invoices/acme/2026-07 returns a PDF byte stream."""
    client, _, _, _ = billing_app
    resp = client.get(
        "/billing/invoices/acme/2026-07",
        headers={"x-tenant-id": "acme"},
    )
    assert resp.status_code == 200, f"invoice failed: {resp.text}"
    assert resp.headers["content-type"].startswith("application/pdf")
    assert resp.headers["x-billing-test-mode"] == "true"
    body = resp.content
    assert body[:5] == b"%PDF-"


def test_get_invoice_rejects_bad_month(billing_app):
    """GET /billing/invoices returns 400 for malformed month tags."""
    client, _, _, _ = billing_app
    resp = client.get(
        "/billing/invoices/acme/2026-7",
        headers={"x-tenant-id": "acme"},
    )
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# 3. GET /billing/pricing/{voice_id}
# ---------------------------------------------------------------------------


def test_get_pricing_returns_seeded_voice(billing_app):
    """GET /billing/pricing/alice returns the seeded 1999 cents price."""
    client, _, _, _ = billing_app
    resp = client.get(
        "/billing/pricing/alice",
        headers={"x-tenant-id": "acme"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["unit_amount_cents"] == 1999
    assert body["currency"] == "USD"


def test_get_pricing_404_for_unknown_voice(billing_app):
    """GET /billing/pricing/unknown returns 404."""
    client, _, _, _ = billing_app
    resp = client.get(
        "/billing/pricing/unknown",
        headers={"x-tenant-id": "acme"},
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# 4. POST /billing/pricing/{voice_id} (admin only)
# ---------------------------------------------------------------------------


def test_post_pricing_requires_admin(billing_app):
    """POST /billing/pricing returns 403 for non-admin callers."""
    client, _, _, _ = billing_app
    resp = client.post(
        "/billing/pricing/bob",
        headers={"x-tenant-id": "acme"},
        json={"unit_amount_cents": 499},
    )
    assert resp.status_code == 403


def test_post_pricing_admin_can_upsert(billing_app):
    """POST /billing/pricing with admin role persists the new price."""
    client, pricing_store, _, _ = billing_app
    resp = client.post(
        "/billing/pricing/bob",
        headers={
            "x-tenant-id": "acme",
            "x-user-roles": "ADMIN",
        },
        json={
            "unit_amount_cents": 499,
            "currency": "USD",
            "platform_fee_pct": 10.0,
            "actor_id": "opsbot",
        },
    )
    assert resp.status_code == 200, f"upsert failed: {resp.text}"
    body = resp.json()
    assert body["unit_amount_cents"] == 499
    assert body["updated_by"] == "opsbot"
    assert pricing_store.get("bob") is not None


# ---------------------------------------------------------------------------
# 5. End-to-end safety rail — guard refuses if STRIPE_TEST_MODE flips
# ---------------------------------------------------------------------------


def test_checkout_refuses_when_test_mode_disabled(billing_app, monkeypatch):
    """Flipping STRIPE_TEST_MODE causes the guard to block the checkout call."""
    client, _, _, _ = billing_app
    from publishing_epub_tts.billing import stripe_client as sc

    original = sc.STRIPE_TEST_MODE
    sc.STRIPE_TEST_MODE = False
    try:
        resp = client.post(
            "/billing/checkout",
            headers={"x-tenant-id": "acme"},
            json={"voice_id": "alice", "quantity": 1},
        )
        # The guard raises StripeTestModeError which the route surfaces
        # as a 502 (bad gateway). Either 502 or 500 are acceptable —
        # both demonstrate the call did not succeed.
        assert resp.status_code in (500, 502), (
            f"expected error when test mode flipped; got {resp.status_code}"
        )
    finally:
        sc.STRIPE_TEST_MODE = original