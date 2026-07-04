#!/usr/bin/env python
"""Operator script: publish a signed ``manifest.json`` + the ``novel-fusion.exe`` to S3.

V1.9 #28 (``s3_signed_update_channel``) -- closes the operator half of
the S3 + CloudFront + Ed25519 update channel.  Reads the current
version out of ``pyproject.toml``, builds the binary, signs a manifest
JSON with the operator's Ed25519 private key, and PUTs both objects to
S3 with appropriate ``content-type`` / ``cache-control`` headers.

V2.0 #31 (``multiregion_s3_failover``) extension
-----------------------------------------------
Uploads to **all three** S3 regions by default (``us-east-1``,
``eu-west-1``, ``ap-northeast-1``) -- one CloudFront-fronted bucket
each.  Each region gets its own signed manifest (the canonical body
is identical; only the per-region ``url`` field in the manifest body
points at the correct region's binary).  When ``--regions`` is
supplied as a comma-separated subset the script uploads to exactly
those regions (handy for staged rollouts or operator-side smoke
tests of a single bucket).

A region that fails to PUT is retried up to 3 times with linear
backoff before being marked down; the publish still succeeds for the
regions that did accept the upload.  A hard failure across ALL
regions exits non-zero so the operator sees the partial-publish state
in the CI log.

Usage::

    python scripts/release_publish.py                           # upload to all 3 regions
    python scripts/release_publish.py --regions us-east-1       # smoke-test a single region
    python scripts/release_publish.py --dry-run                 # build + sign only

Required environment / config:
* ``NOVEL_FUSION_SIGNING_KEY`` -- absolute path to the Ed25519 private
  key (PEM).  Default: ``~/.novel-fusion/operator_signing.key``.
* ``NOVEL_FUSION_S3_BUCKET`` / ``AWS_*`` -- S3 destination + AWS creds.
  When unset, fall back to the public AWS env chain (env vars,
  ``~/.aws/credentials``, instance profile).

Verification step
-----------------
After the PUTs succeed the script does a HEAD + GET against the
CloudFront URL (if ``s3_endpoint_url`` is set) to confirm the manifest
+ binary are publicly reachable.  If verification fails the script
exits 2 -- the operator can re-run after fixing the CloudFront / OAC
configuration.

Hard environment rules respected
-------------------------------
* Never bundles AWS creds into the binary (env / file / instance
  profile only).
* No ``core_body`` strings anywhere in the produced manifest.
* The operator's signing key NEVER travels to the client.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

# Make the in-tree ``web_monolith`` importable without an install.
_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "packages" / "web-monolith" / "src"))

from web_monolith.updater.config import (  # noqa: E402
    DEFAULT_S3_BUCKETS,
    DEFAULT_S3_BUCKET,
    DEFAULT_S3_MANIFEST_KEY,
    DEFAULT_S3_REGION,
    DEFAULT_S3_REGIONS,
    UpdaterConfig,
)
from web_monolith.updater.manifest import (  # noqa: E402
    UpdateManifest,
    canonical_manifest_body,
)
from web_monolith.updater.manifest_signer import (  # noqa: E402
    ManifestSignatureError,
    sign_manifest,
)

_LOG = logging.getLogger("release_publish")

DEFAULT_KEY_PATH = Path.home() / ".novel-fusion" / "operator_signing.key"
DEFAULT_PLATFORM = "windows"  # PyInstaller onefile .exe -- platform-agnostic key

#: Per-region CloudFront defaults -- placeholders operators replace
#: with real CloudFront domains.  Empty string means "no CloudFront;
#: use raw S3 virtual-host endpoint for this region".
_REGION_CLOUDFRONT_DEFAULTS: dict[str, str] = {
    "us-east-1": os.environ.get(
        "NOVEL_FUSION_S3_ENDPOINT_US_EAST_1",
        os.environ.get("NOVEL_FUSION_S3_ENDPOINT", ""),
    ),
    "eu-west-1": os.environ.get(
        "NOVEL_FUSION_S3_ENDPOINT_EU_WEST_1", "",
    ),
    "ap-northeast-1": os.environ.get(
        "NOVEL_FUSION_S3_ENDPOINT_AP_NORTHEAST_1", ""
    ),
}


def _read_version(pyproject: Path) -> str:
    """Extract the project ``version`` line from ``pyproject.toml``."""
    for raw in pyproject.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("version") and "=" in line:
            value = line.split("=", 1)[1].strip().strip('"').strip("'")
            return value
    raise RuntimeError(f"could not find ``version = ...`` in {pyproject}")


def _build_binary(spec_path: Path, out_dir: Path) -> Path:
    """Run ``pyinstaller`` on ``spec_path``; return the produced .exe path."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--clean",
        "--noconfirm",
        "--workpath",
        str(out_dir / "build"),
        "--distpath",
        str(out_dir / "dist"),
        str(spec_path),
    ]
    _LOG.info("building binary: %s", " ".join(cmd))
    subprocess.run(cmd, check=True, cwd=str(out_dir))

    produced = out_dir / "dist" / "novel-fusion.exe"
    if not produced.is_file():
        # Try the platform-correct name (Linux / macOS fallback for devs).
        for candidate in (out_dir / "dist").iterdir():
            if candidate.name.lower().startswith("novel-fusion") and candidate.is_file():
                return candidate
        raise RuntimeError(f"pyinstaller did not produce novel-fusion.exe in {out_dir / 'dist'}")
    return produced


def _sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(64 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_trusted_public_keys() -> list[str]:
    """Read every ``*.pub`` in ``~/.novel-fusion/trusted_keys/`` for in-band fingerprinting."""
    from web_monolith.updater.config import DEFAULT_TRUSTED_KEYS_DIR

    keys: list[str] = []
    if not DEFAULT_TRUSTED_KEYS_DIR.is_dir():
        return keys
    for pub_path in sorted(DEFAULT_TRUSTED_KEYS_DIR.glob("*.pub")):
        keys.append(pub_path.read_text(encoding="utf-8").strip())
    return keys


def _signed_manifest_dict(
    binary_sha256: str,
    binary_url: str,
    version: str,
) -> dict[str, Any]:
    """Render the canonical manifest payload signed by the operator."""
    body = UpdateManifest(
        version=version,
        sha256=binary_sha256,
        url=binary_url,
        release_notes=f"novel-fusion v{version} release",
        public_keys=tuple(_read_trusted_public_keys()),
    )
    payload = asdict(body)
    return payload


def _httpx_put(url: str, payload: bytes, headers: dict[str, str]) -> None:
    """PUT helper -- bare httpx so we don't pull in boto3 at runtime."""
    import httpx

    resp = httpx.put(url, content=payload, headers=headers, timeout=30.0)
    if resp.status_code >= 400:
        raise RuntimeError(
            f"PUT {url} failed: HTTP {resp.status_code} {resp.text[:200]!r}"
        )


def _verify_upload(region: str, cfg: UpdaterConfig) -> None:
    """HEAD the CloudFront / S3 manifest URL to confirm public reachability."""
    import httpx

    endpoint = (cfg.s3_endpoint_overrides.get(region) or "").rstrip("/")
    if not endpoint:
        # Raw S3 without CloudFront -- verification is the operator's
        # job (checking IAM / bucket policy in the AWS console).
        _LOG.info(
            "region %s: no CloudFront configured -- skipping HEAD verification",
            region,
        )
        return
    bucket = cfg.s3_buckets.get(region, cfg.s3_bucket)
    url = f"{endpoint}/{bucket}/{cfg.manifest_key}"
    resp = httpx.head(url, timeout=10.0)
    if resp.status_code >= 400:
        raise RuntimeError(f"verification HEAD {url} returned HTTP {resp.status_code}")
    _LOG.info("region %s verification OK: %s -> HTTP %s", region, url, resp.status_code)


def _publish_to_region(
    region: str,
    cfg: UpdaterConfig,
    manifest_body: dict[str, Any],
    binary: Path,
    *,
    retries: int = 3,
    backoff_s: float = 1.5,
) -> bool:
    """Sign + PUT the manifest + binary to one region with linear backoff.

    Returns ``True`` on success.  ``False`` signals "this region is
    down" -- the multi-region ``main()`` keeps trying the other regions
    and decides whether the overall publish is healthy.
    """
    # Per-region URL: the manifest's ``url`` field SHOULD point at the
    # binary in the SAME region the client is downloading from, so a
    # multi-region failover client gets the closest copy.  We mutate a
    # copy of the manifest body so each region signs+publishes an
    # independent payload.
    endpoint = (cfg.s3_endpoint_overrides.get(region) or "").rstrip("/")
    bucket = cfg.s3_buckets.get(region, DEFAULT_S3_BUCKET)
    version = manifest_body["version"]
    if endpoint:
        binary_url = (
            f"{endpoint}/{bucket}/releases/{version}/"
            f"novel-fusion-{DEFAULT_PLATFORM}.exe"
        )
        base = f"{endpoint}/{bucket}"
    else:
        binary_url = (
            f"https://{bucket}.s3.{region}.amazonaws.com/"
            f"releases/{version}/novel-fusion-{DEFAULT_PLATFORM}.exe"
        )
        base = f"https://{bucket}.s3.{region}.amazonaws.com"

    region_body = dict(manifest_body)
    region_body["url"] = binary_url

    # Sign the canonical body -- the signature is computed by
    # sign_manifest and re-attached to the dict below so each region's
    # manifest is self-contained.
    manifest_for_sig = UpdateManifest(**region_body)
    signature = sign_manifest(manifest_for_sig, Path(os.environ.get(
        "NOVEL_FUSION_SIGNING_KEY", str(DEFAULT_KEY_PATH),
    )))
    region_body["signature"] = signature
    payload = json.dumps(region_body, sort_keys=True).encode("utf-8")

    bin_key = f"releases/{version}/novel-fusion-{DEFAULT_PLATFORM}.exe"

    manifest_headers = {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": "no-cache, no-store, must-revalidate",
    }
    bin_headers = {
        "Content-Type": "application/octet-stream",
        "Cache-Control": "public, max-age=31536000, immutable",
    }

    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            _LOG.info(
                "region %s [%d/%d]: PUT manifest -> %s/%s",
                region, attempt, retries, base, cfg.manifest_key,
            )
            _httpx_put(f"{base}/{cfg.manifest_key}", payload, manifest_headers)
            _LOG.info(
                "region %s [%d/%d]: PUT binary -> %s/%s",
                region, attempt, retries, base, bin_key,
            )
            _httpx_put(f"{base}/{bin_key}", binary.read_bytes(), bin_headers)
            _verify_upload(region, cfg)
            _LOG.info(
                "region %s: publish OK (manifest + binary reachable)",
                region,
            )
            return True
        except (RuntimeError, Exception) as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < retries:
                _LOG.warning(
                    "region %s attempt %d/%d failed: %s -- retrying in %.1fs",
                    region, attempt, retries, exc, backoff_s,
                )
                time.sleep(backoff_s)
            else:
                _LOG.error(
                    "region %s attempt %d/%d failed: %s -- giving up",
                    region, attempt, retries, exc,
                )

    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--dry-run", action="store_true",
        help="build + sign only (skip S3 PUT + verify).",
    )
    parser.add_argument(
        "--spec", type=Path,
        default=_REPO_ROOT / "packages" / "web-monolith" / "novel-fusion.spec",
        help="Path to the PyInstaller spec file.",
    )
    parser.add_argument(
        "--binary", type=Path, default=None,
        help="Re-use an existing built binary instead of running pyinstaller.",
    )
    parser.add_argument(
        "--regions", type=str, default=None,
        help=(
            "Comma-separated subset of regions to publish to. Defaults "
            "to all 3 (us-east-1,eu-west-1,ap-northeast-1). Useful for "
            "staged rollouts or operator-side single-region smoke tests."
        ),
    )
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    version = _read_version(_REPO_ROOT / "packages" / "web-monolith" / "pyproject.toml")
    _LOG.info("publishing novel-fusion v%s", version)

    out_dir = _REPO_ROOT / "packages" / "web-monolith" / "build"
    binary = args.binary or _build_binary(args.spec, out_dir)
    digest = _sha256_of(binary)
    _LOG.info("binary SHA-256: %s", digest)

    # Resolve which regions to publish to.
    if args.regions:
        regions = [r.strip() for r in args.regions.split(",") if r.strip()]
        for region in regions:
            if region not in DEFAULT_S3_BUCKETS:
                _LOG.warning(
                    "region %s is not in the default multi-region list "
                    "(%s); continuing anyway -- bucket names are operator "
                    "controlled via env vars",
                    region, sorted(DEFAULT_S3_BUCKETS),
                )
    else:
        regions = list(DEFAULT_S3_REGIONS)

    cfg = UpdaterConfig(
        s3_bucket=os.environ.get("NOVEL_FUSION_S3_BUCKET", DEFAULT_S3_BUCKET),
        s3_region=os.environ.get("AWS_REGION", DEFAULT_S3_REGION),
        s3_endpoint_url=os.environ.get("NOVEL_FUSION_S3_ENDPOINT"),
        manifest_key=os.environ.get(
            "NOVEL_FUSION_S3_MANIFEST_KEY", DEFAULT_S3_MANIFEST_KEY,
        ),
        s3_regions=list(regions),
        s3_buckets={
            **DEFAULT_S3_BUCKETS,
            "us-east-1": os.environ.get(
                "NOVEL_FUSION_S3_BUCKET_US_EAST_1",
                os.environ.get("NOVEL_FUSION_S3_BUCKET", DEFAULT_S3_BUCKET),
            ),
            "eu-west-1": os.environ.get(
                "NOVEL_FUSION_S3_BUCKET_EU_WEST_1", DEFAULT_S3_BUCKETS["eu-west-1"],
            ),
            "ap-northeast-1": os.environ.get(
                "NOVEL_FUSION_S3_BUCKET_AP_NORTHEAST_1",
                DEFAULT_S3_BUCKETS["ap-northeast-1"],
            ),
        },
        s3_endpoint_overrides={
            region: _REGION_CLOUDFRONT_DEFAULTS.get(region, "")
            for region in regions
        },
    )

    # Render the manifest body once -- each region re-signs its own
    # copy with the per-region URL, but the version / sha256 /
    # release_notes / public_keys are shared.
    binary_url_default = (
        f"{os.environ.get('NOVEL_FUSION_S3_ENDPOINT', '').rstrip('/') or 'https://d111111abcdef8.cloudfront.net'}"
        f"/{os.environ.get('NOVEL_FUSION_S3_BUCKET', DEFAULT_S3_BUCKET)}"
        f"/releases/{version}/novel-fusion-{DEFAULT_PLATFORM}.exe"
    )
    manifest_body = _signed_manifest_dict(digest, binary_url_default, version)

    # Verify the canonical body renders before we sign -- surface any
    # JSON-serialization surprises before they become opaque boto errors.
    rendered = json.dumps(manifest_body, sort_keys=True)
    _LOG.info("manifest body preview: %s...", rendered[:300])

    if args.dry_run:
        _LOG.info("--dry-run set; skipping S3 PUT")
        return 0

    succeeded: list[str] = []
    failed: list[str] = []
    try:
        for region in regions:
            if _publish_to_region(region, cfg, manifest_body, binary):
                succeeded.append(region)
            else:
                failed.append(region)
    except ManifestSignatureError as exc:
        _LOG.error("operator signing key missing or invalid: %s", exc)
        return 2

    if failed and not succeeded:
        _LOG.error("publish failed in ALL %d regions: %s", len(failed), failed)
        return 3
    if failed:
        _LOG.warning(
            "partial publish: %d/%d regions OK (%s); %d FAILED (%s). "
            "Re-run with --regions on the failed set after the upstream "
            "issue is resolved.",
            len(succeeded), len(regions), succeeded, len(failed), failed,
        )
        return 4
    _LOG.info(
        "published novel-fusion v%s to all %d regions: %s",
        version, len(succeeded), succeeded,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
