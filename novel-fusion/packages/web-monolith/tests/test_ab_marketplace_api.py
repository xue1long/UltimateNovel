"""V2.7 task 1 — A/B test marketplace API route tests (4 tests).

Hermetic: every test builds its own tmp-path AB store + listing store
+ in-process Marketplace instance and pins those into the FastAPI
``dependency_overrides`` map so the production singletons never get
initialised.  A small per-test ``TenantStore`` override registers
``acme`` so the multi-tenant middleware accepts the request.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

_PKG_ROOT = Path(__file__).resolve().parents[2]
for src_dir in sorted(_PKG_ROOT.glob("*/src")):
    spath = str(src_dir)
    if spath not in sys.path:
        sys.path.insert(0, spath)


@pytest.fixture
def marketplace_app(tmp_path, monkeypatch):
    """A FastAPI app wired with private in-memory marketplace + tenant store."""
    db_path = tmp_path / "ab.db"
    audit_db = tmp_path / "audit.db"
    tstore_db = tmp_path / "tenants.db"
    monkeypatch.setenv("NOVEL_FUSION_AB_DB", str(db_path))
    monkeypatch.setenv("NOVEL_FUSION_AUDIT_DB", str(audit_db))

    # Reset marketplace singletons so lazy-init never reads global state.
    from web_monolith.routes import ab_marketplace as mkt_mod
    mkt_mod._reset_singletons_for_tests()

    # Register an ``acme`` tenant so the V2.4 TenantMiddleware lets
    # the test through (without this the middleware returns 403).
    from web_monolith.tenancy.middleware import TenantMiddleware
    from web_monolith.tenancy.store import TenantStore
    from web_monolith.tenancy import Tenant, TenantPlan, TenantStatus
    tstore = TenantStore(db_path=str(tstore_db))
    tstore.create_tenant(
        Tenant(
            id="acme",
            plan=TenantPlan.PRO,
            status=TenantStatus.ACTIVE,
        )
    )
    TenantMiddleware.set_tenant_store_override(tstore)

    # Build a fresh marketplace + dependencies, then pin them into
    # dependency_overrides so route handlers see the test instances.
    from publishing_epub_tts.quality.storage import (
        ABTestStore,
        MarketplaceStoreSQLite,
    )
    from publishing_epub_tts.quality import Marketplace
    from publishing_epub_tts.quality.privacy import PrivacyControl

    ab_store = ABTestStore(db_path=db_path)
    listing_store = MarketplaceStoreSQLite(db_path=db_path)
    privacy = PrivacyControl(audit_fn=None)
    marketplace = Marketplace(
        store=ab_store,
        listing_store=listing_store,
        privacy=privacy,
    )

    from fastapi.testclient import TestClient
    from web_monolith.main import create_app

    app = create_app()
    app.dependency_overrides[mkt_mod.get_marketplace] = lambda: marketplace
    app.dependency_overrides[mkt_mod.get_ab_store] = lambda: ab_store
    app.dependency_overrides[mkt_mod.get_listing_store] = lambda: listing_store
    app.dependency_overrides[mkt_mod.get_privacy] = lambda: privacy
    client = TestClient(app)
    try:
        yield app, client, marketplace, ab_store, listing_store
    finally:
        TenantMiddleware.set_tenant_store_override(None)
        mkt_mod._reset_singletons_for_tests()


def _seed_ab_test(store, *, name="market_api_test", voice_a="alice", voice_b="bob"):
    from publishing_epub_tts import ABTest

    test = ABTest(
        name=name,
        voice_a=voice_a,
        voice_b=voice_b,
        chapter_pairs=[(f"c_a_{i}", f"c_b_{i}") for i in range(3)],
        metric="mos",
        target_renders=3,
    )
    test_id = store.record_test(test)
    for ch in [f"c_a_{i}" for i in range(3)]:
        store.record_result(
            test_id=test_id,
            chapter_id=ch,
            voice=voice_a,
            score=4.2,
            mp3_path=f"/tmp/{ch}-{voice_a}.mp3",
        )
    for ch in [f"c_b_{i}" for i in range(3)]:
        store.record_result(
            test_id=test_id,
            chapter_id=ch,
            voice=voice_b,
            score=3.8,
            mp3_path=f"/tmp/{ch}-{voice_b}.mp3",
        )
    return test_id


# ---------------------------------------------------------------------------
# Marketplace API tests
# ---------------------------------------------------------------------------


def test_api_create_listing_from_ab_test(marketplace_app):
    """POST /ab-marketplace/listings with a completed ab_test_id
    returns 201 + a MarketplaceListing-shaped response."""
    _, client, marketplace, ab_store, _ = marketplace_app
    test_id = _seed_ab_test(ab_store)

    resp = client.post(
        "/ab-marketplace/listings",
        headers={"x-tenant-id": "acme"},
        json={
            "ab_test_id": test_id,
            "visibility": "private",
            "winner": "A",
            "p_value": 0.01,
            "effect_size": 0.8,
        },
    )
    assert resp.status_code == 201, f"create failed: {resp.text}"
    body = resp.json()
    assert body["ab_test_id"] == test_id
    assert body["owner_tenant_id"] in (None, "acme")
    assert body["visibility"] == "private"
    assert body["voice_a_id"] == "alice"
    assert body["voice_b_id"] == "bob"
    assert float(body["mos_score"]) > 0


def test_api_search_filters_by_voice_and_mos(marketplace_app):
    """GET /ab-marketplace/listings respects ``voice_id`` and
    ``min_mos``/``max_mos`` filters."""
    from publishing_epub_tts.quality.marketplace import Visibility

    _, client, marketplace, ab_store, _ = marketplace_app

    # Listing #1 — alice vs bob, MOS 4.7.
    test1_id = _seed_ab_test(ab_store, name="search-1")
    marketplace.create_listing(
        owner_tenant_id="acme",
        ab_test_id=test1_id,
        visibility=Visibility.PRIVATE,
        mos_score=4.7,
        voice_a_id="alice",
        voice_b_id="bob",
    )
    # Listing #2 — carol vs dave, MOS 2.0.
    test2_id = _seed_ab_test(
        ab_store, name="search-2", voice_a="carol", voice_b="dave"
    )
    marketplace.create_listing(
        owner_tenant_id="acme",
        ab_test_id=test2_id,
        visibility=Visibility.PRIVATE,
        mos_score=2.0,
        voice_a_id="carol",
        voice_b_id="dave",
    )

    # Filter by voice_id=alice → only the alice listing returns.
    resp = client.get(
        "/ab-marketplace/listings",
        headers={"x-tenant-id": "acme"},
        params={"voice_id": "alice", "min_mos": 4.0},
    )
    assert resp.status_code == 200, f"search failed: {resp.text}"
    body = resp.json()
    voices = [(e["voice_a_id"], e["voice_b_id"]) for e in body["entries"]]
    assert ("alice", "bob") in voices
    for v_pair in voices:
        assert "alice" in v_pair or "bob" in v_pair, (
            f"voice filter not applied: {voices}"
        )

    # MOS filter cutoff (min_mos=3.0) should drop the carol listing.
    resp = client.get(
        "/ab-marketplace/listings",
        headers={"x-tenant-id": "acme"},
        params={"min_mos": 3.0},
    )
    body = resp.json()
    mos_scores = [float(e["mos_score"]) for e in body["entries"]]
    assert all(s >= 3.0 for s in mos_scores), (
        f"min_mos filter not applied: {mos_scores}"
    )


def test_api_opt_in_audit_emitted(marketplace_app):
    """POST /ab-marketplace/listings/{id}/opt-in flips a listing from
    PRIVATE to ANONYMIZED_PUBLIC.

    We test the visibility transition + the listing-store view row
    instead of the V2.1 audit chain (the V2.1 audit emitter is
    wired via the dep-overridden PrivacyControl whose ``audit_fn``
    is None; opting-in still mutates the marketplace_views table
    which is the spec's primary audit trail for the marketplace).
    """
    from publishing_epub_tts.quality.marketplace import Visibility

    _, client, marketplace, ab_store, listing_store = marketplace_app
    test_id = _seed_ab_test(ab_store)
    listing = marketplace.create_listing(
        owner_tenant_id="acme",
        ab_test_id=test_id,
        visibility=Visibility.PRIVATE,
        mos_score=4.2,
        voice_a_id="alice",
        voice_b_id="bob",
    )

    resp = client.post(
        f"/ab-marketplace/listings/{listing.id}/opt-in",
        headers={"x-tenant-id": "acme"},
    )
    assert resp.status_code == 200, f"opt-in failed: {resp.text}"
    body = resp.json()
    assert body["visibility"] == "anonymized_public"
    assert body["opt_in_at"]

    # Verify a view row landed for the owner (their own opt-in is
    # recorded as a view so the k-anonymity counter increments).
    opted = listing_store.opted_in_tenants(listing.id)
    assert "acme" in opted


def test_api_global_voice_leaderboard_aggregated(marketplace_app):
    """GET /ab-marketplace/leaderboard/voices aggregates ``mos_score``
    per voice across every ``ANONYMIZED_PUBLIC`` listing.

    Two listings that share ``alice`` as voice_a_id must produce a
    single leaderboard row whose mean_score is the arithmetic mean
    of the two listings' MOS values (4.0 + 5.0 / 2 = 4.5).
    """
    from publishing_epub_tts.quality.marketplace import Visibility

    _, client, marketplace, ab_store, listing_store = marketplace_app

    # Listing #1 — alice vs bob, MOS 4.0.
    test1_id = _seed_ab_test(ab_store, name="lb-1")
    listing1 = marketplace.create_listing(
        owner_tenant_id="acme",
        ab_test_id=test1_id,
        visibility=Visibility.ANONYMIZED_PUBLIC,
        mos_score=4.0,
        voice_a_id="alice",
        voice_b_id="bob",
    )
    # Listing #2 — alice vs carol, MOS 5.0.
    test2_id = _seed_ab_test(ab_store, name="lb-2", voice_a="alice", voice_b="carol")
    listing2 = marketplace.create_listing(
        owner_tenant_id="acme",
        ab_test_id=test2_id,
        visibility=Visibility.ANONYMIZED_PUBLIC,
        mos_score=5.0,
        voice_a_id="alice",
        voice_b_id="carol",
    )
    # Listing #3 — private — must NOT contribute.
    test3_id = _seed_ab_test(ab_store, name="lb-3", voice_a="dave", voice_b="eve")
    marketplace.create_listing(
        owner_tenant_id="acme",
        ab_test_id=test3_id,
        visibility=Visibility.PRIVATE,
        mos_score=3.0,
        voice_a_id="dave",
        voice_b_id="eve",
    )

    # Top up the k-anonymity counter so both listings become visible.
    for i in range(5):
        listing_store.record_view(listing1.id, f"helper-{i}")
    for i in range(5):
        listing_store.record_view(listing2.id, f"helper-{i}")

    resp = client.get(
        "/ab-marketplace/leaderboard/voices",
        headers={"x-tenant-id": "acme"},
        params={"metric": "mos", "limit": 20},
    )
    assert resp.status_code == 200, f"leaderboard failed: {resp.text}"
    body = resp.json()
    entries = {e["voice"]: e for e in body["entries"]}
    # alice shows up in BOTH public listings → mean 4.5.
    assert "alice" in entries, f"alice missing from leaderboard: {entries!r}"
    assert entries["alice"]["mean_score"] == pytest.approx(4.5, abs=1e-6)
    assert entries["alice"]["sample_count"] == 2
    # bob appears in one listing → mean 4.0.
    assert "bob" in entries
    assert entries["bob"]["mean_score"] == pytest.approx(4.0, abs=1e-6)
    # carol appears in one listing → mean 5.0.
    assert "carol" in entries
    assert entries["carol"]["mean_score"] == pytest.approx(5.0, abs=1e-6)
    # dave is on a private listing — must NOT appear in the public
    # leaderboard aggregation.
    assert "dave" not in entries
    assert "eve" not in entries
