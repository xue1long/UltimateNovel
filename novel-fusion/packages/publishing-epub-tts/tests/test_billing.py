"""V2.8 task 1 — billing package unit tests (mocked Stripe).

The :mod:`billing.stripe_client` module is tested in isolation; the
``stripe`` SDK is replaced with a small fake installed into
``sys.modules`` so no real HTTP traffic ever leaves the test process.

Test groups:

1. ``test_stripe_*`` — five tests covering the StripeTestClient
   hard guards + lazy SDK dispatch.
2. ``test_pricing_*`` — four tests covering CRUD + audit emission.
3. ``test_invoice_*`` — three tests covering the PDF renderer.

A test fixture that drops ``STRIPE_TEST_KEY`` between tests keeps
the suite hermetic.
"""
from __future__ import annotations

import os
import sys
import types
from pathlib import Path

import pytest

# Mirror the V2.7 test layout: the inner pyproject.toml makes pytest
# treat this package as rootdir, so the parent conftest never runs.
# Insert the package's own src/ onto sys.path so ``import
# publishing_epub_tts`` resolves.
_PKG_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_PKG_SRC) not in sys.path:
    sys.path.insert(0, str(_PKG_SRC))


# ---------------------------------------------------------------------------
# Stripe fake (installed into sys.modules before importing the package)
# ---------------------------------------------------------------------------


class _FakeStripeSession:
    def __init__(self, **kwargs):
        self._data = {
            "id": "cs_test_fake",
            "url": "https://checkout.stripe.test/c/cs_test_fake",
            **kwargs,
        }

    def __getitem__(self, key):
        return self._data[key]

    def keys(self):
        return self._data.keys()


class _FakeStripeAccount:
    def __init__(self, **kwargs):
        self._data = {
            "id": "acct_test_fake",
            **kwargs,
        }

    def __getitem__(self, key):
        return self._data[key]

    def keys(self):
        return self._data.keys()


class _FakeCheckout:
    class _Session:
        @staticmethod
        def create(**kwargs):
            return _FakeStripeSession(**kwargs)

    Session = _Session


class _FakeAccount:
    @staticmethod
    def create(**kwargs):
        return _FakeStripeAccount(**kwargs)


class _FakeWebhook:
    @staticmethod
    def construct_event(payload, sig_header, secret):
        # The fake returns the payload bytes wrapped in a dict-like.
        return {"id": "evt_test_fake", "payload": payload, "sig": sig_header}


class _FakeStripeModule(types.ModuleType):
    """Stand-in for the real ``stripe`` SDK."""

    def __init__(self) -> None:
        super().__init__("stripe")
        self.api_key = ""
        self.checkout = _FakeCheckout()
        self.Account = _FakeAccount
        self.Webhook = _FakeWebhook


def _install_fake_stripe() -> None:
    """Install the fake stripe module under several names.

    The real package exposes both ``stripe`` and ``stripe.checkout`` /
    ``stripe.Account`` etc.; we mirror the names the wrapper imports.
    """
    fake = _FakeStripeModule()
    sys.modules["stripe"] = fake
    # Submodule namespaces — the wrapper imports nothing from them
    # directly, but a future contributor might; pre-stub for safety.
    sys.modules.setdefault("stripe.checkout", types.ModuleType("stripe.checkout"))
    sys.modules.setdefault("stripe.checkout.sessions", types.ModuleType("stripe.checkout.sessions"))


# ---------------------------------------------------------------------------
# Test env management — STRIPE_TEST_KEY must be set for stripe_client to import
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _stripe_test_key(monkeypatch):
    """Set a fresh test key before every test; clean up after."""
    monkeypatch.setenv("STRIPE_TEST_KEY", "sk_test_fake0123456789abcdef")
    yield
    # ``monkeypatch`` restores the original env on test teardown.


@pytest.fixture
def installed_stripe(monkeypatch):
    """Install the fake stripe SDK into sys.modules."""
    _install_fake_stripe()
    yield
    for name in ("stripe", "stripe.checkout", "stripe.checkout.sessions"):
        sys.modules.pop(name, None)


# ---------------------------------------------------------------------------
# 1. StripeTestClient tests
# ---------------------------------------------------------------------------


def test_stripe_client_imports_with_test_key():
    """``billing.stripe_client`` imports cleanly when STRIPE_TEST_KEY is set."""
    from publishing_epub_tts.billing.stripe_client import (
        STRIPE_TEST_MODE,
        StripeTestClient,
        StripeTestModeError,
    )
    assert STRIPE_TEST_MODE is True
    assert StripeTestClient is not None
    assert StripeTestModeError is not None


def test_stripe_client_refuses_when_key_missing(monkeypatch):
    """Stripping STRIPE_TEST_KEY at module-import time raises StripeTestModeError."""
    monkeypatch.delenv("STRIPE_TEST_KEY", raising=False)
    # Re-import path: remove the cached module so the validator runs again.
    sys.modules.pop("publishing_epub_tts.billing.stripe_client", None)
    with pytest.raises(Exception) as exc_info:
        import publishing_epub_tts.billing.stripe_client as sc  # noqa: F401
    # The error is either the explicit StripeTestModeError or the
    # ``_validate_test_key`` RuntimeError raised from import.
    assert "STRIPE_TEST_KEY" in str(exc_info.value) or "test key" in str(exc_info.value).lower()


def test_stripe_client_refuses_live_key(monkeypatch):
    """A ``sk_live_`` key must be rejected even when STRIPE_TEST_MODE is True."""
    monkeypatch.setenv("STRIPE_TEST_KEY", "sk_live_OHNO00000000000000000")
    sys.modules.pop("publishing_epub_tts.billing.stripe_client", None)
    with pytest.raises(Exception) as exc_info:
        import publishing_epub_tts.billing.stripe_client as sc  # noqa: F401
    assert "sk_test_" in str(exc_info.value) or "live key" in str(exc_info.value).lower()


def test_stripe_client_create_checkout_uses_test_mode(installed_stripe):
    """create_checkout_session returns the fake session without hitting the network."""
    from publishing_epub_tts.billing.stripe_client import StripeTestClient

    client = StripeTestClient()
    session = client.create_checkout_session(
        voice_id="alice",
        tenant_id="acme",
        unit_amount_cents=1999,
        currency="usd",
        quantity=1,
        connect_account_id="acct_test_owner",
    )
    assert session["id"] == "cs_test_fake"
    assert session["url"].startswith("https://checkout.stripe.test/")


def test_stripe_client_guard_raises_when_mode_flipped(installed_stripe):
    """Flipping STRIPE_TEST_MODE to False blocks every public method."""
    from publishing_epub_tts.billing import stripe_client as sc
    from publishing_epub_tts.billing.stripe_client import StripeTestClient, StripeTestModeError

    client = StripeTestClient()
    original = sc.STRIPE_TEST_MODE
    sc.STRIPE_TEST_MODE = False
    try:
        with pytest.raises(StripeTestModeError):
            client.create_checkout_session(
                voice_id="alice",
                tenant_id="acme",
                unit_amount_cents=100,
            )
    finally:
        sc.STRIPE_TEST_MODE = original


def test_stripe_client_connect_account_and_webhook(installed_stripe):
    """Smoke-test the remaining public methods."""
    from publishing_epub_tts.billing.stripe_client import StripeTestClient

    client = StripeTestClient()
    account = client.create_connect_account(
        owner_tenant_id="acme",
        owner_email="acme@example.test",
    )
    assert account["id"] == "acct_test_fake"

    event = client.verify_webhook_signature(
        payload=b'{"type":"checkout.session.completed"}',
        sig_header="t=123,v1=abc",
        webhook_secret="whsec_test_fake",
    )
    assert event["id"] == "evt_test_fake"


# ---------------------------------------------------------------------------
# 2. VoicePricing tests
# ---------------------------------------------------------------------------


def test_pricing_round_trip_in_memory():
    """VoicePricing stores and retrieves the same data via the in-memory store."""
    from publishing_epub_tts.billing.pricing import (
        PricingAdmin,
        VoicePricing,
        VoicePricingStore,
    )

    store = VoicePricingStore.in_memory()
    admin = PricingAdmin(store=store, audit_fn=None)
    admin.set_pricing(
        voice_id="alice",
        owner_tenant_id="acme",
        unit_amount_cents=1999,
        currency="USD",
        platform_fee_pct=15.0,
        actor_id="tester",
    )
    got = store.get("alice")
    assert got is not None
    assert got.unit_amount_cents == 1999
    assert got.platform_fee_pct == 15.0
    assert got.updated_by == "tester"


def test_pricing_rejects_bad_currency():
    """VoicePricing rejects a non-ISO currency code at the validator level."""
    from pydantic import ValidationError

    from publishing_epub_tts.billing.pricing import VoicePricing

    with pytest.raises(ValidationError):
        VoicePricing(
            voice_id="alice",
            owner_tenant_id="acme",
            unit_amount_cents=100,
            currency="us",  # too short
        )


def test_pricing_rejects_negative_price():
    """VoicePricing rejects negative prices (validator catches them)."""
    from pydantic import ValidationError

    from publishing_epub_tts.billing.pricing import VoicePricing

    with pytest.raises(ValidationError):
        VoicePricing(
            voice_id="alice",
            owner_tenant_id="acme",
            unit_amount_cents=-1,
        )


def test_pricing_admin_emits_audit_event():
    """Every admin upsert emits an audit event when an audit_fn is provided."""
    from publishing_epub_tts.billing.pricing import PricingAdmin, VoicePricingStore

    captured: list[dict] = []

    def _audit(event: dict) -> None:
        captured.append(event)

    store = VoicePricingStore.in_memory()
    admin = PricingAdmin(store=store, audit_fn=_audit)
    admin.set_pricing(
        voice_id="bob",
        owner_tenant_id="acme",
        unit_amount_cents=500,
        actor_id="tester",
    )
    admin.delete_pricing(voice_id="bob", actor_id="tester")
    actions = [e["action"] for e in captured]
    assert "BILLING_PRICING_UPSERT" in actions
    assert "BILLING_PRICING_DELETE" in actions


# ---------------------------------------------------------------------------
# 3. Invoice tests
# ---------------------------------------------------------------------------


def test_invoice_renders_to_valid_pdf_bytes():
    """InvoiceGenerator.render returns bytes starting with the PDF magic bytes."""
    from publishing_epub_tts.billing.invoice import (
        InvoiceLineItem,
        InvoiceGenerator,
        MonthlyInvoice,
    )

    invoice = MonthlyInvoice(
        tenant_id="acme",
        month="2026-07",
        currency="USD",
        line_items=[
            InvoiceLineItem(
                description="voice:alice",
                voice_id="alice",
                quantity=2,
                unit_amount_cents=1999,
            ),
            InvoiceLineItem(
                description="voice:bob",
                voice_id="bob",
                quantity=1,
                unit_amount_cents=499,
            ),
        ],
    )
    pdf_bytes = InvoiceGenerator().render(invoice)
    assert isinstance(pdf_bytes, bytes)
    assert len(pdf_bytes) > 100
    # PDF files start with the literal ``%PDF-``.
    assert pdf_bytes[:5] == b"%PDF-"


def test_invoice_rejects_bad_month_format():
    """MonthlyInvoice validates the month tag with a regex."""
    from publishing_epub_tts.billing.invoice import MonthlyInvoice

    with pytest.raises(ValueError):
        MonthlyInvoice(
            tenant_id="acme",
            month="2026-7",  # not zero-padded
            currency="USD",
        )


def test_invoice_totals_match_line_items():
    """subtotal_cents == sum(qty * unit_amount_cents) across line items."""
    from publishing_epub_tts.billing.invoice import (
        InvoiceLineItem,
        MonthlyInvoice,
        build_invoice_from_pricing,
    )

    invoice = build_invoice_from_pricing(
        tenant_id="acme",
        month="2026-07",
        currency="USD",
        purchases=[
            ("alice", 3, 1000),
            ("bob", 2, 2500),
        ],
    )
    assert invoice.subtotal_cents == 3 * 1000 + 2 * 2500
    assert invoice.total_cents == invoice.subtotal_cents
    # PDF still renders even when the totals are zero.
    from publishing_epub_tts.billing.invoice import InvoiceGenerator
    pdf_bytes = InvoiceGenerator().render(invoice)
    assert pdf_bytes[:5] == b"%PDF-"


# ---------------------------------------------------------------------------
# 4. Top-level package import test
# ---------------------------------------------------------------------------


def test_billing_package_exports():
    """``from publishing_epub_tts.billing import ...`` exposes the public surface."""
    from publishing_epub_tts import billing as pkg

    for name in (
        "STRIPE_TEST_MODE",
        "StripeTestClient",
        "StripeTestModeError",
        "VoicePricing",
        "VoicePricingStore",
        "PricingAdmin",
        "InvoiceLineItem",
        "MonthlyInvoice",
        "InvoiceGenerator",
        "build_invoice_from_pricing",
        "render_to_bytes",
    ):
        assert hasattr(pkg, name), f"billing package missing {name!r}"