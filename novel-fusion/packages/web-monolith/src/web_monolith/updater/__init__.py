"""Auto-update channel for the frozen PyInstaller binary.

This subpackage implements the ADR-0022 §7 R3 mitigation / §6.3 W6
deferred item: a small, opt-in update channel that pings the GitHub
``releases/latest`` endpoint, SHA-256-verifies a downloaded binary, and
performs an atomic ``.new`` -> ``.current`` swap so a mid-update crash
leaves the previous binary intact.

Design constraints
------------------
* Default is ``--check-update`` only.  ``--apply-update`` is opt-in and
  still requires user confirmation unless ``updater.yaml`` sets
  ``auto_apply: true``.
* Network failures degrade gracefully -- every call site catches its
  own exceptions and logs ``update check failed`` so a flaky network
  never prevents the app from booting.
* Atomic swap: download lands at ``<bin>.new`` first; only on SHA-256
  verification do we ``os.replace()`` over the live binary.
* The frozen-binary entry point (``__main__.py``) hooks this in after
  argument parsing so the update check never blocks the FastAPI
  server from binding the port.

V1.9 #28 (``s3_signed_update_channel``) extension
------------------------------------------------
Adds :class:`S3UpdateSource` (signed manifest + binary on S3 /
CloudFront fronted origin) alongside the V1.8 :class:`GitHubUpdateSource`.
A small :class:`SourceManager` dispatches between them based on
``UpdaterConfig.update_source``; default is ``"s3"`` (production-ready).
The Ed25519 manifest signature is verified BEFORE any byte is
downloaded to disk (defense in depth).

V2.0 #31 (``multiregion_s3_failover``) extension
-----------------------------------------------
The V2.0 default switches to :class:`MultiRegionS3UpdateSource` --
walks ``s3_regions`` in priority order (default
``us-east-1`` -> ``eu-west-1`` -> ``ap-northeast-1``) under a
:class:`RegionCircuitBreaker` so a regional outage degrades to the
next healthy region within the same update-check call.  ``"s3"`` and
``"github"`` remain working fallbacks (V1.9 / V1.8 compat).
"""
from __future__ import annotations

from .applier import apply_update, restart_into_new_binary
from .checker import (
    GitHubUpdateSource,
    MultiRegionS3UpdateSource,
    SourceManager,
    S3UpdateSource,
    check_for_update,
)
from .config import UpdaterConfig, load_config
from .downloader import download_and_verify
from .manifest import (
    UpdateManifest,
    canonical_manifest_body,
    parse_github_release,
    to_signed,
)
from .manifest_signer import (
    ManifestSignatureError,
    sign_manifest,
    verify_manifest,
)
from .s3_source import RegionCircuitBreaker

__all__ = [
    "GitHubUpdateSource",
    "ManifestSignatureError",
    "MultiRegionS3UpdateSource",
    "RegionCircuitBreaker",
    "S3UpdateSource",
    "SourceManager",
    "UpdateManifest",
    "UpdaterConfig",
    "apply_update",
    "canonical_manifest_body",
    "check_for_update",
    "download_and_verify",
    "load_config",
    "parse_github_release",
    "restart_into_new_binary",
    "sign_manifest",
    "to_signed",
    "verify_manifest",
]
