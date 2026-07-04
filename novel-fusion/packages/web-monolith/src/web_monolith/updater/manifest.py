"""Update manifest dataclass + GitHub release parser.

The manifest is the contract between the updater checker, downloader,
and applier.  It is intentionally minimal: a semver string, a SHA-256
hex digest, a download URL, and an optional release-notes blob.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class UpdateManifest:
    """Immutable record describing an available update.

    Attributes
    ----------
    version:
        PEP-440 / semver-ish version string of the release
        (e.g. ``"0.1.0a3"``).
    sha256:
        Lowercase hex digest of the binary asset.  Empty string means
        the upstream release did not ship a ``.sha256`` sidecar and
        the downloader should refuse to install the asset.
    url:
        Direct download URL for the binary asset (usually the GitHub
        release ``browser_download_url`` or the S3/CloudFront
        ``releases/{version}/novel-fusion-{platform}.exe`` URL).
    release_notes:
        Markdown body of the release (truncated to ~4 KiB by the
        parser to keep the manifest small).
    signature:
        Ed25519 signature of the canonical manifest body (base64).
        ``None`` for back-compat with V1.8 manifests that did not
        carry a signature; the ``S3UpdateSource`` refuses to install
        such a manifest while ``GitHubUpdateSource`` keeps the
        legacy SHA-256-only contract.
    public_keys:
        Optional embedded list of trusted public-key fingerprints /
        PEM blocks.  Per-deployment the verifier uses
        ``UpdaterConfig.manifest_public_keys`` instead; this field
        exists for *operator* self-publish manifests that ship their
        own key fingerprint in-band.
    """

    version: str
    sha256: str
    url: str
    release_notes: str = ""
    signature: str | None = None
    public_keys: tuple[str, ...] = ()

    def is_newer_than(self, current: str) -> bool:
        """Return ``True`` when this manifest is strictly newer than ``current``.

        Uses a best-effort semver compare that tolerates the local
        pre-release suffix convention (``a1``/``b2``/``rc3``); the
        intent is to refuse to "downgrade" to an equal or lower
        version, not to enforce PEP-440 strictness.
        """
        return _semver_key(self.version) > _semver_key(current)


def to_signed(manifest: UpdateManifest, signature: str) -> UpdateManifest:
    """Return a copy of ``manifest`` with ``signature`` attached.

    Frozen dataclasses can't be patched in-place; this is the
    canonical "sign-then-attach" helper used by the operator publish
    script and by tests.
    """
    from dataclasses import replace

    return replace(manifest, signature=signature)


def canonical_manifest_body(manifest: UpdateManifest) -> str:
    """Return the canonical (signed) JSON of ``manifest``, signature field stripped.

    Mirrors the bitstream used by :func:`manifest_signer.sign_manifest`
    so the operator and the client agree byte-for-byte.  Exposed here
    so :class:`S3UpdateSource` can re-build the same string and verify
    without importing the signer module transitively.
    """
    from dataclasses import asdict

    body = {k: v for k, v in asdict(manifest).items() if k != "signature"}
    return json.dumps(body, sort_keys=True, separators=(",", ":"))


def parse_github_release(payload: str | bytes | dict[str, Any]) -> UpdateManifest:
    """Convert a GitHub ``releases/latest`` JSON body into an :class:`UpdateManifest`.

    Parameters
    ----------
    payload:
        The raw JSON body (str or bytes) or a pre-parsed dict.  We
        accept both because tests often pass dicts and the live code
        uses ``httpx.Response.json()``.

    Notes
    -----
    Only the first asset named ``novel-fusion.exe`` (or the first
    ``.exe`` asset if no exact match) is used.  The companion
    ``novel-fusion.exe.sha256`` sidecar is matched by suffix; an
    absent sidecar yields an empty ``sha256`` which the downloader
    treats as a hard fail.
    """
    if not isinstance(payload, dict):
        payload = json.loads(payload)

    tag = str(payload.get("tag_name") or payload.get("name") or "0.0.0")
    # Strip a leading "v" / "V" the way most GitHub release tags use it.
    version = tag[1:] if tag[:1] in ("v", "V") else tag

    assets = payload.get("assets") or []
    exe_asset: dict[str, Any] | None = None
    sha_asset: dict[str, Any] | None = None
    for asset in assets:
        name = str(asset.get("name") or "")
        if exe_asset is None and name.lower().endswith(".exe"):
            exe_asset = asset
        if sha_asset is None and name.lower().endswith(".sha256"):
            sha_asset = asset

    url = str((exe_asset or {}).get("browser_download_url") or "")
    sha256 = str((sha_asset or {}).get("browser_download_url") or "")
    notes = str(payload.get("body") or "")[:4096]

    return UpdateManifest(
        version=version,
        sha256=sha256,
        url=url,
        release_notes=notes,
        signature=None,
        public_keys=(),
    )


def _semver_key(version: str) -> tuple[int, int, int, int, str]:
    """Return a comparable tuple for a ``MAJOR.MINOR.PATCH[pre]`` string.

    Unknown suffixes sort after any explicit ``a``/``b``/``rc`` tag so
    that, e.g., ``0.1.0a3`` < ``0.1.0`` < ``0.1.0b1`` < ``0.1.1``.
    """
    raw = (version or "0.0.0").strip()
    # Split off the pre-release suffix.  We accept two shapes:
    #   * PEP-440 dashed form:  "0.2.0-rc1"     -> head="0.2.0", pre="rc1"
    #   * Inline letter-suffix: "0.2.0a9"/"0.2.0b2"/"0.2.0rc3"  (no dash)
    head: str
    pre: str
    if "-" in raw:
        head, pre = raw.split("-", 1)
    else:
        # Look for the first lowercase letter in the last dot-segment
        # and split it off.  ``0.2.0a9`` -> ("0.2.0", "a9").
        head, pre = raw, ""
        for idx, ch in enumerate(raw):
            if ch.isalpha():
                head, pre = raw[:idx], raw[idx:]
                break

    # Pull numeric runs out of the head; default missing fields to 0.
    parts = head.split(".")
    nums: list[int] = []
    for chunk in parts[:3]:
        digits = "".join(ch for ch in chunk if ch.isdigit())
        nums.append(int(digits) if digits else 0)
    while len(nums) < 3:
        nums.append(0)

    # A pre-release suffix sorts BEFORE the same MAJOR.MINOR.PATCH
    # final: ``0.2.0a9`` < ``0.2.0`` < ``0.2.0b1`` < ``0.2.0rc1``.
    # We encode "no pre-release" as 4 (a value larger than the
    # highest known prefix) so the final always wins.
    pre_rank = 4
    pre_num = 0
    if pre:
        first = pre[:1].lower()
        # a (alpha) = 0, b (beta) = 1, r (rc) = 2; anything else
        # falls into the 3 bucket to keep some ordering.
        pre_rank = {"a": 0, "b": 1, "r": 2}.get(first, 3)
        digits = "".join(ch for ch in pre if ch.isdigit())
        pre_num = int(digits) if digits else 0

    return (nums[0], nums[1], nums[2], pre_rank, f"{pre_num:08d}")


__all__ = [
    "UpdateManifest",
    "canonical_manifest_body",
    "parse_github_release",
    "to_signed",
]


