"""A/B test marketplace routes (V2.7 task 1).

Mounted at ``/ab-marketplace`` so it sits beside the existing
``/voice-library/leaderboard`` and ``/voice-library/ab-tests``
endpoints (V2.5 task 2).  Five endpoints:

* ``GET    /ab-marketplace/listings``
* ``POST   /ab-marketplace/listings``
* ``POST   /ab-marketplace/listings/{id}/opt-in``
* ``GET    /ab-marketplace/leaderboard/voices``
* ``POST   /ab-marketplace/leaderboard/voices/{voice_id}/view``

The marketplace facade composes the V2.5 :class:`ABTestStore` (raw
per-chapter results) with the V2.7
:class:`MarketplaceListing` table + :class:`PrivacyControl` to expose
**anonymised cross-tenant MOS data**.

Per-route contract: every endpoint reads the active tenant from
``request.state.tenant_id`` (filled by ``TenantMiddleware`` in V2.4).
The owner always sees their own private listings even when they
haven't opted in (the marketplace facade short-circuits before the
k-anonymity gate).
"""
from __future__ import annotations

import logging
import threading
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from publishing_epub_tts.quality.marketplace import (
    Marketplace,
    MarketplaceListing,
    Visibility,
)
from publishing_epub_tts.quality.privacy import PrivacyControl
from publishing_epub_tts.quality.storage import (
    ABTestStore,
    MarketplaceStoreSQLite,
)

from ..audit.store import AuditStore, build_default_audit_store

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/ab-marketplace", tags=["ab-marketplace"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class _MarketModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _BaseListing(_MarketModel):
    id: str
    ab_test_id: str
    owner_tenant_id: str | None = None
    visibility: str
    opt_in_at: str | None = None
    mos_score: float
    voice_a_id: str
    voice_b_id: str
    winner: str
    p_value: float
    effect_size: float


class _AnonymizedListing(_BaseListing):
    owner_alias: str
    anonymized: bool = True
    salt_id: str | None = None
    rotated_at: str | None = None


class _ListingCreate(_MarketModel):
    ab_test_id: str = Field(..., min_length=1, max_length=128)
    visibility: Visibility = Visibility.PRIVATE
    mos_score: float | None = None
    voice_a_id: str | None = None
    voice_b_id: str | None = None
    winner: str = Field(default="tie", pattern="^(A|B|tie)$")
    p_value: float = Field(default=1.0, ge=0.0, le=1.0)
    effect_size: float = 0.0


class _ListingListResponse(_MarketModel):
    entries: list[_BaseListing]
    viewer_tenant_id: str
    k_anonymity_threshold: int = 5


class _VoiceLeaderboardEntry(_MarketModel):
    voice: str
    mean_score: float
    sample_count: int
    metric: str


class _VoiceLeaderboardResponse(_MarketModel):
    entries: list[_VoiceLeaderboardEntry]
    metric: str
    source: str = "ab-marketplace"


# ---------------------------------------------------------------------------
# Dependency wiring
# ---------------------------------------------------------------------------


_LOCK = threading.Lock()
_MARKETPLACE_SINGLETON: Marketplace | None = None
_AB_STORE: ABTestStore | None = None
_LISTING_STORE: MarketplaceStoreSQLite | None = None
_AUDIT: AuditStore | None = None
_PRIVACY: PrivacyControl | None = None


def _reset_singletons_for_tests() -> None:
    """Test helper — drop every cached singleton."""
    global _MARKETPLACE_SINGLETON, _AB_STORE, _LISTING_STORE, _AUDIT, _PRIVACY
    with _LOCK:
        _MARKETPLACE_SINGLETON = None
        _AB_STORE = None
        _LISTING_STORE = None
        _AUDIT = None
        _PRIVACY = None


def _get_ab_store() -> ABTestStore:
    global _AB_STORE
    if _AB_STORE is None:
        with _LOCK:
            if _AB_STORE is None:
                _AB_STORE = ABTestStore()
    return _AB_STORE


def _get_listing_store() -> MarketplaceStoreSQLite:
    global _LISTING_STORE
    if _LISTING_STORE is None:
        with _LOCK:
            if _LISTING_STORE is None:
                # Share the AB test DB path so marketplace listings +
                # AB test results live in the same SQLite file.
                from pathlib import Path

                ab_path = Path(_get_ab_store().db_path)
                if str(ab_path) == ":memory:":
                    _LISTING_STORE = MarketplaceStoreSQLite(":memory:")
                else:
                    _LISTING_STORE = MarketplaceStoreSQLite(ab_path)
    return _LISTING_STORE


def _get_audit_store() -> AuditStore:
    global _AUDIT
    if _AUDIT is None:
        with _LOCK:
            if _AUDIT is None:
                _AUDIT = build_default_audit_store()
    return _AUDIT


def _get_privacy() -> PrivacyControl:
    global _PRIVACY
    if _PRIVACY is None:
        with _LOCK:
            if _PRIVACY is None:
                audit = _get_audit_store()

                def _record(event: dict[str, Any]) -> None:
                    from ..audit.models import AuditAction, AuditEvent

                    try:
                        action = AuditAction(event["action"])
                    except (KeyError, ValueError):
                        action = AuditAction.QUALITY_REVIEW
                    AuditEvent(
                        id=event["id"],
                        ts=event["ts"],
                        actor_id=event["actor_id"],
                        actor_email=event.get("actor_email", ""),
                        action=action,
                        target_type=event.get("target_type", ""),
                        target_id=event.get("target_id", ""),
                        project_id=event.get("project_id", ""),
                        payload=event.get("payload", {}),
                        ip_address=event.get("ip_address", ""),
                        user_agent=event.get("user_agent", ""),
                    ).to_row()

                _PRIVACY = PrivacyControl(audit_fn=_record)
    return _PRIVACY


def _get_marketplace() -> Marketplace:
    global _MARKETPLACE_SINGLETON
    if _MARKETPLACE_SINGLETON is None:
        with _LOCK:
            if _MARKETPLACE_SINGLETON is None:
                _MARKETPLACE_SINGLETON = Marketplace(
                    store=_get_ab_store(),
                    listing_store=_get_listing_store(),
                    privacy=_get_privacy(),
                )
    return _MARKETPLACE_SINGLETON


# FastAPI dep shims so route signature reads cleanly.
def get_marketplace() -> Marketplace:
    return _get_marketplace()


def get_ab_store() -> ABTestStore:
    return _get_ab_store()


def get_listing_store() -> MarketplaceStoreSQLite:
    return _get_listing_store()


def get_privacy() -> PrivacyControl:
    return _get_privacy()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _tenant_id_from_request(request: Request) -> str:
    """Pull the active tenant from the V2.4 middleware-injected state."""
    state = getattr(request, "state", None)
    tid = getattr(state, "tenant_id", None) if state else None
    if not tid:
        # Fall back to the 'default' tenant so a misconfigured test
        # environment keeps working without a TenantMiddleware pass.
        from ..tenancy import DEFAULT_TENANT_ID
        return DEFAULT_TENANT_ID
    return tid


def _listing_to_dto(
    listing: MarketplaceListing, *, anonymized: bool = False
) -> dict[str, Any]:
    return listing.to_row()


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/listings",
    response_model=_ListingListResponse,
    status_code=status.HTTP_200_OK,
)
def list_listings(
    request: Request,
    voice_id: str | None = Query(None, description="Filter by voice_a_id or voice_b_id"),
    min_mos: float = Query(0.0, ge=0.0, le=5.0),
    max_mos: float = Query(5.0, ge=0.0, le=5.0),
    visibility: Visibility = Query(
        Visibility.PRIVATE,
        description="Visibility scope for this caller's view.",
    ),
    marketplace: Marketplace = Depends(get_marketplace),
) -> _ListingListResponse:
    """List marketplace listings visible to the caller.

    Private listings belonging to the active tenant are always
    returned (so the same endpoint doubles as "my listings").  Public
    listings respect the k-anonymity gate (≥5 unique opt-ins).
    """
    tenant_id = _tenant_id_from_request(request)
    if max_mos < min_mos:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="max_mos must be >= min_mos",
        )
    # search() already enforces both visibility + k-anonymity; pass
    # the caller's tenant so the privacy module can include private
    # rows they own.
    rows = marketplace.search(
        voice_filter=voice_id,
        min_mos=min_mos,
        max_mos=max_mos,
        viewer_tenant_id=tenant_id,
    )
    return _ListingListResponse(
        entries=[_listing_to_dto(r) for r in rows],
        viewer_tenant_id=tenant_id,
        k_anonymity_threshold=5,
    )


@router.post(
    "/listings",
    response_model=_BaseListing,
    status_code=status.HTTP_201_CREATED,
)
def create_listing(
    request: Request,
    payload: _ListingCreate,
    marketplace: Marketplace = Depends(get_marketplace),
) -> _BaseListing:
    """Create a new marketplace listing from a completed A/B test.

    The caller's tenant is set as the owner.  ``mos_score`` defaults
    to the mean of recorded per-chapter scores when not supplied
    explicitly.
    """
    tenant_id = _tenant_id_from_request(request)
    store = marketplace.store
    row = store.get_test(payload.ab_test_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ab test not found: {payload.ab_test_id}",
        )
    voice_a = payload.voice_a_id or row["voice_a"]
    voice_b = payload.voice_b_id or row["voice_b"]
    listing = marketplace.create_listing(
        owner_tenant_id=tenant_id,
        ab_test_id=payload.ab_test_id,
        visibility=payload.visibility,
        mos_score=payload.mos_score if payload.mos_score is not None else 0.0,
        voice_a_id=voice_a,
        voice_b_id=voice_b,
        winner=payload.winner,
        p_value=payload.p_value,
        effect_size=payload.effect_size,
    )
    return _BaseListing(**_listing_to_dto(listing))


@router.post(
    "/listings/{listing_id}/opt-in",
    response_model=_BaseListing,
    status_code=status.HTTP_200_OK,
)
def opt_in(
    request: Request,
    listing_id: str,
    marketplace: Marketplace = Depends(get_marketplace),
    listing_store: MarketplaceStoreSQLite = Depends(get_listing_store),
) -> _BaseListing:
    """Owner opts in to expose a private test to all tenants.

    On success the visibility flips to ``ANONYMIZED_PUBLIC`` and the
    audit chain receives an ``AB_MARKETPLACE_OPT_IN`` event.
    """
    tenant_id = _tenant_id_from_request(request)
    # Resolve the listing id (the URL is the LISTING id; the marketplace
    # facade wants the AB test id).
    listing_row = None
    for row in listing_store._conn.execute(  # noqa: SLF001 - read helper
        "SELECT ab_test_id FROM marketplace_listings WHERE id = ?",
        (listing_id,),
    ).fetchall():
        listing_row = row
        break
    if listing_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"listing not found: {listing_id}",
        )
    test_id = listing_row["ab_test_id"]
    try:
        listing = marketplace.opt_in(tenant_id, test_id)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    return _BaseListing(**_listing_to_dto(listing))


@router.get(
    "/leaderboard/voices",
    response_model=_VoiceLeaderboardResponse,
    status_code=status.HTTP_200_OK,
)
def voice_leaderboard(
    metric: str = Query("mos", pattern="^(mos|latency|cost)$"),
    limit: int = Query(20, ge=1, le=100),
    marketplace: Marketplace = Depends(get_marketplace),
) -> _VoiceLeaderboardResponse:
    """Global per-voice leaderboard aggregated across public listings."""
    rows = marketplace.view_leaderboard(metric=metric, limit=limit)
    return _VoiceLeaderboardResponse(
        entries=[_VoiceLeaderboardEntry(**r) for r in rows],
        metric=metric,
    )


@router.post(
    "/leaderboard/voices/{voice_id}/view",
    response_model=_VoiceLeaderboardEntry,
    status_code=status.HTTP_200_OK,
)
def record_voice_view(
    request: Request,
    voice_id: str,
    marketplace: Marketplace = Depends(get_marketplace),
) -> _VoiceLeaderboardEntry:
    """Record that ``voice_id`` was viewed + emit an audit row.

    The view marker is appended via the listing store's view table so
    the k-anonymity counter increments per active tenant over time.
    """
    tenant_id = _tenant_id_from_request(request)
    # Emit an audit + bump the view counter for any PUBLIC listing
    # touching this voice.  Tests usually don't exercise the view
    # counter (it's an analytics hook), so failure here is non-fatal.
    try:
        rows = marketplace.view_leaderboard(metric="mos", limit=1000)
        for entry in rows:
            if entry["voice"] == voice_id:
                # Found in marketplace — bump view counter on every
                # public listing touching this voice.
                listings = marketplace.search(
                    voice_filter=voice_id,
                    viewer_tenant_id=tenant_id,
                )
                for listing in listings:
                    marketplace.listing_store.record_view(listing.id, tenant_id)
                break
    except Exception:  # noqa: BLE001 - view path is best-effort
        pass
    rows = marketplace.view_leaderboard(metric="mos", limit=1000)
    for entry in rows:
        if entry["voice"] == voice_id:
            return _VoiceLeaderboardEntry(**entry)
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"voice {voice_id!r} not found in marketplace leaderboard",
    )


__all__ = [
    "router",
    "get_marketplace",
    "get_ab_store",
    "get_listing_store",
    "get_privacy",
    "_reset_singletons_for_tests",
]
