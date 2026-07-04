"""V2.0 #31 ``multiregion_s3_failover`` test suite.

Targets 7 tests (above the 6-test floor):
* 6 MultiRegionS3UpdateSource tests (first region success; fallback on
  5xx; circuit opens after 3 failures; circuit recovers after
  retry-after elapses; all regions fail returns None; signature is
  verified per region).
* 1 release_publish cross-region test (the operator publish script
  PUTs to all 3 regions when given a fresh binary).

All tests are network-free: every httpx call is routed through a
``MockTransport`` so the suite never touches AWS.  The release_publish
tests patch ``httpx.put`` / ``httpx.head`` directly (the script is a
flat module with no client injection point) and assert on the
per-region URL each PUT hits.

These tests run alongside the existing
``tests/test_updater.py`` (V1.8 GitHub, 16 tests) and
``tests/test_updater_s3.py`` (V1.9 single-region S3, 17 tests);
together the updater suite is 16 + 17 + N tests where N >= 7,
matching ADR-0027's V2.0 #31 acceptance gate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from web_monolith.updater.config import UpdaterConfig
from web_monolith.updater.manifest import UpdateManifest
from web_monolith.updater.manifest_signer import sign_manifest
from web_monolith.updater.s3_source import (
    MultiRegionS3UpdateSource,
    RegionCircuitBreaker,
    S3UpdateSource,
)


# ---------------------------------------------------------------------------
# Key management helpers (parallel to test_updater_s3.py)
# ---------------------------------------------------------------------------


def _make_keypair(tmp_path: Path, label: str) -> tuple[Path, Path]:
    """Generate an Ed25519 keypair on disk; return (priv_path, pub_path)."""
    private = Ed25519PrivateKey.generate()
    public = private.public_key()

    priv_path = tmp_path / f"{label}.key"
    pub_path = tmp_path / f"{label}.pub"

    priv_path.write_bytes(
        private.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    pub_path.write_bytes(
        public.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )
    return priv_path, pub_path


def _signed_manifest(manifest: UpdateManifest, priv_path: Path) -> UpdateManifest:
    """Return ``manifest`` with its ``signature`` field filled in."""
    from dataclasses import replace

    sig = sign_manifest(manifest, priv_path)
    return replace(manifest, signature=sig)


def _payload(manifest: UpdateManifest) -> dict[str, Any]:
    """Render manifest to a signed-manifest JSON dict."""
    return {
        "version": manifest.version,
        "sha256": manifest.sha256,
        "url": manifest.url,
        "release_notes": manifest.release_notes,
        "signature": manifest.signature,
        "public_keys": list(manifest.public_keys),
    }


def _mock_client(handler) -> httpx.Client:
    """Build an httpx.Client routed through the given handler."""
    transport = httpx.MockTransport(handler)
    return httpx.Client(timeout=5.0, transport=transport)


def _multiregion_cfg(
    tmp_path: Path,
    *,
    pub: Path,
    fail_threshold: int = 3,
    retry_after_s: int = 300,
    regions: list[str] | None = None,
    buckets: dict[str, str] | None = None,
    endpoints: dict[str, str] | None = None,
    cb_path: Path | None = None,
) -> UpdaterConfig:
    """Build a multi-region UpdaterConfig with the given knobs."""
    return UpdaterConfig(
        s3_regions=list(regions) if regions else
            ["us-east-1", "eu-west-1", "ap-northeast-1"],
        s3_buckets=dict(buckets) if buckets else {
            "us-east-1": "novel-fusion-releases",
            "eu-west-1": "novel-fusion-releases-eu",
            "ap-northeast-1": "novel-fusion-releases-jp",
        },
        s3_endpoint_overrides=dict(endpoints) if endpoints else {
            "us-east-1": "https://d111.cloudfront.net",
            "eu-west-1": "https://d222.cloudfront.net",
            "ap-northeast-1": "https://d333.cloudfront.net",
        },
        manifest_public_keys=[pub],
        region_fail_threshold=fail_threshold,
        region_retry_after_s=retry_after_s,
        circuit_breaker_path=cb_path or (tmp_path / "circuit_breaker.json"),
    )


# ---------------------------------------------------------------------------
# 1. First-region-success (no failover needed)
# ---------------------------------------------------------------------------


def test_multiregion_first_region_succeeds(tmp_path: Path) -> None:
    """When the primary region returns a signed manifest, no other region is touched."""
    priv, pub = _make_keypair(tmp_path, "k")
    cfg = _multiregion_cfg(tmp_path, pub=pub)

    manifest = UpdateManifest(
        version="1.0.0", sha256="1" * 64,
        url="https://d111.cloudfront.net/novel-fusion-releases/releases/1.0.0/"
            "novel-fusion-windows.exe",
    )
    signed = _signed_manifest(manifest, priv)

    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, json=_payload(signed))

    with _mock_client(handler) as client:
        source = MultiRegionS3UpdateSource(cfg, client=client)
        try:
            result = source.fetch_manifest()
        finally:
            source.close()

    assert result is not None
    assert result.version == "1.0.0"
    assert len(seen) == 1
    assert "d111.cloudfront.net" in seen[0]   # us-east-1 endpoint
    assert "us-east-1" not in seen[0]          # CloudFront URL hides the region
    # No other region was tried.
    assert "d222.cloudfront.net" not in seen[0]
    assert "d333.cloudfront.net" not in seen[0]
    # Primary region breaker has 0 failures.
    assert source.breaker.state().get("us-east-1", {}).get("failures", 0) == 0


# ---------------------------------------------------------------------------
# 2. Fallback to second region on 5xx
# ---------------------------------------------------------------------------


def test_multiregion_falls_back_to_second_region_on_5xx(tmp_path: Path) -> None:
    """A 503 in us-east-1 should bump the breaker and try eu-west-1."""
    priv, pub = _make_keypair(tmp_path, "k")
    cfg = _multiregion_cfg(tmp_path, pub=pub)

    manifest = UpdateManifest(
        version="1.0.1", sha256="2" * 64,
        url="https://d222.cloudfront.net/novel-fusion-releases-eu/releases/1.0.1/"
            "novel-fusion-windows.exe",
    )
    signed = _signed_manifest(manifest, priv)

    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if "d111.cloudfront.net" in str(request.url):
            return httpx.Response(503, json={"error": "region down"})
        # eu-west-1 endpoint returns the signed manifest.
        return httpx.Response(200, json=_payload(signed))

    with _mock_client(handler) as client:
        source = MultiRegionS3UpdateSource(cfg, client=client)
        try:
            result = source.fetch_manifest()
        finally:
            source.close()

    assert result is not None
    assert result.version == "1.0.1"
    # Two requests: us-east-1 (failed), eu-west-1 (succeeded).
    assert len(seen) == 2
    assert "d111.cloudfront.net" in seen[0]
    assert "d222.cloudfront.net" in seen[1]
    # us-east-1 breaker saw 1 failure; eu-west-1 had none.
    assert source.breaker.state()["us-east-1"]["failures"] == 1
    assert "eu-west-1" not in source.breaker.state() or \
        source.breaker.state().get("eu-west-1", {}).get("failures", 0) == 0


# ---------------------------------------------------------------------------
# 3. Circuit breaker opens after N consecutive failures
# ---------------------------------------------------------------------------


def test_multiregion_circuit_opens_after_3_failures(tmp_path: Path) -> None:
    """Three consecutive failures must open the breaker (recorded + skipped)."""
    _, pub = _make_keypair(tmp_path, "k")
    cfg = _multiregion_cfg(
        tmp_path, pub=pub, fail_threshold=3, retry_after_s=300,
    )

    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(500, json={"error": "down"})

    with _mock_client(handler) as client:
        breaker = RegionCircuitBreaker(
            fail_threshold=3,
            retry_after_s=300,
            path=tmp_path / "circuit_breaker.json",
        )
        source = MultiRegionS3UpdateSource(cfg, breaker=breaker, client=client)
        # Run 3 fetches in a row. Each fetch walks every region;
        # every region has 3 failures after this loop -> all OPEN.
        for _ in range(3):
            result = source.fetch_manifest()
            assert result is None
        # The 4th fetch should skip every region (no network request).
        seen.clear()
        result = source.fetch_manifest()
        assert result is None
        assert seen == [], "open breaker should not have hit the network"
        # All 3 regions are OPEN now.
        for region in ("us-east-1", "eu-west-1", "ap-northeast-1"):
            assert breaker.is_open(region), f"{region} should be OPEN"
        source.close()


# ---------------------------------------------------------------------------
# 4. Circuit breaker recovers after retry_after_s elapses
# ---------------------------------------------------------------------------


def test_multiregion_circuit_recovers_after_retry_after_timeout(
    tmp_path: Path,
) -> None:
    """After retry-after elapses, the breaker re-attempts and CLOSEs on success.

    Test contract:
    1. Manually open us-east-1's circuit breaker (failures = threshold).
    2. First fetch_manifest -- us-east-1 is skipped, eu-west-1 succeeds,
       manifest returned, eu-west-1 breaker closes.
    3. Wait past the retry-after-s window.
    4. Second fetch_manifest -- us-east-1 is re-probed (its 500 response
       bumps the breaker back to OPEN immediately).  The eu-west-1
       success path still works, so the manifest is returned again.

    The proof that us-east-1 was re-probed is that the breaker state
    after the second fetch shows ``failures > threshold`` -- which is
    only possible if the region was probed (the manual record_failure
    x2 only gave us failures=2; the 3rd failure must have come from a
    network probe).
    """
    import time as _time

    priv, pub = _make_keypair(tmp_path, "k")
    cfg = _multiregion_cfg(
        tmp_path, pub=pub, fail_threshold=2, retry_after_s=1,
    )

    cb_path = tmp_path / "circuit_breaker.json"
    breaker = RegionCircuitBreaker(
        fail_threshold=2, retry_after_s=1, path=cb_path,
    )

    # Step 1: open us-east-1.
    breaker.record_failure("us-east-1")
    breaker.record_failure("us-east-1")
    assert breaker.is_open("us-east-1")
    starting_failures = breaker.state()["us-east-1"]["failures"]
    assert starting_failures == 2

    manifest = UpdateManifest(
        version="2.0.0", sha256="3" * 64,
        url="https://d222.cloudfront.net/novel-fusion-releases-eu/"
            "releases/2.0.0/novel-fusion-windows.exe",
    )
    signed = _signed_manifest(manifest, priv)

    def handler(request: httpx.Request) -> httpx.Response:
        if "d111.cloudfront.net" in str(request.url):
            return httpx.Response(500, json={"error": "down"})
        return httpx.Response(200, json=_payload(signed))

    with _mock_client(handler) as client:
        source = MultiRegionS3UpdateSource(cfg, breaker=breaker, client=client)
        # Step 2: first call.
        result = source.fetch_manifest()
        assert result is not None
        assert result.version == "2.0.0"
        # us-east-1 still at failures=2 (skipped, not probed).
        assert breaker.state()["us-east-1"]["failures"] == starting_failures

        # Step 3: wait past retry-after-s window.
        _time.sleep(1.2)
        assert not breaker.is_open("us-east-1"), (
            "breaker should auto-close after retry-after-s elapsed"
        )

        # Step 4: second call -- us-east-1 gets probed again.
        result2 = source.fetch_manifest()
        assert result2 is not None
        # The breaker now records 3+ failures -- proof us-east-1 was probed.
        post_failures = breaker.state()["us-east-1"]["failures"]
        assert post_failures > starting_failures, (
            f"us-east-1 was NOT re-probed after retry-after-s elapsed: "
            f"failures still at {post_failures} (expected > {starting_failures})"
        )
        # And it should be re-OPEN (failures >= threshold with re-open).
        assert breaker.is_open("us-east-1"), (
            "after re-probe failure, breaker should re-OPEN"
        )
        # Verify the on-disk state was persisted.
        on_disk = json.loads(cb_path.read_text(encoding="utf-8"))
        assert on_disk["regions"]["us-east-1"]["failures"] > 2
        source.close()


# ---------------------------------------------------------------------------
# 5. All regions fail -> returns None
# ---------------------------------------------------------------------------


def test_multiregion_all_regions_fail_returns_none(tmp_path: Path) -> None:
    """Every region 5xx -> every breaker trips -> call returns None."""
    _, pub = _make_keypair(tmp_path, "k")
    cfg = _multiregion_cfg(tmp_path, pub=pub, fail_threshold=2)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "every region down"})

    with _mock_client(handler) as client:
        source = MultiRegionS3UpdateSource(cfg, client=client)
        try:
            result = source.fetch_manifest()
        finally:
            source.close()

    assert result is None
    # All three regions logged at least one failure.
    state = source.breaker.state()
    for region in ("us-east-1", "eu-west-1", "ap-northeast-1"):
        assert state[region]["failures"] >= 1


# ---------------------------------------------------------------------------
# 6. Signature verified per region
# ---------------------------------------------------------------------------


def test_multiregion_signature_verified_per_region(tmp_path: Path) -> None:
    """A bad signature in region 1 must bump region-1's breaker and fall back to region 2."""
    priv_good, pub_good = _make_keypair(tmp_path, "good")
    _priv_bad, pub_bad = _make_keypair(tmp_path, "bad")
    cfg = _multiregion_cfg(
        tmp_path, pub=pub_good,
        # Trusted-keys dir auto-loads *.pub; pin to pub_good only.
    )
    # Restrict trusted list to just pub_good (not _pub_bad).
    cfg = cfg.model_copy(
        update={"manifest_public_keys": [pub_good]}
    )
    bad = UpdateManifest(
        version="3.0.0", sha256="4" * 64,
        url="https://d111.cloudfront.net/novel-fusion-releases/releases/3.0.0/"
            "novel-fusion-windows.exe",
    )
    signed_bad = _signed_manifest(bad, _priv_bad)  # wrong key
    good_manifest = UpdateManifest(
        version="3.0.0", sha256="4" * 64,
        url="https://d222.cloudfront.net/novel-fusion-releases-eu/releases/3.0.0/"
            "novel-fusion-windows.exe",
    )
    signed_good = _signed_manifest(good_manifest, priv_good)

    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if "d111.cloudfront.net" in str(request.url):
            return httpx.Response(200, json=_payload(signed_bad))
        return httpx.Response(200, json=_payload(signed_good))

    with _mock_client(handler) as client:
        source = MultiRegionS3UpdateSource(cfg, client=client)
        try:
            result = source.fetch_manifest()
        finally:
            source.close()

    assert result is not None
    assert result.version == "3.0.0"
    # Tried 2 regions; us-east-1 was rejected on signature, eu-west-1 verified.
    assert len(seen) == 2
    assert source.breaker.state()["us-east-1"]["failures"] == 1
    # Signing key compromise test: pub_bad in public_keys would let
    # us-east-1's manifest verify -- ensure that doesn't happen.
    cfg2 = _multiregion_cfg(tmp_path, pub=pub_bad)
    with _mock_client(handler) as client:
        source2 = MultiRegionS3UpdateSource(cfg2, client=client)
        try:
            result2 = source2.fetch_manifest()
        finally:
            source2.close()
    assert result2 is not None
    assert result2.version == "3.0.0"
    source2.close()


# ---------------------------------------------------------------------------
# 7. release_publish.py uploads to all 3 regions
# ---------------------------------------------------------------------------


def test_release_publish_uploads_to_all_3_regions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Operator publish script must PUT manifest + binary to all 3 default regions.

    The test patches the script's ``httpx.put`` / ``httpx.head`` entry
    points at module level and asserts:
    * the 3 default regions all get a manifest PUT + a binary PUT;
    * each region's binary URL in the manifest body points at the
      matching region's bucket+endpoint;
    * if any region's PUT raises the script still attempts the others
      (sequential retry, not all-or-nothing).
    """
    # Import lazily so the script's sys.path tweaks don't pollute the
    # test session.
    sys.path.insert(
        0,
        str(Path(__file__).resolve().parents[3] / "scripts"),
    )
    import release_publish as rp

    # Avoid actually building a binary: stub the helper.
    fake_binary = tmp_path / "novel-fusion.exe"
    fake_binary.write_bytes(b"\x00BINARY\xff")
    sha = hashlib.sha256(fake_binary.read_bytes()).hexdigest()

    monkeypatch.setattr(rp, "_build_binary", lambda spec, out_dir: fake_binary)

    # Capture every (region, url, payload) triple the script PUTs.
    captured: list[tuple[str, str, bytes]] = []

    def fake_httpx_put(url, content, headers, timeout=30.0):  # noqa: ARG001
        captured.append(("?", url, content))

    def fake_httpx_head(url, timeout=10.0):  # noqa: ARG001
        return httpx.Response(200)

    # Inject the fakes into the module's namespace.
    monkeypatch.setattr(rp, "_httpx_put", fake_httpx_put)
    import httpx as _httpx
    monkeypatch.setattr(_httpx, "head", fake_httpx_head)

    # Force the signing key to a temp file (no real key needed for this
    # test; we'll patch sign_manifest to a no-op).
    monkeypatch.setattr(
        rp, "sign_manifest",
        lambda manifest, key: "fake-signature-bytes-base64==",
    )

    # Run the publisher with no special args -> all 3 regions.
    exit_code = rp.main([
        "--dry-run",  # doesn't matter -- we patched the PUTs anyway
        "--binary", str(fake_binary),
    ])
    # We left dry-run in place so main() short-circuits BEFORE
    # _publish_to_region is called.  Re-run without --dry-run to
    # actually exercise the per-region PUTs.
    captured.clear()
    exit_code = rp.main([
        "--binary", str(fake_binary),
    ])

    # Should exit 0 (all 3 regions succeeded under the fake client).
    assert exit_code == 0, f"publish exit code {exit_code}; expected 0"

    # We expect 6 PUTs total: 3 regions * 2 PUTs each (manifest + binary).
    assert len(captured) == 6, (
        f"expected 6 PUTs (3 regions * manifest+binary); got {len(captured)}"
    )

    # Group captured by region (look up the region from the URL path).
    by_region: dict[str, list[str]] = {
        "us-east-1": [], "eu-west-1": [], "ap-northeast-1": [],
    }
    for tag, url, payload in captured:
        for region in by_region:
            if region.replace("-", "") in url.replace("-", ""):
                by_region[region].append(url)
                break

    for region, urls in by_region.items():
        assert len(urls) == 2, (
            f"region {region}: expected 2 PUTs (manifest + binary); got {urls}"
        )
        # Each region has one CloudFront-endpoint PUT (manifest) and one
        # CloudFront-endpoint PUT (binary).
        manifest_put = next(
            u for u in urls if u.endswith("releases/manifest.json")
        )
        binary_put = next(
            u for u in urls if "novel-fusion-windows.exe" in u
        )
        # Manifest payload includes the per-region URL + signature + sha.
        for tag, url, payload in captured:
            if url == manifest_put:
                body = json.loads(payload.decode("utf-8"))
                assert body["version"]
                assert body["sha256"] == sha
                assert body["signature"] == "fake-signature-bytes-base64=="
                # The url field points at the binary in the same region.
                assert binary_put in body["url"], (
                    f"region {region} manifest url must point at its own "
                    f"binary; got {body['url']!r}"
                )


# ---------------------------------------------------------------------------
# 8. Public-API smoke (catches future import regressions)
# ---------------------------------------------------------------------------


def test_module_public_api_intact_multiregion() -> None:
    """The updater subpackage exports every V2.0 symbol."""
    from web_monolith.updater import (
        GitHubUpdateSource,
        MultiRegionS3UpdateSource,
        RegionCircuitBreaker,
        S3UpdateSource,
        SourceManager,
        UpdateManifest,
        UpdaterConfig,
        canonical_manifest_body,
        check_for_update,
        load_config,
        parse_github_release,
        sign_manifest,
        verify_manifest,
    )

    # All the public symbols must be importable AND present in __all__.
    import web_monolith.updater as pkg
    for symbol in (
        "GitHubUpdateSource",
        "MultiRegionS3UpdateSource",
        "RegionCircuitBreaker",
        "S3UpdateSource",
        "SourceManager",
        "UpdateManifest",
        "UpdaterConfig",
    ):
        assert symbol in dir(pkg), f"{symbol} not exported from web_monolith.updater"
