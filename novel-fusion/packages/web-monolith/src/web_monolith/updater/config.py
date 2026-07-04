"""Pydantic-validated updater configuration loader.

The configuration file lives at ``~/.novel-fusion/updater.yaml`` and is
*optional* — when the file is missing, :func:`load_config` returns the
defaults below.  This keeps the dev story trivial (just run the
binary; the updater is a no-op) and lets ops drop a YAML in to opt
into nightly / beta channels or a self-hosted update URL.

V1.9 #28 (``s3_signed_update_channel``) additions
------------------------------------------------
* ``update_source`` — selects ``"s3"`` (production, Ed25519-signed) vs
  ``"github"`` (V1.8 fallback).  Default: ``"s3"`` (production-ready).
* ``s3_*`` fields — bucket / region / endpoint / key templates for the
  CloudFront-fronted S3 update channel.
* ``manifest_public_keys`` — list of trusted Ed25519 ``.pub`` files
  used to verify the manifest signature.  Rotation support: keep N
  previous keys alongside the current one so freshly-signed manifests
  still verify during the window between signing-key rotation and the
  next client rollout.
* ``manifest_signing_key_path`` — operator-side only (NEVER bundle into
  the client binary).  Used by ``scripts/release_publish.py``.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

DEFAULT_CONFIG_PATH = Path.home() / ".novel-fusion" / "updater.yaml"
DEFAULT_UPDATE_URL = (
    "https://api.github.com/repos/"
    "skill-evolution-studio/novel-fusion/releases/latest"
)

#: Default S3 channel (V1.9 production).  CloudFront endpoint is
 #: preferred over raw S3 because it terminates TLS at the edge and
 #: lets ops add WAF / geo-restriction without re-deploying clients.
DEFAULT_S3_BUCKET = "novel-fusion-releases"
DEFAULT_S3_REGION = "us-east-1"
DEFAULT_S3_MANIFEST_KEY = "releases/manifest.json"
DEFAULT_S3_BINARY_KEY_TEMPLATE = "releases/{version}/novel-fusion-{platform}.exe"

#: Trusted-key directory — every ``*.pub`` PEM file in this directory
 #: is loaded at startup.  Rotation = drop a new key in; revocation =
 #: remove a key (clients in the field automatically fall back to the
 #: remaining ones).
DEFAULT_TRUSTED_KEYS_DIR = Path.home() / ".novel-fusion" / "trusted_keys"

#: V2.0 #31 multi-region defaults -- three S3 buckets in three regions
#: each independently fronted by a CloudFront distribution. Priority
#: order is the list order; the :class:`RegionCircuitBreaker` short-
#: circuits any region whose breaker is open.
DEFAULT_S3_REGIONS: list[str] = ["us-east-1", "eu-west-1", "ap-northeast-1"]
DEFAULT_S3_BUCKETS: dict[str, str] = {
    "us-east-1": "novel-fusion-releases",
    "eu-west-1": "novel-fusion-releases-eu",
    "ap-northeast-1": "novel-fusion-releases-jp",
}
#: Per-region CloudFront overrides (region -> CloudFront domain). When
#: a region entry is set the source uses CloudFront over raw S3; when
#: absent the source falls back to the raw S3 virtual-host endpoint
#: for that region. Defaults are placeholders operators replace with
#: real CloudFront domains at deploy time.
DEFAULT_S3_ENDPOINT_OVERRIDES: dict[str, str] = {}

#: V2.0 #31 circuit-breaker persisted state path. Per-user so a
#: restart of the binary does not immediately re-attempt every
#: previously-dead region.
DEFAULT_CIRCUIT_BREAKER_PATH = (
    Path.home() / ".novel-fusion" / "circuit_breaker.json"
)


class UpdaterConfig(BaseModel):
    """Validated updater configuration.

    Attributes
    ----------
    enabled:
        Master switch.  When ``False`` the updater is a complete no-op
        and never contacts the network.
    auto_apply:
        When ``True`` a newer release is downloaded and applied
        automatically (still gated by ``--apply-update`` so the user
        must opt in to the destructive path).
    channel:
        Reserved for future channel-based routing (``stable`` /
        ``beta`` / ``nightly``).  Currently informational only — the
        check still hits ``releases/latest`` regardless of channel.
    update_source:
        Selects the manifest backend.  ``"s3"`` (default, production)
        requires an Ed25519-signed manifest; ``"github"`` is the V1.8
        fallback that ships with no signature.
    update_url:
        Override for the GitHub manifest endpoint (handy for self-hosted
        / enterprise deployments that mirror the GitHub release).
    request_timeout_s:
        Network timeout for the manifest HEAD / GET calls.
    s3_bucket / s3_region / s3_endpoint_url:
        S3 channel configuration.  ``s3_endpoint_url`` is ``None`` for
        raw S3, set to the CloudFront URL (e.g.
        ``https://d111111abcdef8.cloudfront.net``) for production, or
        set to a LocalStack URL for local dev.
    manifest_key:
        S3 object key for the signed manifest JSON.
    binary_key_template:
        S3 object key template for the binary; ``{version}`` and
        ``{platform}`` are interpolated by the source.
    manifest_public_keys:
        Trusted Ed25519 ``.pub`` files.  All listed keys are tried in
        order; the signature verifies if it matches **any** of them
        (rotation support).
    manifest_signing_key_path:
        Operator-only Ed25519 private key used by
        ``scripts/release_publish.py``.  NEVER bundle this into the
        shipped binary; the client config should always set this to
        ``None`` in production.
    """

    enabled: bool = True
    auto_apply: bool = False
    channel: Literal["stable", "beta", "nightly"] = "stable"
    update_source: Literal["s3-multiregion", "s3", "github"] = "s3-multiregion"
    update_url: str = Field(default=DEFAULT_UPDATE_URL)
    request_timeout_s: float = 5.0

    # S3 / CloudFront channel (V1.9 #28).
    s3_bucket: str = Field(default=DEFAULT_S3_BUCKET)
    s3_region: str = Field(default=DEFAULT_S3_REGION)
    s3_endpoint_url: str | None = None
    manifest_key: str = Field(default=DEFAULT_S3_MANIFEST_KEY)
    binary_key_template: str = Field(default=DEFAULT_S3_BINARY_KEY_TEMPLATE)

    # V2.0 #31 multi-region failover. When ``update_source`` ==
    # ``"s3-multiregion"`` the :class:`MultiRegionS3UpdateSource`
    # walks ``s3_regions`` in order, skipping any region whose
    # circuit breaker is open, and falls through to the next region
    # on HTTP 4xx/5xx/timeout/network error.
    s3_regions: list[str] = Field(default_factory=lambda: list(DEFAULT_S3_REGIONS))
    s3_buckets: dict[str, str] = Field(default_factory=lambda: dict(DEFAULT_S3_BUCKETS))
    s3_endpoint_overrides: dict[str, str] = Field(
        default_factory=lambda: dict(DEFAULT_S3_ENDPOINT_OVERRIDES)
    )
    region_fail_threshold: int = 3
    region_retry_after_s: int = 300
    circuit_breaker_path: Path = Field(default=DEFAULT_CIRCUIT_BREAKER_PATH)

    # V2.2 task 2 — shared httpx connection-pool size for the S3
    # update channel.  Defaults to 10 to mirror the V2.2 spec; ops can
    # raise it on bandwidth-rich hosts via YAML without touching the
    # binary.  ``max_keepalive_connections`` is clamped to min(pool, 5)
    # inside :func:`web_monolith.updater.s3_source._build_pool_client`.
    s3_pool_size: int = 10

    # Ed25519 manifest verification.
    manifest_public_keys: list[Path] = Field(default_factory=list)
    #: Operator-only — NEVER set this in a deployed client YAML.
    manifest_signing_key_path: Path | None = None

    def load_default_public_keys(self) -> list[Path]:
        """Return ``manifest_public_keys`` populated from the default keys dir.

        When the YAML leaves ``manifest_public_keys`` empty (the
        production-shipped default) the verifier falls back to every
        ``*.pub`` file in :data:`DEFAULT_TRUSTED_KEYS_DIR`.  This makes
        key rotation a drop-in operation: ops writes a new ``.pub``
        file there and ships a fresh binary / config; old binaries
        keep working because the trusted-key list is union-ed with the
        default directory on every verifier call.
        """
        explicit = list(self.manifest_public_keys or [])
        if not DEFAULT_TRUSTED_KEYS_DIR.is_dir():
            return explicit
        for pub_path in sorted(DEFAULT_TRUSTED_KEYS_DIR.glob("*.pub")):
            if pub_path not in explicit:
                explicit.append(pub_path)
        return explicit


def load_config(path: Path | str | None = None) -> UpdaterConfig:
    """Load and validate the updater config from disk.

    A missing file is *not* an error — it returns the defaults so
    the binary boots cleanly on a fresh machine.  An invalid file
    raises ``ValidationError`` (caller is expected to log + ignore).
    """
    cfg_path = Path(path) if path else Path(
        os.environ.get("NOVEL_FUSION_UPDATER_CONFIG", str(DEFAULT_CONFIG_PATH))
    )
    if not cfg_path.is_file():
        return UpdaterConfig()
    with cfg_path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}
    return UpdaterConfig.model_validate(raw)


__all__ = [
    "DEFAULT_CONFIG_PATH",
    "DEFAULT_CIRCUIT_BREAKER_PATH",
    "DEFAULT_S3_BINARY_KEY_TEMPLATE",
    "DEFAULT_S3_BUCKET",
    "DEFAULT_S3_BUCKETS",
    "DEFAULT_S3_ENDPOINT_OVERRIDES",
    "DEFAULT_S3_MANIFEST_KEY",
    "DEFAULT_S3_REGION",
    "DEFAULT_S3_REGIONS",
    "DEFAULT_TRUSTED_KEYS_DIR",
    "DEFAULT_UPDATE_URL",
    "UpdaterConfig",
    "load_config",
]
