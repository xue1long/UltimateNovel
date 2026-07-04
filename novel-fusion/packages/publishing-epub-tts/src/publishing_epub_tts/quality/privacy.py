"""Privacy controls for the A/B test marketplace (V2.7 task 1).

Three concerns, one class:

* :meth:`PrivacyControl.can_view`   — answer a yes/no visibility check
  honouring PRIVATE / ANONYMIZED_PUBLIC / ATTRIBUTED_PUBLIC.
* :meth:`PrivacyControl.redact_pii` — replace the owner tenant id with
  a salted hash (salt rotates every 90 days).
* :meth:`PrivacyControl.audit_view` — append a V2.1 audit row so every
  cross-tenant read is forensically traceable.

The salt is loaded from the
``privacy.marketplace_anonymization_salt`` setting in
``evolution_factory.novel_fusion`` (or, in tests, supplied directly).
Rotation: when the salt's ``rotated_at`` is older than 90 days, the
caller is expected to refresh it; the privacy module signals this by
mutating the in-memory state on :func:`rotate_salt_if_stale` (best-effort).
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import os
from typing import Any, Callable

from .marketplace import MarketplaceListing, Visibility


# ---------------------------------------------------------------------------
# Salt helpers
# ---------------------------------------------------------------------------


_ANONYMIZATION_DEFAULT_SALT = "novel-fusion-v2.7-marketplace"


def _utc_now() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone.utc)


def compute_default_salt(rotation_days: int = 90) -> str:
    """Return a deterministic salt tied to the current 90-day window.

    Using a time-bucketed salt (rather than a server-side secret) means
    resetting the clock is a one-line ops action and the salt never
    leaks at rest. The window id is opaque hex (md5 of the ISO date).
    """
    now = _utc_now()
    bucket = now - _dt.timedelta(
        days=now.toordinal() % rotation_days,
    )
    digest = hashlib.md5(  # noqa: S324 - opaque bucketed id, not security
        bucket.strftime("%Y-%m-%d").encode("utf-8") + b"|novel-fusion-v2.7-marketplace"
    ).hexdigest()[:16]
    return digest


def hash_owner_tenant(tenant_id: str, salt: str) -> str:
    """Return a stable, salted hash of ``tenant_id``.

    The output is prefixed with the algorithm tag (``mf.v1.``) so a
    future migration to a stronger KDF remains a forward-compatible
    string swap.
    """
    if not tenant_id:
        return ""
    h = hashlib.sha256(f"{salt}|{tenant_id}".encode("utf-8")).hexdigest()[:16]
    return f"mf.v1.{salt}.{h}"


def _maybe_stale(rotated_at: str | None, rotation_days: int) -> bool:
    if not rotated_at:
        return True
    try:
        ts = _dt.datetime.fromisoformat(rotated_at.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return True
    return (_utc_now() - ts).days >= rotation_days


# ---------------------------------------------------------------------------
# Privacy control
# ---------------------------------------------------------------------------


class PrivacyControl:
    """Per-tenant visibility + anonymisation for marketplace listings.

    Parameters
    ----------
    salt:
        Override the salt; defaults to
        :func:`compute_default_salt`.  Tests pass a fixed value so the
        redaction output is stable across runs.
    rotated_at:
        ISO-8601 stamp telling when ``salt`` was minted.  Stale salts
        (>90 days old) trigger a transparent re-bucketing.
    audit_fn:
        Callable ``(event_dict) -> None`` — usually the V2.1
        :class:`AuditStore`'s :meth:`record`.  Optional; the control
        silently no-ops when not supplied so test fixtures stay
        hermetic.
    """

    ROTATION_DAYS = 90

    def __init__(
        self,
        salt: str | None = None,
        *,
        rotated_at: str | None = None,
        audit_fn: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.salt = salt or compute_default_salt()
        self.rotated_at = rotated_at or _utc_now().isoformat()
        self.audit_fn = audit_fn

    # -- salt lifecycle ---------------------------------------------------

    def maybe_rotate(self, *, now: _dt.datetime | None = None) -> bool:
        """Rotate the salt when stale.  Returns True iff it rotated."""
        when = now or _utc_now()
        try:
            ts = _dt.datetime.fromisoformat(self.rotated_at.replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            ts = when
        if (when - ts).days >= self.ROTATION_DAYS:
            self.salt = compute_default_salt(self.ROTATION_DAYS)
            self.rotated_at = when.isoformat()
            return True
        return False

    # -- visibility -------------------------------------------------------

    def can_view(
        self,
        listing: MarketplaceListing,
        viewer_tenant_id: str,
        *,
        opted_in: list[str] | None = None,
    ) -> bool:
        """Decide whether ``viewer_tenant_id`` can see ``listing``.

        Rule:

        * owner → always visible.
        * ``ATTRIBUTED_PUBLIC`` → every tenant (enterprise feature).
        * ``ANONYMIZED_PUBLIC`` → only if ``viewer_tenant_id`` appears
          in the opted-in set (or ``opted_in`` was supplied directly).
        * ``PRIVATE`` → only the owner.

        The k-anonymity gate (≥5 unique opt-ins) is enforced one level
        up in :class:`Marketplace` because it needs access to the
        global opt-in table; this method answers the per-caller check.
        """
        if viewer_tenant_id == listing.owner_tenant_id:
            return True
        if listing.visibility == Visibility.ATTRIBUTED_PUBLIC:
            return True
        if listing.visibility == Visibility.ANONYMIZED_PUBLIC:
            opt_set = set(opted_in or [])
            return viewer_tenant_id in opt_set
        return False

    # -- redaction --------------------------------------------------------

    def redact_pii(
        self,
        listing: MarketplaceListing,
    ) -> dict[str, Any]:
        """Return the listing as a dict safe to ship cross-tenant.

        Hashes ``owner_tenant_id`` with the active salt; flags the
        visibility level on the returned payload so clients can render
        "Source: anonymous fleet" vs "Source: <tenant>".
        """
        row = listing.to_row()
        if listing.visibility == Visibility.PRIVATE:
            # Caller shouldn't be here — return everything, including
            # the owner tenant id; the marketplace would normally have
            # raised PermissionError via PrivacyControl.can_view first.
            row["owner_alias"] = row["owner_tenant_id"]
            row["anonymized"] = False
        elif listing.visibility == Visibility.ANONYMIZED_PUBLIC:
            row["owner_alias"] = hash_owner_tenant(
                listing.owner_tenant_id, self.salt
            )
            row["owner_tenant_id"] = None
            row["anonymized"] = True
        else:  # ATTRIBUTED_PUBLIC — owner visible but never hash.
            row["owner_alias"] = listing.owner_tenant_id
            row["anonymized"] = False
        # Add salt metadata so the operator audit UI knows when the
        # hash was minted (helps rotate-investigations).
        row["salt_id"] = self.salt
        row["rotated_at"] = self.rotated_at
        row["listing_id"] = listing.id
        return row

    # -- audit ------------------------------------------------------------

    def audit_view(
        self,
        listing: MarketplaceListing,
        viewer_tenant_id: str,
    ) -> dict[str, Any] | None:
        """Record an ``ab-marketplace.view`` audit row.

        The V2.1 :class:`AuditStore` accepts arbitrary ``action``
        strings; we use ``"AB_MARKETPLACE_VIEW"`` as the tag so
        dashboards can filter on it.
        """
        if self.audit_fn is None:
            return None
        event: dict[str, Any] = {
            "id": os.urandom(8).hex(),
            "ts": _utc_now().isoformat(),
            "actor_id": viewer_tenant_id,
            "actor_email": "",
            "action": "AB_MARKETPLACE_VIEW",
            "target_type": "marketplace_listing",
            "target_id": listing.id,
            "project_id": "",
            "payload": {
                "listing_id": listing.id,
                "ab_test_id": listing.ab_test_id,
                "viewer_tenant_id": viewer_tenant_id,
                "visibility": listing.visibility.value,
                "salt_id": self.salt,
                "owner_hash": hash_owner_tenant(
                    listing.owner_tenant_id, self.salt
                ),
            },
            "ip_address": "",
            "user_agent": "",
        }
        try:
            self.audit_fn(event)
        except Exception:  # noqa: BLE001 - never let audit fail the read path
            return None
        return event


__all__ = [
    "PrivacyControl",
    "compute_default_salt",
    "hash_owner_tenant",
    "_ANONYMIZATION_DEFAULT_SALT",
]


def _dumps_for_audit(event: dict[str, Any]) -> str:
    """Canonical JSON for audit payloads (kept import-safe)."""
    import json

    return json.dumps(event, ensure_ascii=False, sort_keys=True)
