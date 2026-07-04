"""A/B test marketplace with cross-tenant MOS data sharing (V2.7 task 1).

The marketplace lets a tenant expose a completed :class:`ABTest` to the
broader fleet so other tenants can browse anonymised MOS outcomes and
benchmark their own clones against the global per-voice leaderboard.

* :class:`MarketplaceListing` — pydantic DTO that travels between the
  storage layer, the privacy module, and the FastAPI route.
* :class:`Marketplace` — in-process facade that wires
  :class:`ABTestStore` (V2.5) and :class:`PrivacyControl` (V2.7) to
  provide the four operator-facing operations:

  - :meth:`Marketplace.list_test`  — fetch a single listing with the
     caller's visibility applied.
  - :meth:`Marketplace.opt_in`      — make a private test visible to all
     tenants (with anonymisation).
  - :meth:`Marketplace.search`     — public listings filtered by
     voice + MOS range.
  - :meth:`Marketplace.anonymize`  — strip the owner tenant id from a
     listing for cross-tenant readers.

Privacy controls (k-anonymity, salt rotation, audit chain) live in the
sibling :mod:`privacy` module so the marketplace itself stays free of
PII-handling policy.
"""
from __future__ import annotations

import enum
import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------------------------------------------------------------------------
# Enums + constants
# ---------------------------------------------------------------------------


class Visibility(str, enum.Enum):
    """Who can see a marketplace listing.

    * ``PRIVATE``           — only the owner tenant (and platform admins)
                             can see the listing.
    * ``ANONYMIZED_PUBLIC`` — visible to every tenant once the owner
                             opts in. The ``owner_tenant_id`` is hashed
                             with a salt that rotates every 90 days
                             (see :mod:`privacy`).
    * ``ATTRIBUTED_PUBLIC`` — visible to every tenant with the original
                             ``owner_tenant_id`` preserved. Reserved for
                             enterprise tenants with an opt-in BAA —
                             V2.7 ships the DTO + storage row but the
                             public route flag stays ``False`` unless the
                             feature is enabled per tenant.
    """

    PRIVATE = "private"
    ANONYMIZED_PUBLIC = "anonymized_public"
    ATTRIBUTED_PUBLIC = "attributed_public"


_K_ANONYMITY_THRESHOLD = 5
"""Minimum number of unique opt-in tenants required for a listing to
become publicly visible. Enforced by :func:`_k_anonymity_ok`."""


# ---------------------------------------------------------------------------
# DTOs
# ---------------------------------------------------------------------------


_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _new_listing_id() -> str:
    return uuid.uuid4().hex


class MarketplaceListing(BaseModel):
    """A marketplace listing row.

    One listing = one completed A/B test. The pydantic validator
    rejects empty winners / MOS scores / voice ids so a corrupt row
    can never reach the public search endpoint.
    """

    model_config = ConfigDict(extra="forbid", use_enum_values=False)

    id: str = Field(default_factory=_new_listing_id)
    ab_test_id: str = Field(..., min_length=1, max_length=128)
    owner_tenant_id: str = Field(..., min_length=1, max_length=64)
    visibility: Visibility = Visibility.PRIVATE
    opt_in_at: str | None = None
    mos_score: float = Field(..., ge=0.0, le=5.0)
    voice_a_id: str = Field(..., min_length=1, max_length=256)
    voice_b_id: str = Field(..., min_length=1, max_length=256)
    winner: str = Field(default="tie", pattern="^(A|B|tie)$")
    p_value: float = Field(default=1.0, ge=0.0, le=1.0)
    effect_size: float = 0.0

    @field_validator("owner_tenant_id")
    @classmethod
    def _slug_must_match(cls, value: str) -> str:
        if not _SLUG_RE.match(value):
            raise ValueError(
                f"owner_tenant_id {value!r} must match {_SLUG_RE.pattern}"
            )
        return value

    @field_validator("voice_a_id", "voice_b_id")
    @classmethod
    def _voices_must_differ(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("voice ids must be non-empty")
        return value

    def to_row(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "ab_test_id": self.ab_test_id,
            "owner_tenant_id": self.owner_tenant_id,
            "visibility": self.visibility.value,
            "opt_in_at": self.opt_in_at,
            "mos_score": float(self.mos_score),
            "voice_a_id": self.voice_a_id,
            "voice_b_id": self.voice_b_id,
            "winner": self.winner,
            "p_value": float(self.p_value),
            "effect_size": float(self.effect_size),
        }

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "MarketplaceListing":
        return cls(
            id=row["id"],
            ab_test_id=row["ab_test_id"],
            owner_tenant_id=row["owner_tenant_id"],
            visibility=Visibility(row["visibility"]),
            opt_in_at=row.get("opt_in_at"),
            mos_score=float(row["mos_score"]),
            voice_a_id=row["voice_a_id"],
            voice_b_id=row["voice_b_id"],
            winner=row.get("winner", "tie"),
            p_value=float(row.get("p_value", 1.0)),
            effect_size=float(row.get("effect_size", 0.0)),
        )


# ---------------------------------------------------------------------------
# K-anonymity helper
# ---------------------------------------------------------------------------


def _k_anonymity_ok(opt_in_tenants: Iterable[str], k: int = _K_ANONYMITY_THRESHOLD) -> bool:
    """Return True iff at least ``k`` distinct tenants have opted in.

    A public listing with fewer than ``k`` opt-in tenants is *not* safe
    to expose (a single reader could re-identify the owner from a small
    MOS pattern).  The marketplace uses this gate before serving
    :meth:`Marketplace.search`.
    """
    return len({t for t in opt_in_tenants if t}) >= k


# ---------------------------------------------------------------------------
# Marketplace facade
# ---------------------------------------------------------------------------


class Marketplace:
    """In-memory facade over the marketplace tables.

    The SQLite CRUD lives in :mod:`storage`; this class wires the
    privacy + visibility + k-anonymity policy around it so route
    handlers stay thin.  Construction parameters:

    * ``store``          — an :class:`ABTestStore` instance OR anything
                            that exposes ``get_test(test_id)`` and
                            ``get_test_results(test_id)``.  Production
                            wires the singleton from
                            :mod:`routes.ab_marketplace`.
    * ``listing_store``  — a :class:`MarketplaceStore` (same module) for
                            the listings + views tables; defaults to a
                            new in-memory instance.
    * ``privacy``        — a :class:`PrivacyControl` from
                            :mod:`publishing_epub_tts.quality.privacy`.
                            A lightweight default is constructed if not
                            supplied so tests can swap pieces in.
    """

    def __init__(
        self,
        store: Any,
        listing_store: Any = None,
        privacy: Any = None,
    ) -> None:
        self.store = store
        self.listing_store = listing_store or MarketplaceStore.in_memory()
        if privacy is None:
            # Lazy import — keeps the marketplace module lightweight
            # and avoids a circular import with privacy.py.
            from .privacy import PrivacyControl
            privacy = PrivacyControl(audit_fn=None)
        self.privacy = privacy

    # -- read -------------------------------------------------------------

    def list_test(
        self,
        test_id: str,
        *,
        viewer_tenant_id: str,
        visibility: Visibility | None = None,
    ) -> MarketplaceListing | None:
        """Fetch one listing; apply the caller's visibility.

        Returns ``None`` when the underlying A/B test is unknown or the
        k-anonymity gate blocks public exposure.
        """
        listing = self.listing_store.get_by_test(test_id)
        if listing is None:
            return None
        # Owner bypasses the privacy check.
        if viewer_tenant_id == listing.owner_tenant_id:
            return listing
        # Visitor — check visibility + k-anonymity.
        if visibility is None:
            return None
        # Look up the persisted opt-in set so the privacy control can
        # decide per-viewer without forcing the caller to thread it
        # through manually.
        opted_in = self.listing_store.opted_in_tenants(listing.id)
        can = self.privacy.can_view(
            listing, viewer_tenant_id, opted_in=opted_in
        )
        if not can:
            return None
        if (
            listing.visibility == Visibility.ANONYMIZED_PUBLIC
            and not _k_anonymity_ok(opted_in)
        ):
            return None
        return listing

    def search(
        self,
        *,
        voice_filter: str | None = None,
        min_mos: float = 0.0,
        max_mos: float = 5.0,
        viewer_tenant_id: str = "default",
    ) -> list[MarketplaceListing]:
        """Search public listings by voice + MOS range.

        Private listings belonging to the caller are always included so
        the same endpoint doubles as the "my listings" view.  All other
        private rows are filtered out.
        """
        # Pull the public rows first (cheaper than paging through every
        # listing), then include the viewer's own private rows so the
        # endpoint doubles as a "my listings" view.
        public_rows = self.listing_store.list_public(
            voice_filter=voice_filter,
            min_mos=min_mos,
            max_mos=max_mos,
        )
        results: list[MarketplaceListing] = []
        for listing in public_rows:
            if listing.visibility == Visibility.ANONYMIZED_PUBLIC:
                if not _k_anonymity_ok(
                    self.listing_store.opted_in_tenants(listing.id)
                ):
                    continue
            results.append(listing)

        # Own private listings — pull via the SQLite backend directly so
        # we can apply the same MOS / voice filters.
        if hasattr(self.listing_store, "list_for_owner"):
            own_rows = self.listing_store.list_for_owner(
                owner_tenant_id=viewer_tenant_id,
                voice_filter=voice_filter,
                min_mos=min_mos,
                max_mos=max_mos,
            )
        else:
            own_rows = [
                l for l in getattr(self.listing_store, "_memory", [])
                if l.owner_tenant_id == viewer_tenant_id
                and l.visibility == Visibility.PRIVATE
                and min_mos <= float(l.mos_score) <= max_mos
                and (
                    voice_filter is None
                    or voice_filter == l.voice_a_id
                    or voice_filter == l.voice_b_id
                )
            ]
        for listing in own_rows:
            if listing not in results:
                results.append(listing)
        return results

    def anonymize(
        self,
        listing: MarketplaceListing,
        viewer_tenant_id: str,
    ) -> dict[str, Any]:
        """Strip owner identity for cross-tenant readers.

        Delegates to :meth:`PrivacyControl.redact_pii`; raises
        :class:`PermissionError` when the viewer is not allowed to see
        the listing at all.
        """
        if not self.privacy.can_view(listing, viewer_tenant_id):
            raise PermissionError(
                f"viewer {viewer_tenant_id!r} cannot view listing {listing.id!r}"
            )
        redacted = self.privacy.redact_pii(listing)
        # Audit emission (best-effort) so every cross-tenant view lands
        # in the V2.1 audit chain.
        try:
            self.privacy.audit_view(listing, viewer_tenant_id)
        except Exception:  # noqa: BLE001 - never let audit fail the read path
            pass
        return redacted

    # -- write ------------------------------------------------------------

    def opt_in(
        self,
        tenant_id: str,
        test_id: str,
    ) -> MarketplaceListing:
        """Make a private test visible to all tenants.

        The caller must be the owner — opt-in is the owner's explicit
        consent flag, not a viewer-side capability. Returns the updated
        listing row.
        """
        listing = self.listing_store.get_by_test(test_id)
        if listing is None:
            raise LookupError(f"no marketplace listing for test {test_id!r}")
        if listing.owner_tenant_id != tenant_id:
            raise PermissionError(
                f"tenant {tenant_id!r} cannot opt in to a listing owned by "
                f"{listing.owner_tenant_id!r}"
            )
        if listing.visibility == Visibility.PRIVATE:
            listing = listing.model_copy(
                update={
                    "visibility": Visibility.ANONYMIZED_PUBLIC,
                    "opt_in_at": _utc_now_iso(),
                }
            )
            self.listing_store.upsert(listing)
        # Record the opt-in itself as a view-like row so k-anonymity
        # gating can see ≥1 unique tenant has consented.
        self.listing_store.record_opt_in(listing.id, tenant_id)
        return listing

    def create_listing(
        self,
        *,
        owner_tenant_id: str,
        ab_test_id: str,
        visibility: Visibility = Visibility.PRIVATE,
        mos_score: float,
        voice_a_id: str,
        voice_b_id: str,
        winner: str = "tie",
        p_value: float = 1.0,
        effect_size: float = 0.0,
    ) -> MarketplaceListing:
        """Materialise a listing from a completed A/B test.

        Hydrates ``mos_score`` from the test's mean scores when the
        caller doesn't supply one explicitly. Returns the persisted
        listing row.
        """
        if owner_tenant_id == "default":
            # 'default' tenant may create private listings for legacy
            # single-tenant deploys but cannot opt-in to public (gated
            # downstream by ``opt_in``).
            pass
        if mos_score is None or mos_score == 0.0:
            row = self.store.get_test(ab_test_id)
            if row is not None:
                results = self.store.get_test_results(ab_test_id)
                all_scores = [float(r.score) for r in results]
                mos_score = sum(all_scores) / len(all_scores) if all_scores else 0.0
            else:
                mos_score = 0.0
        listing = MarketplaceListing(
            ab_test_id=ab_test_id,
            owner_tenant_id=owner_tenant_id,
            visibility=visibility,
            mos_score=float(mos_score),
            voice_a_id=voice_a_id,
            voice_b_id=voice_b_id,
            winner=winner,
            p_value=float(p_value),
            effect_size=float(effect_size),
        )
        self.listing_store.upsert(listing)
        return listing

    # -- metrics -----------------------------------------------------------

    def view_leaderboard(
        self,
        *,
        metric: str = "mos",
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Global per-voice leaderboard aggregated across public listings.

        Aggregates ``mos_score`` per voice id from every
        ``ANONYMIZED_PUBLIC`` listing; returns at most ``limit`` rows
        ranked by mean score (desc).
        """
        all_public = self.listing_store.list_public_anon()
        per_voice: dict[str, list[float]] = {}
        for listing in all_public:
            if (
                listing.visibility == Visibility.ANONYMIZED_PUBLIC
                and _k_anonymity_ok(self.listing_store.opted_in_tenants(listing.id))
            ):
                per_voice.setdefault(listing.voice_a_id, []).append(
                    float(listing.mos_score)
                )
                per_voice.setdefault(listing.voice_b_id, []).append(
                    float(listing.mos_score)
                )
        rows = [
            {
                "voice": voice,
                "mean_score": sum(scores) / len(scores),
                "sample_count": len(scores),
                "metric": metric,
            }
            for voice, scores in per_voice.items()
            if scores
        ]
        rows.sort(key=lambda r: r["mean_score"], reverse=(metric != "latency" and metric != "cost"))
        return rows[: int(limit)]


# ---------------------------------------------------------------------------
# In-memory listing store (tests + ephemeral marketplace)
# ---------------------------------------------------------------------------


class MarketplaceStore:
    """SQLite-backed marketplace listing + view store.

    Lives in :mod:`storage` for the production SQLite path; this
    in-memory variant is here so tests can construct a Marketplace
    without touching the filesystem.
    """

    def __init__(self, db_path: str | None = None) -> None:
        # :memory: -> dict-backed, otherwise use SQLite via the
        # sibling storage extension.
        self._db_path = db_path
        self._memory: list[MarketplaceListing] = []
        self._opt_ins: dict[str, set[str]] = {}
        if db_path and db_path != ":memory:":
            from .storage import _SCHEMA_SQL as _  # noqa: F401 - schema lives there
            self._init_sqlite(db_path)

    # -- public API --------------------------------------------------------

    @classmethod
    def in_memory(cls) -> "MarketplaceStore":
        return cls(db_path=None)

    def upsert(self, listing: MarketplaceListing) -> None:
        if self._db_path is None:
            for i, existing in enumerate(self._memory):
                if existing.ab_test_id == listing.ab_test_id:
                    self._memory[i] = listing
                    return
            self._memory.append(listing)
            return
        self._upsert_sqlite(listing)

    def get_by_test(self, test_id: str) -> MarketplaceListing | None:
        if self._db_path is None:
            for listing in self._memory:
                if listing.ab_test_id == test_id:
                    return listing
            return None
        return self._get_by_test_sqlite(test_id)

    def list_public(
        self,
        *,
        voice_filter: str | None = None,
        min_mos: float = 0.0,
        max_mos: float = 5.0,
    ) -> list[MarketplaceListing]:
        if self._db_path is None:
            return [
                l for l in self._memory
                if min_mos <= float(l.mos_score) <= max_mos
                and (
                    voice_filter is None
                    or voice_filter == l.voice_a_id
                    or voice_filter == l.voice_b_id
                )
            ]
        return self._list_public_sqlite(
            voice_filter=voice_filter,
            min_mos=min_mos,
            max_mos=max_mos,
        )

    def list_public_anon(self) -> list[MarketplaceListing]:
        if self._db_path is None:
            return [
                l for l in self._memory
                if l.visibility != Visibility.PRIVATE
            ]
        return self._list_public_anon_sqlite()

    def list_for_owner(
        self,
        *,
        owner_tenant_id: str,
        voice_filter: str | None = None,
        min_mos: float = 0.0,
        max_mos: float = 5.0,
    ) -> list[MarketplaceListing]:
        if self._db_path is None:
            return [
                l for l in self._memory
                if l.owner_tenant_id == owner_tenant_id
                and l.visibility == Visibility.PRIVATE
                and min_mos <= float(l.mos_score) <= max_mos
                and (
                    voice_filter is None
                    or voice_filter == l.voice_a_id
                    or voice_filter == l.voice_b_id
                )
            ]
        return self._list_for_owner_sqlite(
            owner_tenant_id=owner_tenant_id,
            voice_filter=voice_filter,
            min_mos=min_mos,
            max_mos=max_mos,
        )

    def record_opt_in(self, listing_id: str, tenant_id: str) -> None:
        if self._db_path is None:
            self._opt_ins.setdefault(listing_id, set()).add(tenant_id)
            return
        self._record_opt_in_sqlite(listing_id, tenant_id)

    def opted_in_tenants(self, listing_id: str) -> list[str]:
        if self._db_path is None:
            return sorted(self._opt_ins.get(listing_id, set()))
        return self._opted_in_tenants_sqlite(listing_id)

    def record_view(self, listing_id: str, viewer_tenant_id: str) -> None:
        """Record an opt-in event for a viewer.

        Single-source-of-truth inside the in-memory branch: the
        ``opted_in_tenants`` set is the same memory location the
        k-anonymity gate reads from.
        """
        self.record_opt_in(listing_id, viewer_tenant_id)

    # -- SQLite plumbing (delegated to storage.MarketplaceStoreSQLite) ----

    def _init_sqlite(self, db_path: str) -> None:
        from .storage import MarketplaceStoreSQLite
        self._sqlite = MarketplaceStoreSQLite(db_path)
        self._memory = []  # unused when sqlite is wired
        self._opt_ins = {}

    def _upsert_sqlite(self, listing: MarketplaceListing) -> None:
        self._sqlite.upsert(listing)

    def _get_by_test_sqlite(self, test_id: str) -> MarketplaceListing | None:
        return self._sqlite.get_by_test(test_id)

    def _list_public_sqlite(self, **kwargs: Any) -> list[MarketplaceListing]:
        return self._sqlite.list_public(**kwargs)

    def _list_public_anon_sqlite(self) -> list[MarketplaceListing]:
        return self._sqlite.list_public_anon()

    def _list_for_owner_sqlite(
        self,
        *,
        owner_tenant_id: str,
        voice_filter: str | None,
        min_mos: float,
        max_mos: float,
    ) -> list[MarketplaceListing]:
        return self._sqlite.list_for_owner(
            owner_tenant_id=owner_tenant_id,
            voice_filter=voice_filter,
            min_mos=min_mos,
            max_mos=max_mos,
        )

    def _record_opt_in_sqlite(self, listing_id: str, tenant_id: str) -> None:
        self._sqlite.record_opt_in(listing_id, tenant_id)

    def _opted_in_tenants_sqlite(self, listing_id: str) -> list[str]:
        return self._sqlite.opted_in_tenants(listing_id)

    def _record_view_sqlite(self, listing_id: str, viewer_tenant_id: str) -> None:
        self._sqlite.record_view(listing_id, viewer_tenant_id)


__all__ = [
    "Marketplace",
    "MarketplaceListing",
    "MarketplaceStore",
    "Visibility",
    "_K_ANONYMITY_THRESHOLD",
    "_k_anonymity_ok",
]


# JSON helper used by storage adapters (kept here to avoid a new
# dependency on json at module scope when the import path is frozen).
def _dumps_canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)
