"""V2.7 task 1 — A/B test marketplace unit tests (4 tests).

Hermetic: every test uses in-memory stores (``MarketplaceStore.in_memory()``)
so it never touches the filesystem.  The tests cover the four core
contracts required by task 1:

* owner always visible;
* anonymisation strips ``owner_tenant_id``;
* opt-in required before a non-owner may view ``ANONYMIZED_PUBLIC``;
* :class:`PrivacyControl` ``can_view`` honours the visibility ladder
  (private / anonymized / attributed).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_PKG_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_PKG_SRC) not in sys.path:
    sys.path.insert(0, str(_PKG_SRC))


def _store_with_listing(visibility):
    """Build a fresh Marketplace facade + complete the create_listing flow."""
    from publishing_epub_tts.quality import (
        ABTest,
        ABTestStore,
        Marketplace,
        MarketplaceStore,
        Visibility,
    )

    ab_store = ABTestStore(db_path=":memory:")
    listing_store = MarketplaceStore.in_memory()
    privacy = __import__(
        "publishing_epub_tts.quality.privacy", fromlist=["PrivacyControl"]
    ).PrivacyControl(audit_fn=None)
    marketplace = Marketplace(
        store=ab_store,
        listing_store=listing_store,
        privacy=privacy,
    )
    test = ABTest(
        name="market_test",
        voice_a="alice",
        voice_b="bob",
        chapter_pairs=[(f"c_a_{i}", f"c_b_{i}") for i in range(3)],
        metric="mos",
        target_renders=3,
    )
    test_id = ab_store.record_test(test)
    listing = marketplace.create_listing(
        owner_tenant_id="acme",
        ab_test_id=test_id,
        visibility=visibility,
        mos_score=4.2,
        voice_a_id="alice",
        voice_b_id="bob",
        winner="A",
        p_value=0.01,
        effect_size=0.8,
    )
    return marketplace, listing, ab_store


def test_marketplace_listing_owner_always_visible():
    """The owner tenant always sees their listing, regardless of visibility.

    Even when a private listing has zero opt-ins, ``list_test`` must
    return the row for the owner — that's the "owner always visible"
    contract documented in spec §1.
    """
    from publishing_epub_tts.quality import Visibility

    marketplace, listing, _ = _store_with_listing(Visibility.PRIVATE)
    fetched = marketplace.list_test(
        listing.ab_test_id,
        viewer_tenant_id="acme",
    )
    assert fetched is not None
    assert fetched.id == listing.id
    assert fetched.owner_tenant_id == "acme"
    assert fetched.visibility == Visibility.PRIVATE


def test_marketplace_anonymization_strips_tenant_id():
    """``PrivacyControl.redact_pii`` must replace the owner tenant id
    with a salted hash when visibility is ``ANONYMIZED_PUBLIC``.

    The ``ANONYMIZED_PUBLIC`` rows still expose metadata (``voice_*``,
    MOS scores) but the owner tenant is never disclosed.
    """
    from publishing_epub_tts.quality import Visibility
    from publishing_epub_tts.quality.privacy import (
        PrivacyControl,
        hash_owner_tenant,
    )

    marketplace, listing, _ = _store_with_listing(Visibility.ANONYMIZED_PUBLIC)
    privacy = PrivacyControl(audit_fn=None)
    redacted = privacy.redact_pii(listing)
    assert redacted["owner_tenant_id"] is None
    assert redacted["owner_alias"].startswith("mf.v1.")
    assert "acme" not in redacted["owner_alias"]
    # Sanity-check the alias is reproducible under the same salt.
    assert redacted["owner_alias"] == hash_owner_tenant(
        "acme", privacy.salt
    )
    # Voices + MOS stay visible (the marketplace value-prop).
    assert redacted["voice_a_id"] == "alice"
    assert redacted["voice_b_id"] == "bob"
    assert float(redacted["mos_score"]) == pytest.approx(4.2, abs=1e-6)
    assert redacted["anonymized"] is True


def test_marketplace_opt_in_required_for_anonymized_public():
    """A non-owner needs to opt in before they see an
    ``ANONYMIZED_PUBLIC`` listing.

    Before opt-in, :meth:`Marketplace.list_test` denies the viewer
    (returns ``None``). After the owner flips visibility to
    ``ANONYMIZED_PUBLIC`` and registers the viewer's opt-in, the
    same viewer can see the listing — provided the k-anonymity
    threshold is met by adding more opted-in tenants (5+).
    """
    from publishing_epub_tts.quality import Visibility

    marketplace, listing, _ = _store_with_listing(Visibility.PRIVATE)
    # Step 1 — non-owner before opt-in: should be denied.
    pre = marketplace.list_test(
        listing.ab_test_id,
        viewer_tenant_id="beta",
        visibility=Visibility.ANONYMIZED_PUBLIC,
    )
    assert pre is None, "non-owner must not see a private listing"

    # Step 2 — owner opts in.
    updated = marketplace.opt_in("acme", listing.ab_test_id)
    assert updated.visibility == Visibility.ANONYMIZED_PUBLIC

    # Step 3 — single viewer (k-anonymity unmet): list_test still
    # returns None because the marketplace also applies the
    # ≥5-opt-ins gate in list_test/search.
    sole = marketplace.list_test(
        listing.ab_test_id,
        viewer_tenant_id="beta",
        visibility=Visibility.ANONYMIZED_PUBLIC,
    )
    assert sole is None, "k-anonymity threshold k>=5 must block until met"

    # Step 4 — top up the opt-ins to clear the gate (helpers + beta).
    for i in range(4):
        marketplace.listing_store.record_view(listing.id, f"helper-{i}")
    # Beta itself needs to record its own view (opt-in is per-viewer).
    marketplace.listing_store.record_view(listing.id, "beta")

    visible = marketplace.list_test(
        listing.ab_test_id,
        viewer_tenant_id="beta",
        visibility=Visibility.ANONYMIZED_PUBLIC,
    )
    assert visible is not None
    assert visible.id == listing.id


def test_marketplace_privacy_control_can_view():
    """``PrivacyControl.can_view`` enforces the visibility ladder.

    * PRIVATE → only the owner.
    * ANONYMIZED_PUBLIC → owner + opted-in viewers.
    * ATTRIBUTED_PUBLIC → everyone.
    """
    from publishing_epub_tts.quality import Visibility
    from publishing_epub_tts.quality.privacy import PrivacyControl

    privacy = PrivacyControl(audit_fn=None)

    # Build three listings, one per visibility, all owned by ``acme``.
    from publishing_epub_tts.quality import (
        ABTestStore,
        Marketplace,
        MarketplaceStore,
    )

    ab_store = ABTestStore(db_path=":memory:")
    listing_store = MarketplaceStore.in_memory()
    marketplace = Marketplace(
        store=ab_store, listing_store=listing_store, privacy=privacy,
    )

    priv_listing = marketplace.create_listing(
        owner_tenant_id="acme",
        ab_test_id="abt-private",
        visibility=Visibility.PRIVATE,
        mos_score=4.0,
        voice_a_id="alice",
        voice_b_id="bob",
    )
    anon_listing = marketplace.create_listing(
        owner_tenant_id="acme",
        ab_test_id="abt-anon",
        visibility=Visibility.ANONYMIZED_PUBLIC,
        mos_score=4.1,
        voice_a_id="alice",
        voice_b_id="bob",
    )
    attr_listing = marketplace.create_listing(
        owner_tenant_id="acme",
        ab_test_id="abt-attr",
        visibility=Visibility.ATTRIBUTED_PUBLIC,
        mos_score=4.2,
        voice_a_id="alice",
        voice_b_id="bob",
    )

    # PRIVATE — only owner sees.
    assert privacy.can_view(priv_listing, "acme")
    assert not privacy.can_view(priv_listing, "beta")
    assert not privacy.can_view(priv_listing, "gamma")

    # ANONYMIZED_PUBLIC — owner always; viewer needs an opt-in row.
    assert privacy.can_view(anon_listing, "acme")
    assert not privacy.can_view(anon_listing, "beta", opted_in=[])
    assert privacy.can_view(anon_listing, "beta", opted_in=["beta"])
    assert privacy.can_view(anon_listing, "gamma", opted_in=["beta", "gamma"])

    # ATTRIBUTED_PUBLIC — everyone (enterprise feature).
    assert privacy.can_view(attr_listing, "acme")
    assert privacy.can_view(attr_listing, "beta")
    assert privacy.can_view(attr_listing, "gamma")
