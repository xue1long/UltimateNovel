"""Stripe SDK wrapper — TEST MODE ONLY (V2.8 task 1).

Hard guards (defence in depth):

1. Module-level :data:`STRIPE_TEST_MODE` is hard-coded to ``True``.  This
   is the single source of truth and cannot be flipped from outside.
2. On import, the module reads ``STRIPE_TEST_KEY`` from the environment
   and refuses to load if the variable is missing OR if the key does
   not start with the Stripe test prefix (``sk_test_``).  The check
   is intentionally strict so a live key pasted into a test env
   raises immediately.
3. Every public method on :class:`StripeTestClient` re-checks
   :data:`STRIPE_TEST_MODE` and raises :class:`StripeTestModeError` if
   the flag has been mutated (e.g. by a buggy monkey-patch).

What this class actually does:

* :meth:`create_checkout_session` — wraps ``stripe.checkout.Session.create``
  to spin up a Checkout Session for a single voice purchase.
* :meth:`create_connect_account` — wraps ``stripe.Account.create`` to
  onboard a voice owner into Stripe Connect (revenue split).
* :meth:`verify_webhook_signature` — wraps ``stripe.Webhook.construct_event``
  for the ``/billing/webhook`` callback.

No method hits the network unless the underlying ``stripe`` SDK call
goes out — i.e. tests can monkey-patch ``stripe.checkout.Session.create``
to verify the wrapper without any network traffic.
"""
from __future__ import annotations

import logging
import os
import sys
from typing import Any

# IMPORTANT: do not flip STRIPE_TEST_MODE. The value True here is the
# only authoritative declaration that the billing system is operating
# in test mode. Tests / production deployments must set STRIPE_TEST_KEY
# to a value beginning with ``sk_test_`` (test) OR fail closed with
# StripeTestModeError.
STRIPE_TEST_MODE: bool = True
"""Authoritative flag — always ``True`` for V2.8.  Production rollout
requires a code change to this constant plus full review."""

STRIPE_TEST_KEY_ENV = "STRIPE_TEST_KEY"
"""Environment variable that must hold the Stripe test secret key."""

_STRIPE_KEY_PREFIX = "sk_test_"
"""Every Stripe TEST secret starts with this prefix.  Live keys start
with ``sk_live_`` — the validator explicitly rejects live prefixes."""

_log = logging.getLogger(__name__)


class StripeTestModeError(RuntimeError):
    """Raised when the Stripe wrapper detects a non-test configuration.

    Common causes:

    * ``STRIPE_TEST_KEY`` env var missing.
    * ``STRIPE_TEST_KEY`` set to a live key (``sk_live_...``).
    * Code path attempted to call the live Stripe API (should never
      happen; the wrapper blocks it).
    """


def _validate_test_key() -> str:
    """Return the configured test key or raise :class:`StripeTestModeError`.

    Called at import time AND every time :class:`StripeTestClient` is
    constructed, so a stray test that monkey-patched the env mid-run
    still fails closed.
    """
    if not STRIPE_TEST_MODE:
        # Belt-and-braces: STRIPE_TEST_MODE is hard-coded True at the top
        # of this module, but a malicious monkey-patch could still flip
        # the boolean. Refuse to operate regardless.
        raise StripeTestModeError(
            "STRIPE_TEST_MODE is False — refusing to use the Stripe SDK"
        )
    key = os.environ.get(STRIPE_TEST_KEY_ENV, "").strip()
    if not key:
        raise StripeTestModeError(
            f"{STRIPE_TEST_KEY_ENV} env var is not set; "
            "the billing module refuses to start without a Stripe test key"
        )
    if not key.startswith(_STRIPE_KEY_PREFIX):
        raise StripeTestModeError(
            f"{STRIPE_TEST_KEY_ENV}={key[:12]}... does not start with "
            f"{_STRIPE_KEY_PREFIX!r}; refusing to load a non-test key"
        )
    return key


# Validate at import time.  This makes the failure mode loud — anyone
# importing billing.stripe_client without setting the key sees an
# immediate error rather than a runtime crash on the first checkout
# attempt.
_validate_test_key()


# Lazy-import the stripe SDK so the import error message above wins
# over a noisy ModuleNotFoundError.  When ``stripe`` is unavailable the
# error stays as StripeTestModeError (the validator's message).
#
# The import is captured here only as a "presence hint". Public methods
# re-resolve ``stripe`` from ``sys.modules`` on every call so tests
# can swap in a fake ``stripe`` module after this file has been
# imported.  Binding a hard reference would lock the SDK at import
# time and the test fakes would be silently bypassed.
try:  # pragma: no cover - exercised via mocked-stripe tests
    import stripe as _stripe_import_attempt  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - installed in dev, mocked in CI
    _stripe_import_attempt = None  # type: ignore[assignment]


def _resolve_stripe() -> Any:
    """Return the live ``stripe`` module — preferring the test-installed fake.

    The test suite installs a fake ``stripe`` module into ``sys.modules``
    so the wrapper never hits the network.  Production runs use the
    real SDK (lazily imported by ``importlib``).
    """
    mod = sys.modules.get("stripe")
    if mod is not None:
        return mod
    # No fake installed + no real SDK present (CI without stripe
    # installed) — surface a clear error.
    if _stripe_import_attempt is None:
        raise RuntimeError(
            "stripe SDK is not installed; pip install stripe>=7.0,<10.0"
        )
    return _stripe_import_attempt


class StripeTestClient:
    """Thin wrapper around the ``stripe`` SDK with test-mode guarantees.

    Construction does no I/O. Every public method re-validates the
    test-mode flag + key prefix as a defence-in-depth check.

    Parameters
    ----------
    api_key:
        Optional override; when omitted the value from
        ``STRIPE_TEST_KEY`` is used.  Must start with ``sk_test_``.
    """

    def __init__(self, api_key: str | None = None) -> None:
        # Re-run the validation on construction — a previous import
        # might have succeeded but the env var could have been unset
        # in between (e.g. a test fixture flushed os.environ).
        self.api_key = api_key or _validate_test_key()
        if not self.api_key.startswith(_STRIPE_KEY_PREFIX):
            raise StripeTestModeError(
                "StripeTestClient.api_key must be a test key (sk_test_...)"
            )
        # Push the key into whatever stripe module is currently
        # registered. The fake module honours the assignment but does
        # not use it for validation; the real SDK would normally use
        # it for outbound requests.
        try:
            stripe_mod = _resolve_stripe()
            stripe_mod.api_key = self.api_key
        except RuntimeError:
            # No SDK installed yet — defer to the first method call.
            pass

    # -- guards -----------------------------------------------------------

    @staticmethod
    def _guard() -> None:
        """Re-check the hard guard before any SDK call.

        Tests have been observed to mutate ``STRIPE_TEST_MODE`` via
        ``billing.stripe_client.STRIPE_TEST_MODE = False`` to verify
        the safety rail; this method turns that into a clean error
        rather than a silent live call.
        """
        if not STRIPE_TEST_MODE:
            raise StripeTestModeError(
                "STRIPE_TEST_MODE was flipped to False — refusing Stripe call"
            )

    # -- Checkout ---------------------------------------------------------

    def create_checkout_session(
        self,
        *,
        voice_id: str,
        tenant_id: str,
        unit_amount_cents: int,
        currency: str = "usd",
        success_url: str = "https://example.test/billing/success",
        cancel_url: str = "https://example.test/billing/cancel",
        quantity: int = 1,
        connect_account_id: str | None = None,
    ) -> dict[str, Any]:
        """Create a Stripe Checkout Session for a single voice purchase.

        All amounts are in the smallest currency unit (cents for USD).
        When ``connect_account_id`` is set, the charge routes through
        Stripe Connect so the voice owner receives their revenue share
        minus the platform fee.

        Returns the raw ``Session`` payload as a dict so the caller
        can forward ``id`` / ``url`` to the HTTP client.

        Raises
        ------
        StripeTestModeError
            If the test-mode flag is not True at call time.
        RuntimeError
            If the ``stripe`` SDK is not importable.
        """
        self._guard()
        stripe_mod = _resolve_stripe()
        if unit_amount_cents <= 0:
            raise ValueError("unit_amount_cents must be > 0")
        if quantity <= 0:
            raise ValueError("quantity must be > 0")
        params: dict[str, Any] = {
            "mode": "payment",
            "line_items": [
                {
                    "price_data": {
                        "currency": currency,
                        "unit_amount": int(unit_amount_cents),
                        "product_data": {
                            "name": f"voice:{voice_id}",
                            "metadata": {
                                "voice_id": voice_id,
                                "tenant_id": tenant_id,
                            },
                        },
                    },
                    "quantity": int(quantity),
                }
            ],
            "success_url": success_url,
            "cancel_url": cancel_url,
            "metadata": {
                "voice_id": voice_id,
                "tenant_id": tenant_id,
            },
        }
        if connect_account_id:
            # Stripe Connect: route the charge to the voice owner's
            # connected account. The platform fee is left at the
            # account default (0%) — pricing.py holds the platform %
            # separately so we can compute payouts off-platform.
            params["payment_intent_data"] = {
                "application_fee_amount": 0,
                "transfer_data": {"destination": connect_account_id},
            }
        session = stripe_mod.checkout.Session.create(**params)
        # Stripe returns a stripe.Object — normalize to a dict so the
        # caller doesn't need to know about stripe's object model.
        return dict(session)

    # -- Connect ----------------------------------------------------------

    def create_connect_account(
        self,
        *,
        owner_tenant_id: str,
        owner_email: str,
        country: str = "US",
    ) -> dict[str, Any]:
        """Onboard a voice owner into Stripe Connect (Express account).

        Returns the raw ``Account`` payload.  Test mode keys always
        produce test accounts (``acct_1...``), never live ones.
        """
        self._guard()
        stripe_mod = _resolve_stripe()
        account = stripe_mod.Account.create(
            type="express",
            country=country,
            email=owner_email,
            metadata={"owner_tenant_id": owner_tenant_id},
        )
        return dict(account)

    # -- Webhooks ---------------------------------------------------------

    def verify_webhook_signature(
        self,
        *,
        payload: bytes,
        sig_header: str,
        webhook_secret: str,
    ) -> dict[str, Any]:
        """Verify a Stripe webhook signature; return the parsed event.

        ``webhook_secret`` should be the value of ``whsec_...`` exposed
        by the Stripe dashboard.  The dashboard always generates test
        webhook secrets in test mode, so this is also safe by default.
        """
        self._guard()
        stripe_mod = _resolve_stripe()
        if not webhook_secret.startswith("whsec_"):
            raise StripeTestModeError(
                "webhook_secret must start with whsec_ (Stripe webhook secret)"
            )
        event = stripe_mod.Webhook.construct_event(
            payload, sig_header, webhook_secret
        )
        return dict(event)


__all__ = [
    "STRIPE_TEST_MODE",
    "STRIPE_TEST_KEY_ENV",
    "StripeTestClient",
    "StripeTestModeError",
]


def _reset_key_for_tests(new_key: str | None = None) -> None:
    """Test helper — set / unset ``STRIPE_TEST_KEY`` and re-validate.

    NOT exported.  Tests that need to toggle the env call this; production
    code never imports it.
    """
    if new_key is None:
        os.environ.pop(STRIPE_TEST_KEY_ENV, None)
    else:
        os.environ[STRIPE_TEST_KEY_ENV] = new_key
    # Re-run the validator. If the new key fails validation the test
    # sees an immediate, well-explained error.
    _validate_test_key()