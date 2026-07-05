"""Voice marketplace monetization (V2.8 task 1 — Stripe TEST MODE).

This subpackage wires three concerns:

* :mod:`billing.stripe_client` — Stripe SDK wrapper.  The module
  refuses to import / instantiate when ``STRIPE_TEST_KEY`` is missing
  OR when ``STRIPE_TEST_MODE`` is ``False``.  Every public method
  asserts the test-mode flag as a runtime guard, so a misconfigured
  deployment cannot silently hit the live Stripe API.
* :mod:`billing.pricing`     — per-voice pricing data class +
  admin CRUD (in-memory store; tests use this directly).
* :mod:`billing.invoice`     — monthly PDF invoice generation via
  :mod:`fpdf2`.  No network calls; everything is computed locally.

The three modules are deliberately independent so a Stripe outage
cannot block invoice generation, and so the invoice module can run in
any environment without a Stripe key.
"""
from __future__ import annotations

from .invoice import (
    InvoiceGenerator,
    InvoiceLineItem,
    MonthlyInvoice,
    build_invoice_from_pricing,
    render_to_bytes,
)
from .pricing import (
    PricingAdmin,
    VoicePricing,
    VoicePricingStore,
)
from .stripe_client import (
    STRIPE_TEST_MODE,
    StripeTestClient,
    StripeTestModeError,
)

__all__ = [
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
]