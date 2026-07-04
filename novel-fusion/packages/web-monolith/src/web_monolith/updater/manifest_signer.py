"""Ed25519 manifest signing / verification (V1.9 #28 ``s3_signed_update_channel``).

The manifest is produced by the operator ``scripts/release_publish.py``
and signed with the operator's Ed25519 private key.  Each bundled binary
ships with a list of *trusted* public keys (rotation support — keep the
previous ``N`` keys alongside the current one so a freshly-signed
manifest still verifies during the window between signing-key rotation
and client rollout).

Wire format
-----------
* The signer over the *canonical* manifest body (``json.dumps(payload,
  sort_keys=True, separators=(",", ":"))`` after stripping the
  ``signature`` field itself).
* The resulting 64-byte Ed25519 signature is base64-encoded (standard
  alphabet) and stored in ``UpdateManifest.signature``.
* Verification accepts **any one** of the configured public keys — a
  rotated key is honored until the client ships a config drop that
  removes it.

Failure modes (all raise ``ManifestSignatureError``)
---------------------------------------------------
* No matching private/public key material.
* Public-key list is empty.
* Signature does not verify against any trusted key.
* Manifest body has been tampered with since signing.
* Key file is malformed PEM.
"""
from __future__ import annotations

import base64
import json
import logging
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

_LOG = logging.getLogger(__name__)


#: Canonical separator for manifest body JSON.  Kept module-level so
#: the operator's ``release_publish.py`` and the client verifier agree
#: byte-for-byte.
_CANONICAL_SEPARATORS = (",", ":")


class ManifestSignatureError(RuntimeError):
    """Raised when a manifest signature cannot be verified.

    Anything outside the happy path funnels into this single exception
    type so the ``--check-update`` CLI can print a single, clear error
    line and refuse to install the update.
    """


def _canonical_payload(manifest) -> str:
    """Return the canonical JSON string of ``manifest`` minus ``signature``.

    Uses ``dataclasses.asdict`` and ``sort_keys=True`` so operator and
    client agree byte-for-byte regardless of dict insertion order.
    """
    from dataclasses import asdict

    body = {k: v for k, v in asdict(manifest).items() if k != "signature"}
    return json.dumps(body, sort_keys=True, separators=_CANONICAL_SEPARATORS)


def sign_manifest(manifest, private_key_path: Path) -> str:
    """Sign ``manifest`` with the Ed25519 private key at ``private_key_path``.

    Parameters
    ----------
    manifest:
        Any :class:`UpdateManifest`-shaped dataclass with a ``signature``
        attribute (the field is cleared before signing so we never sign
        our own signature).
    private_key_path:
        Path to the operator's Ed25519 private key (PEM, ``-----BEGIN
        PRIVATE KEY-----``).

    Returns
    -------
    The base64-encoded signature (64 bytes raw -> ~88 chars).
    """
    path = Path(private_key_path)
    if not path.is_file():
        raise ManifestSignatureError(f"private key not found: {path}")
    try:
        key_bytes = path.read_bytes()
        private_key = serialization.load_pem_private_key(key_bytes, password=None)
    except Exception as exc:  # noqa: BLE001 — surface all key-load failures uniformly
        raise ManifestSignatureError(f"could not load private key: {exc}") from exc

    if not isinstance(private_key, Ed25519PrivateKey):
        raise ManifestSignatureError(
            f"private key is not Ed25519 (got {type(private_key).__name__})"
        )

    payload = _canonical_payload(manifest).encode("utf-8")
    raw_signature = private_key.sign(payload)
    return base64.standard_b64encode(raw_signature).decode("ascii")


def verify_manifest(
    manifest,
    signature: str,
    public_key_paths: list[Path],
) -> bool:
    """Return ``True`` if ``signature`` verifies against any of ``public_key_paths``.

    The verifier accepts **any** of the supplied keys (rotation
    support).  A revoked key that fails verification is logged but
    does not raise — we only fail when *no* key verifies.

    Parameters
    ----------
    manifest:
        The :class:`UpdateManifest` to verify.
    signature:
        Base64-encoded Ed25519 signature (as produced by :func:`sign_manifest`).
    public_key_paths:
        One or more PEM ``.pub`` files.  Empty list -> ``False``
        (defense in depth: never trust a signature with zero keys).
    """
    if not public_key_paths:
        return False
    if not signature:
        return False

    try:
        raw_signature = base64.standard_b64decode(signature.encode("ascii"))
    except Exception as exc:
        _LOG.warning("manifest signature is not valid base64: %s", exc)
        return False

    payload = _canonical_payload(manifest).encode("utf-8")
    for path in public_key_paths:
        pub = _load_public_key(Path(path))
        if pub is None:
            continue
        try:
            pub.verify(raw_signature, payload)
            return True
        except InvalidSignature:
            _LOG.info("signature does not match key %s (key rotation?)", path)
            continue
        except Exception as exc:  # noqa: BLE001
            _LOG.warning("signature verification raised on key %s: %s", path, exc)
            continue
    return False


def _load_public_key(path: Path) -> Ed25519PublicKey | None:
    """Load and validate a PEM Ed25519 public key.  ``None`` on any error."""
    if not path.is_file():
        return None
    try:
        raw = path.read_bytes()
        key = serialization.load_pem_public_key(raw)
    except Exception as exc:  # noqa: BLE001
        _LOG.warning("could not load public key %s: %s", path, exc)
        return None
    if not isinstance(key, Ed25519PublicKey):
        _LOG.warning("%s is not an Ed25519 public key (got %s)", path, type(key).__name__)
        return None
    return key


__all__ = [
    "ManifestSignatureError",
    "sign_manifest",
    "verify_manifest",
]
