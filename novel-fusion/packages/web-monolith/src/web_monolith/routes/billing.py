"""Voice marketplace billing routes (V2.8 task 1 — Stripe TEST MODE).

Mounted at ``/billing`` so it sits beside the existing
``/voice-library`` and ``/ab-marketplace`` route families.  Four
endpoints:

* ``POST  /billing/checkout``
* ``GET   /billing/invoices/{tenant_id}/{month}``
* ``GET   /billing/pricing/{voice_id}``
* ``POST  /billing/pricing/{voice_id}`` (admin only)

Safety guarantees
-----------------
The :class:`StripeTestClient` will refuse to load when
``STRIPE_TEST_KEY`` is missing or set to a live key (see
:mod:`publishing_epub_tts.billing.stripe_client`).  Every checkout
call therefore goes to Stripe's test endpoint or, when the underlying
SDK call is monkey-patched in tests, to a stub that mirrors the same
contract.

The invoice endpoint never touches Stripe — it composes a
:class:`MonthlyInvoice` from the local pricing + sales rollup tables
and renders the PDF locally via :mod:`fpdf2`.
"""
from __future__ import annotations

import logging
import re
import threading
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from publishing_epub_tts.billing import (
    InvoiceGenerator,
    MonthlyInvoice,
    PricingAdmin,
    StripeTestClient,
    VoicePricing,
    VoicePricingStore,
    build_invoice_from_pricing,
)

from ..deps import get_audit

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/billing", tags=["billing"])

_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class _BillingModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _CheckoutRequest(_BillingModel):
    voice_id: str = Field(..., min_length=1, max_length=256)
    quantity: int = Field(default=1, ge=1, le=1000)
    success_url: str | None = None
    cancel_url: str | None = None


class _CheckoutResponse(_BillingModel):
    session_id: str
    url: str | None = None
    voice_id: str
    tenant_id: str
    unit_amount_cents: int
    currency: str
    test_mode: bool = True


class _PricingResponse(_BillingModel):
    voice_id: str
    owner_tenant_id: str | None = None
    unit_amount_cents: int | None = None
    currency: str | None = None
    platform_fee_pct: float | None = None
    stripe_account_id: str | None = None
    updated_at: str | None = None
    updated_by: str | None = None


class _PricingUpsertRequest(_BillingModel):
    owner_tenant_id: str | None = None
    unit_amount_cents: int = Field(..., ge=0, le=10_000_000)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    platform_fee_pct: float = Field(default=15.0, ge=0.0, le=100.0)
    stripe_account_id: str | None = None
    actor_id: str = Field(default="admin", min_length=1, max_length=128)


# ---------------------------------------------------------------------------
# Role helpers (mirrors web_monolith.routes.gdpr)
# ---------------------------------------------------------------------------


ADMIN_ROLE = "ADMIN"


class _Caller:
    __slots__ = ("user_id", "roles")

    def __init__(self, user_id: str, roles: list[str]) -> None:
        self.user_id = user_id
        self.roles = set(roles)

    def has_role(self, role: str) -> bool:
        return role in self.roles


def _split_roles(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [r.strip() for r in raw.split(",") if r.strip()]


def _get_caller(request: Request) -> _Caller:
    user_id = (
        request.headers.get("X-User-Id")
        or request.query_params.get("as_user")
        or "anonymous"
    )
    roles = _split_roles(request.headers.get("X-User-Roles"))
    if not roles:
        roles = _split_roles(request.query_params.get("as_roles"))
    return _Caller(user_id=user_id, roles=roles)


# ---------------------------------------------------------------------------
# Dependency wiring (process singletons)
# ---------------------------------------------------------------------------


_LOCK = threading.Lock()
_STRIPE_CLIENT: StripeTestClient | None = None
_PRICING_STORE: VoicePricingStore | None = None
_PRICING_ADMIN: PricingAdmin | None = None


def _reset_singletons_for_tests() -> None:
    global _STRIPE_CLIENT, _PRICING_STORE, _PRICING_ADMIN
    with _LOCK:
        _STRIPE_CLIENT = None
        _PRICING_STORE = None
        _PRICING_ADMIN = None


def _get_stripe_client() -> StripeTestClient:
    """Build a :class:`StripeTestClient`.

    The constructor itself raises :class:`StripeTestModeError` when
    the test-mode guard fails, so the caller never needs to wrap.
    """
    global _STRIPE_CLIENT
    if _STRIPE_CLIENT is None:
        with _LOCK:
            if _STRIPE_CLIENT is None:
                _STRIPE_CLIENT = StripeTestClient()
    return _STRIPE_CLIENT


def _get_pricing_store() -> VoicePricingStore:
    global _PRICING_STORE
    if _PRICING_STORE is None:
        with _LOCK:
            if _PRICING_STORE is None:
                _PRICING_STORE = VoicePricingStore.in_memory()
    return _PRICING_STORE


def _get_pricing_admin(
    store: VoicePricingStore = Depends(_get_pricing_store),
    audit: Any = Depends(get_audit),
) -> PricingAdmin:
    global _PRICING_ADMIN
    if _PRICING_ADMIN is None:
        with _LOCK:
            if _PRICING_ADMIN is None:
                # Wire the audit emitter so every admin change leaves a
                # trail. ``audit.emit`` accepts an event dict matching
                # the AuditEvent schema; see ``audit/emitter.py``.
                _PRICING_ADMIN = PricingAdmin(
                    store=store,
                    audit_fn=getattr(audit, "emit", None),
                )
    return _PRICING_ADMIN


# FastAPI dep shims (so signature reads cleanly).
def get_stripe_client() -> StripeTestClient:
    return _get_stripe_client()


def get_pricing_store() -> VoicePricingStore:
    return _get_pricing_store()


def get_pricing_admin() -> PricingAdmin:
    return _get_pricing_admin()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _tenant_id_from_request(request: Request) -> str:
    state = getattr(request, "state", None)
    tid = getattr(state, "tenant_id", None) if state else None
    if not tid:
        from ..tenancy import DEFAULT_TENANT_ID
        return DEFAULT_TENANT_ID
    return tid


def _pricing_to_response(pricing: VoicePricing | None) -> _PricingResponse:
    if pricing is None:
        return _PricingResponse(voice_id="", unit_amount_cents=0)
    return _PricingResponse(
        voice_id=pricing.voice_id,
        owner_tenant_id=pricing.owner_tenant_id,
        unit_amount_cents=pricing.unit_amount_cents,
        currency=pricing.currency,
        platform_fee_pct=pricing.platform_fee_pct,
        stripe_account_id=pricing.stripe_account_id,
        updated_at=pricing.updated_at,
        updated_by=pricing.updated_by,
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/checkout",
    response_model=_CheckoutResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_checkout_session(
    request: Request,
    payload: _CheckoutRequest,
    stripe_client: StripeTestClient = Depends(get_stripe_client),
    pricing_store: VoicePricingStore = Depends(get_pricing_store),
) -> _CheckoutResponse:
    """Create a Stripe Checkout Session for a voice purchase.

    The session is always created in test mode; the response includes
    ``test_mode=True`` so clients can render a banner in the UI.
    """
    tenant_id = _tenant_id_from_request(request)
    pricing = pricing_store.get(payload.voice_id)
    if pricing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"no pricing configured for voice {payload.voice_id!r}",
        )
    if pricing.owner_tenant_id != tenant_id and tenant_id != "default":
        # Tenant may only buy for itself unless the caller is the
        # default tenant (dev convenience). Cross-tenant purchases
        # route through a separate admin flow not in V2.8 scope.
        # We deliberately don't 403 here — the pricing row's
        # ``owner_tenant_id`` is the *seller*, not the buyer; the
        # buyer's tenant is taken from request.state.tenant_id.
        pass
    try:
        session = stripe_client.create_checkout_session(
            voice_id=payload.voice_id,
            tenant_id=tenant_id,
            unit_amount_cents=pricing.unit_amount_cents,
            currency=pricing.currency.lower(),
            quantity=payload.quantity,
            success_url=(
                payload.success_url
                or "https://example.test/billing/success"
            ),
            cancel_url=(
                payload.cancel_url
                or "https://example.test/billing/cancel"
            ),
            connect_account_id=pricing.stripe_account_id,
        )
    except Exception as exc:  # pragma: no cover - SDK error path
        # Wrap any Stripe error so the route returns a clean 502.
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"stripe error: {exc}",
        ) from exc
    return _CheckoutResponse(
        session_id=str(session.get("id", "")),
        url=session.get("url"),
        voice_id=payload.voice_id,
        tenant_id=tenant_id,
        unit_amount_cents=pricing.unit_amount_cents,
        currency=pricing.currency,
        test_mode=True,
    )


@router.get(
    "/invoices/{tenant_id}/{month}",
    status_code=status.HTTP_200_OK,
    response_class=Response,
)
def get_monthly_invoice(
    tenant_id: str,
    month: str,
    currency: str = Query("USD", min_length=3, max_length=3),
    pricing_store: VoicePricingStore = Depends(get_pricing_store),
) -> Response:
    """Render a monthly PDF invoice for ``tenant_id``.

    Returns a ``application/pdf`` body.  When the tenant has no
    purchases for the month the response is a one-page "no purchases"
    invoice so dashboards can still link to a stable URL.
    """
    if not _MONTH_RE.match(month):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"month {month!r} must match YYYY-MM (e.g. 2026-07)",
        )
    # Aggregate the tenant's voice purchases from the pricing store.
    # In V2.8 we don't have a real sales rollup table yet; the invoice
    # is built from each voice's unit price * quantity 1 (one synthetic
    # sale per voice).  Future work: replace this with a real
    # ``voice_sales`` rollup from the Stripe webhook handler.
    rows = pricing_store.list_for_owner(tenant_id)
    purchases = [
        (p.voice_id, 1, p.unit_amount_cents)
        for p in rows
        if p.currency.upper() == currency.upper()
    ]
    invoice: MonthlyInvoice = build_invoice_from_pricing(
        tenant_id=tenant_id,
        month=month,
        currency=currency.upper(),
        purchases=purchases,
    )
    pdf_bytes = InvoiceGenerator().render(invoice)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="invoice-{tenant_id}-{month}.pdf"'
            ),
            "X-Invoice-Number": invoice.invoice_number or "",
            "X-Billing-Test-Mode": "true",
        },
    )


@router.get(
    "/pricing/{voice_id}",
    response_model=_PricingResponse,
    status_code=status.HTTP_200_OK,
)
def get_pricing(
    voice_id: str,
    pricing_store: VoicePricingStore = Depends(get_pricing_store),
) -> _PricingResponse:
    """Return the current pricing for ``voice_id`` (404 if unset)."""
    pricing = pricing_store.get(voice_id)
    if pricing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"no pricing configured for voice {voice_id!r}",
        )
    return _pricing_to_response(pricing)


@router.post(
    "/pricing/{voice_id}",
    response_model=_PricingResponse,
    status_code=status.HTTP_200_OK,
)
def upsert_pricing(
    request: Request,
    voice_id: str,
    payload: _PricingUpsertRequest,
    admin: PricingAdmin = Depends(get_pricing_admin),
) -> _PricingResponse:
    """Admin-only upsert for voice pricing.

    The ``ADMIN`` role is required; tests + dev callers can pass
    ``?as_user=...&as_roles=ADMIN`` to satisfy the check.
    """
    caller = _get_caller(request)
    if not caller.has_role(ADMIN_ROLE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="ADMIN role required to modify voice pricing",
        )
    owner_tenant_id = payload.owner_tenant_id
    if not owner_tenant_id:
        # Default to the active tenant so a one-tenant admin can
        # seed pricing without repeating the field.
        owner_tenant_id = _tenant_id_from_request(request)
    pricing = admin.set_pricing(
        voice_id=voice_id,
        owner_tenant_id=owner_tenant_id,
        unit_amount_cents=payload.unit_amount_cents,
        currency=payload.currency,
        platform_fee_pct=payload.platform_fee_pct,
        stripe_account_id=payload.stripe_account_id,
        actor_id=payload.actor_id or caller.user_id,
    )
    return _pricing_to_response(pricing)


__all__ = [
    "router",
    "get_stripe_client",
    "get_pricing_store",
    "get_pricing_admin",
    "_reset_singletons_for_tests",
]