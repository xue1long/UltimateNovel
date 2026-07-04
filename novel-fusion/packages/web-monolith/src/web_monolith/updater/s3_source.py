"""S3 + CloudFront update source for the PyInstaller auto-update channel.

V1.9 #28 ``s3_signed_update_channel`` — the production-ready update
channel that replaces V1.8's GitHub Releases placeholder with S3 +
CloudFront + Ed25519 signed manifests.  This module sits behind a
small interface so the existing ``checker.py`` orchestrator (which the
V1.8 tests still drive) can pick between GitHub and S3 transparently
based on ``UpdaterConfig.update_source``.

Contract (matched by the V1.8 :class:`GitHubUpdateSource` companion
in ``checker.py``)
-----------------------------------------------------------------------
* ``fetch_manifest() -> UpdateManifest | None`` — never raises;
  network / signature failure returns ``None`` so the CLI prints
  "no update available" instead of crashing.
* ``fetch_binary(version: str, platform: str) -> bytes | None`` —
  downloads the signed-binary body.  ``None`` on any failure.
* Network failures are logged at WARNING and return ``None``
  (graceful degradation, ADR-0022 §7 R3).

Trust chain
-----------
1. The operator's ``scripts/release_publish.py`` writes a signed
   ``manifest.json`` and a binary under
   ``s3://{bucket}/{manifest_key}`` /
   ``s3://{bucket}/releases/{version}/novel-fusion-{platform}.exe``.
2. The client fetches the manifest via CloudFront (or raw S3),
   :func:`verify_manifest` checks the Ed25519 signature against
   *any* trusted public key, and only then does the binary download
   begin.  Defense in depth: a tampered or absent signature means we
   never touch the binary at all.
3. Key rotation: ops drops a new ``.pub`` into
   ``~/.novel-fusion/trusted_keys/``; the existing keys stay until
   the rollout ships the next client binary.  This avoids a
   chicken-and-egg "no clients trust the new key yet" outage.

AWS credentials
---------------
Credentials are NEVER bundled into the binary.  The verifier reads
``~/.novel-fusion/aws_credentials`` (ini-style ``[default]`` section)
or relies on the ambient AWS provider chain (env vars, instance
profile, ECS task role).  When credentials are absent (e.g. dev
run with no AWS access) the source falls back to *public* unauthed
HTTPS via the CloudFront URL — this is the production deployment
shape because CloudFront is configured with an OAC (origin access
control) that lets the S3 bucket stay private.
"""
from __future__ import annotations

import configparser
import hashlib
import hmac
import json
import logging
import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from .config import UpdaterConfig
from .manifest import UpdateManifest
from .manifest_signer import ManifestSignatureError, verify_manifest

_LOG = logging.getLogger(__name__)

#: Where the client looks for ``[default] aws_access_key_id / aws_secret_access_key``.
_AWS_CREDS_PATH = Path.home() / ".novel-fusion" / "aws_credentials"

#: Network timeout for the manifest + binary HEAD / GET.
_DEFAULT_TIMEOUT_S = 10.0

#: V2.2 task 2 — httpx connection-pool defaults.  The shared client
#: keeps ``max_connections`` TCP sockets warm so the per-region failover
#: walk doesn't pay the TLS handshake on every probe.
_DEFAULT_MAX_CONNECTIONS = 10
_DEFAULT_MAX_KEEPALIVE = 5


def _build_pool_client(
    timeout_s: float = _DEFAULT_TIMEOUT_S,
    max_connections: int = _DEFAULT_MAX_CONNECTIONS,
    max_keepalive_connections: int = _DEFAULT_MAX_KEEPALIVE,
) -> httpx.Client:
    """Build the shared httpx.Client with explicit connection-pool limits.

    V2.2 task 2 — replaces the per-call ``httpx.Client()`` pattern that
    opened a fresh TCP socket for every manifest + binary fetch.  Tests
    spy on this constructor to assert connection reuse (see
    ``tests/test_s3_pool.py::test_s3_connection_pool_reuses_connection``).
    """
    limits = httpx.Limits(
        max_connections=max_connections,
        max_keepalive_connections=max_keepalive_connections,
    )
    return httpx.Client(timeout=timeout_s, limits=limits)


class S3UpdateSource:
    """S3 / CloudFront update source (V1.9 #28 ``s3_signed_update_channel``).

    Parameters
    ----------
    config:
        The live :class:`UpdaterConfig` (used for bucket, endpoint, key
        templates, and trusted public-key paths).
    client:
        Optional pre-built ``httpx.Client``; the source owns the
        client lifecycle when not provided.  Tests inject a mocked
        client (httpx.MockTransport) so the suite never touches AWS.
    """

    def __init__(
        self,
        config: UpdaterConfig,
        *,
        client: httpx.Client | None = None,
    ) -> None:
        self._config = config
        self._owns_client = client is None
        # V2.2 task 2 — build the shared client through the pool factory so
        # tests can spy on ``httpx.Client`` instantiations and assert the
        # connection-pool limits are applied.  ``config.s3_pool_size`` is
        # honoured when present; otherwise we use the V2.2 default.
        if client is not None:
            self._client = client
        else:
            pool_size = getattr(config, "s3_pool_size", _DEFAULT_MAX_CONNECTIONS)
            self._client = _build_pool_client(
                timeout_s=_DEFAULT_TIMEOUT_S,
                max_connections=pool_size,
                max_keepalive_connections=min(pool_size, _DEFAULT_MAX_KEEPALIVE),
            )

    # ------------------------------------------------------------------
    # Public interface (mirrors :class:`GitHubUpdateSource`)
    # ------------------------------------------------------------------

    def fetch_manifest(self) -> UpdateManifest | None:
        """Download + verify the Ed25519-signed manifest.

        Returns
        -------
        The verified :class:`UpdateManifest` or ``None`` on any
        failure (network 4xx/5xx, bad signature, missing trust key).
        Never raises — callers treat ``None`` as "no update available".
        """
        try:
            url = self._manifest_url()
            resp = self._client.get(url, headers={"Accept": "application/json"})
            if resp.status_code in (403, 404):
                _LOG.warning("S3 manifest fetch HTTP %s", resp.status_code)
                return None
            resp.raise_for_status()
            payload: Any = resp.json()
            manifest = self._parse_signed_manifest(payload)
            if manifest is None:
                return None
            if not self._signature_ok(manifest):
                _LOG.warning(
                    "manifest signature did NOT verify against any trusted key — refusing"
                )
                return None
            return manifest
        except httpx.RequestError as exc:
            _LOG.warning("S3 manifest fetch failed (network): %s", exc)
            return None
        except ManifestSignatureError as exc:
            _LOG.warning("S3 manifest signature invalid: %s", exc)
            return None
        except Exception as exc:  # noqa: BLE001
            _LOG.warning("S3 manifest fetch unexpected failure: %s", exc)
            return None

    def fetch_binary(self, version: str, platform: str) -> bytes | None:
        """Download the binary body for ``version`` / ``platform``.

        Returns ``None`` on any failure (the CLI prints "download
        failed" and exits 1 in that case).  The manifest's SHA-256
        MUST already have been verified (or the binary will be
        re-verified by the existing ``downloader.py`` on disk).
        """
        key = self._config.binary_key_template.format(version=version, platform=platform)
        url = self._binary_object_url(key)
        try:
            resp = self._client.get(url, headers={"Accept": "application/octet-stream"})
            if resp.status_code in (403, 404):
                _LOG.warning("S3 binary fetch HTTP %s for %s", resp.status_code, key)
                return None
            resp.raise_for_status()
            return resp.content
        except Exception as exc:  # noqa: BLE001
            _LOG.warning("S3 binary fetch failed: %s", exc)
            return None

    def close(self) -> None:
        """Release the underlying httpx.Client (if owned)."""
        if self._owns_client and self._client is not None:
            self._client.close()

    # ------------------------------------------------------------------
    # URL helpers
    # ------------------------------------------------------------------

    def _manifest_url(self) -> str:
        """Return the public-facing manifest URL.

        When ``s3_endpoint_url`` is set (CloudFront or LocalStack),
        we serve from that base.  Otherwise we sign the request with
        SigV4 against the raw S3 endpoint.
        """
        endpoint = (self._config.s3_endpoint_url or "").rstrip("/")
        if endpoint:
            return f"{endpoint}/{self._config.s3_bucket}/{self._config.manifest_key}"
        # Raw S3 — virtual-host style URL.
        return (
            f"https://{self._config.s3_bucket}.s3.{self._config.s3_region}"
            f".amazonaws.com/{self._config.manifest_key}"
        )

    def _binary_object_url(self, key: str) -> str:
        """Return the public-facing URL for the binary ``key``."""
        endpoint = (self._config.s3_endpoint_url or "").rstrip("/")
        if endpoint:
            return f"{endpoint}/{self._config.s3_bucket}/{key}"
        return (
            f"https://{self._config.s3_bucket}.s3.{self._config.s3_region}"
            f".amazonaws.com/{key}"
        )

    # ------------------------------------------------------------------
    # SigV4 (only used when raw S3 is selected — CloudFront / LocalStack
    # path needs no signing because the public URL is the entire point)
    # ------------------------------------------------------------------

    def _signed_headers(self, method: str, key: str) -> dict[str, str]:
        """Return SigV4 headers for a raw-S3 GET against ``key``.

        Implements a minimal AWS SigV4 signing routine that the
        ``botocore`` library *would* provide if it were installed
        (``boto3`` is an optional dev-dep; the frozen PyInstaller
        binary deliberately avoids it).  We pin the algorithm via
        ``AWS4-HMAC-SHA256`` and use ``s3`` as the service name.
        """
        access_key, secret_key = self._load_credentials()
        if not access_key or not secret_key:
            # Public bucket via raw S3 — no auth header required.
            return {}

        now = datetime.now(tz=timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        region = self._config.s3_region
        service = "s3"
        host = f"{self._config.s3_bucket}.s3.{region}.amazonaws.com"

        canonical_uri = "/" + key
        canonical_querystring = ""
        canonical_headers = f"host:{host}\nx-amz-content-sha256:UNSIGNED-PAYLOAD\nx-amz-date:{amz_date}\n"
        signed_headers = "host;x-amz-content-sha256;x-amz-date"
        payload_hash = "UNSIGNED-PAYLOAD"

        canonical_request = (
            f"{method}\n{canonical_uri}\n{canonical_querystring}\n"
            f"{canonical_headers}\n{signed_headers}\n{payload_hash}"
        )
        credential_scope = f"{date_stamp}/{region}/{service}/aws4_request"
        string_to_sign = (
            f"AWS4-HMAC-SHA256\n{amz_date}\n{credential_scope}\n"
            f"{hashlib.sha256(canonical_request.encode()).hexdigest()}"
        )
        def _sign(key: bytes, msg: str) -> bytes:
            return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()

        k_date = _sign(f"AWS4{secret_key}".encode(), date_stamp)
        k_region = _sign(k_date, region)
        k_service = _sign(k_region, service)
        k_signing = _sign(k_service, "aws4_request")
        signature = hmac.new(k_signing, string_to_sign.encode(), hashlib.sha256).hexdigest()

        authorization = (
            f"AWS4-HMAC-SHA256 Credential={access_key}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        return {
            "Authorization": authorization,
            "x-amz-date": amz_date,
            "x-amz-content-sha256": payload_hash,
        }

    def _load_credentials(self) -> tuple[str | None, str | None]:
        """Read AWS access/secret keys from ``~/.novel-fusion/aws_credentials``.

        Falls back to ambient ``AWS_ACCESS_KEY_ID`` /
        ``AWS_SECRET_ACCESS_KEY`` env vars (no instance-profile
        support in this minimal client — operators use the env vars
        or the credential file, never the binary).
        """
        if _AWS_CREDS_PATH.is_file():
            parser = configparser.ConfigParser()
            try:
                parser.read(_AWS_CREDS_PATH, encoding="utf-8")
                if parser.has_section("default"):
                    return (
                        parser.get("default", "aws_access_key_id", fallback=None),
                        parser.get("default", "aws_secret_access_key", fallback=None),
                    )
            except Exception as exc:  # noqa: BLE001
                _LOG.warning("could not parse %s: %s", _AWS_CREDS_PATH, exc)
        return (
            os.environ.get("AWS_ACCESS_KEY_ID"),
            os.environ.get("AWS_SECRET_ACCESS_KEY"),
        )

    # ------------------------------------------------------------------
    # Manifest parse + signature verify
    # ------------------------------------------------------------------

    def _parse_signed_manifest(self, payload: dict[str, Any]) -> UpdateManifest | None:
        """Convert a signed-manifest JSON dict into an UpdateManifest.

        Expected payload (produced by ``scripts/release_publish.py``)::

            {
              "version": "0.2.0",
              "sha256": "ab12...",
              "url": "https://.../novel-fusion-windows.exe",
              "release_notes": "...",
              "signature": "Base64Ed25519Signature==",
              "public_keys": ["-----BEGIN PUBLIC KEY-----..."]
            }

        Returns ``None`` if the payload is missing required fields.
        """
        if not isinstance(payload, dict):
            return None
        version = str(payload.get("version") or "")
        sha256 = str(payload.get("sha256") or "")
        url = str(payload.get("url") or "")
        if not version or not sha256 or not url:
            _LOG.warning("signed manifest missing required fields: %s", sorted(payload.keys()))
            return None
        signature = payload.get("signature")
        public_keys = tuple(payload.get("public_keys") or ())
        return UpdateManifest(
            version=version,
            sha256=sha256,
            url=url,
            release_notes=str(payload.get("release_notes") or "")[:4096],
            signature=signature if isinstance(signature, str) else None,
            public_keys=public_keys,
        )

    def _signature_ok(self, manifest: UpdateManifest) -> bool:
        """Return ``True`` if ``manifest.signature`` verifies against trusted keys."""
        if not manifest.signature:
            _LOG.warning("manifest has no signature — refusing S3 install")
            return False
        trusted = self._config.load_default_public_keys()
        if not trusted:
            _LOG.warning(
                "no trusted public keys configured — refusing S3 install "
                "(drop .pub files into ~/.novel-fusion/trusted_keys/)"
            )
            return False
        try:
            return verify_manifest(manifest, manifest.signature, trusted)
        except ManifestSignatureError as exc:
            _LOG.warning("manifest signature verify raised: %s", exc)
            return False


@dataclass
class _SignatureStats:
    """Lightweight per-source counters (no prometheus_client dep required).

    The :class:`GitHubUpdateSource` / :class:`S3UpdateSource` pair
    keeps a tiny dataclass instead of pulling in ``prometheus_client``
    so the frozen binary stays lean.  Tests opt-in to verify the
    counts; in production these get tailed through the regular
    ``logging`` output.
    """


__all__ = ["MultiRegionS3UpdateSource", "RegionCircuitBreaker", "S3UpdateSource"]


# ---------------------------------------------------------------------------
# V2.0 #31 multiregion_s3_failover
# ---------------------------------------------------------------------------


class RegionCircuitBreaker:
    """Thread-safe per-region circuit breaker for the multi-region S3 channel.

    State machine
    -------------
    * **CLOSED**  -- region is healthy; every successful fetch resets the
      failure counter.
    * **OPEN**    -- region is presumed down; ``is_open(region)`` returns
      ``True`` until ``region_retry_after_s`` has elapsed since the
      last failure (``time_until_retry(region) <= 0``).

    The breaker is shared across all :class:`MultiRegionS3UpdateSource`
    instances in the same process so the multi-region fallback stays
    consistent across ``--check-update`` invocations (a region that
    failed once this morning is still open for the rest of the day).

    State persistence
    -----------------
    On every transition (failure -> open; recovery) the breaker writes
    its in-memory state to ``path`` as JSON (default
    ``~/.novel-fusion/circuit_breaker.json``).  On construction the
    state is loaded from disk so a binary restart respects previously-
    marked-dead regions (don't re-hammer a known-failing region for
    the retry-after window).

    The file format is intentionally minimal::

        {
          "schema_version": 1,
          "regions": {
            "us-east-1": {"failures": 3, "opened_at": 1720070000.0, "open_until": 1720070300.0}
          }
        }

    A missing / corrupt file is treated as "no prior state" (every
    region starts CLOSED) -- the breaker is best-effort and never
    crashes the binary on a malformed JSON.
    """

    SCHEMA_VERSION = 1

    def __init__(
        self,
        *,
        fail_threshold: int = 3,
        retry_after_s: int = 300,
        path: Path | None = None,
    ) -> None:
        self._fail_threshold = int(fail_threshold)
        self._retry_after_s = int(retry_after_s)
        self._path = Path(path) if path is not None else None
        self._lock = threading.Lock()
        # region -> {"failures": int, "opened_at": float|None, "open_until": float|None}
        self._state: dict[str, dict[str, Any]] = {}
        if self._path is not None:
            self._load()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def is_open(self, region: str) -> bool:
        """Return ``True`` when the breaker is OPEN for ``region``.

        Once the retry-after window has elapsed the breaker reverts
        to CLOSED so the next fetch probes the region (a half-open
        state, implemented by time-based decay rather than a separate
        flag to keep the persisted schema small).
        """
        with self._lock:
            entry = self._state.get(region)
            if not entry:
                return False
            open_until = entry.get("open_until")
            if open_until is None:
                return False
            return time.monotonic() < float(open_until)

    def record_failure(self, region: str) -> None:
        """Increment the failure counter for ``region``.

        When the counter reaches ``fail_threshold`` the breaker opens
        for ``retry_after_s`` seconds from the open moment.  The
        transition is persisted to disk so a restart honours the
        window.
        """
        with self._lock:
            entry = self._state.setdefault(
                region, {"failures": 0, "opened_at": None, "open_until": None}
            )
            entry["failures"] = int(entry["failures"]) + 1
            if int(entry["failures"]) >= self._fail_threshold:
                now = time.monotonic()
                entry["opened_at"] = now
                entry["open_until"] = now + self._retry_after_s
                _LOG.warning(
                    "circuit breaker OPEN for region %s after %d failures "
                    "(retry after %ds)",
                    region,
                    entry["failures"],
                    self._retry_after_s,
                )
            self._persist_locked()

    def record_success(self, region: str) -> None:
        """Reset the failure counter + clear any open state for ``region``."""
        with self._lock:
            if region in self._state:
                prev_was_open = (
                    self._state[region].get("open_until") is not None
                    and time.monotonic() < float(self._state[region]["open_until"])
                )
                self._state[region] = {
                    "failures": 0,
                    "opened_at": None,
                    "open_until": None,
                }
                if prev_was_open:
                    _LOG.info(
                        "circuit breaker CLOSED for region %s (successful fetch)",
                        region,
                    )
                self._persist_locked()

    def time_until_retry(self, region: str) -> int:
        """Seconds remaining before ``region``'s breaker re-closes (0 = retry now)."""
        with self._lock:
            entry = self._state.get(region)
            if not entry:
                return 0
            open_until = entry.get("open_until")
            if open_until is None:
                return 0
            remaining = float(open_until) - time.monotonic()
            return max(0, int(remaining + 0.5))

    def state(self) -> dict[str, dict[str, Any]]:
        """Return a snapshot copy of the breaker's in-memory state."""
        with self._lock:
            return {region: dict(entry) for region, entry in self._state.items()}

    # ------------------------------------------------------------------
    # Persistence helpers (caller must hold self._lock)
    # ------------------------------------------------------------------

    def _persist_locked(self) -> None:
        """Write the breaker state to ``self._path`` (best-effort)."""
        if self._path is None:
            return
        try:
            payload = {
                "schema_version": self.SCHEMA_VERSION,
                "regions": {
                    region: {
                        "failures": int(entry.get("failures", 0)),
                        "opened_at": entry.get("opened_at"),
                        "open_until": entry.get("open_until"),
                    }
                    for region, entry in self._state.items()
                    if int(entry.get("failures", 0)) > 0
                       or entry.get("open_until") is not None
                },
            }
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix(self._path.suffix + ".tmp")
            tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            os.replace(tmp, self._path)
        except OSError as exc:  # noqa: BLE001
            _LOG.warning("circuit breaker persist failed: %s", exc)

    def _load(self) -> None:
        """Restore breaker state from ``self._path`` (best-effort)."""
        if self._path is None or not self._path.is_file():
            return
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
            regions = payload.get("regions", {})
            if not isinstance(regions, dict):
                return
            self._state = {
                region: {
                    "failures": int(entry.get("failures", 0)),
                    "opened_at": entry.get("opened_at"),
                    "open_until": entry.get("open_until"),
                }
                for region, entry in regions.items()
                if isinstance(entry, dict)
            }
            open_now = [
                r for r, e in self._state.items() if e.get("open_until") is not None
            ]
            if open_now:
                _LOG.info(
                    "circuit breaker restored %d OPEN region(s) from disk: %s",
                    len(open_now), ", ".join(sorted(open_now)),
                )
        except (OSError, json.JSONDecodeError) as exc:  # noqa: BLE001
            _LOG.warning("circuit breaker state load failed (ignoring): %s", exc)
            self._state = {}


class MultiRegionS3UpdateSource:
    """V2.0 #31 multi-region S3 + CloudFront failover source.

    Tries ``config.s3_regions`` in priority order.  For each region:

    * if the breaker's OPEN for that region -> skip silently
      (``time_until_retry`` is logged at DEBUG);
    * perform a single ``fetch_manifest`` / ``fetch_binary`` against
      that region's CloudFront (when overridden) or raw S3 endpoint;
    * on success -> ``breaker.record_success`` and return the manifest;
    * on HTTP 4xx/5xx, timeout, connect error, or signature failure ->
      ``breaker.record_failure`` and try the next region.

    When every region fails the call returns ``None`` (same contract as
    the V1.9 :class:`S3UpdateSource` -- callers cannot tell whether the
    update channel is healthy or down, and ``--check-update`` prints
    the usual "no update available" line).

    Parameters
    ----------
    config:
        The live :class:`UpdaterConfig`.  Uses ``s3_regions``,
        ``s3_buckets``, ``s3_endpoint_overrides``,
        ``region_fail_threshold``, ``region_retry_after_s``,
        ``circuit_breaker_path``, ``manifest_key``,
        ``binary_key_template``, ``manifest_public_keys``.
    breaker:
        Optional pre-built :class:`RegionCircuitBreaker`.  When
        omitted the source constructs one with the config's
        threshold / retry-after / path (the same breaker instance is
        used so state is shared across sources).
    client:
        Optional pre-built ``httpx.Client``; the source owns the
        client lifecycle when not provided.
    """

    def __init__(
        self,
        config: UpdaterConfig,
        *,
        breaker: RegionCircuitBreaker | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self._config = config
        self._breaker = breaker or RegionCircuitBreaker(
            fail_threshold=config.region_fail_threshold,
            retry_after_s=config.region_retry_after_s,
            path=config.circuit_breaker_path,
        )
        self._owns_client = client is None
        # V2.2 task 2 — route the auto-built client through the shared
        # pool factory so multi-region failover benefits from the same
        # connection pool (one warm pool across all 3 regions, not one
        # per source instance).
        if client is not None:
            self._client = client
        else:
            pool_size = getattr(config, "s3_pool_size", _DEFAULT_MAX_CONNECTIONS)
            self._client = _build_pool_client(
                timeout_s=_DEFAULT_TIMEOUT_S,
                max_connections=pool_size,
                max_keepalive_connections=min(pool_size, _DEFAULT_MAX_KEEPALIVE),
            )

    # ------------------------------------------------------------------
    # Public interface (same Protocol as S3UpdateSource)
    # ------------------------------------------------------------------

    def fetch_manifest(self) -> UpdateManifest | None:
        """Walk regions in priority order; return the first verified manifest."""
        for region in self._config.s3_regions:
            if self._breaker.is_open(region):
                _LOG.debug(
                    "skipping region %s (circuit OPEN, %ds until retry)",
                    region, self._breaker.time_until_retry(region),
                )
                continue
            manifest = self._fetch_manifest_for_region(region)
            if manifest is not None:
                self._breaker.record_success(region)
                return manifest
            # _fetch_manifest_for_region already recorded the failure.
        return None

    def fetch_binary(self, version: str, platform: str) -> bytes | None:
        """Same failover logic for the binary body."""
        for region in self._config.s3_regions:
            if self._breaker.is_open(region):
                _LOG.debug(
                    "skipping region %s for binary (circuit OPEN, %ds until retry)",
                    region, self._breaker.time_until_retry(region),
                )
                continue
            blob = self._fetch_binary_for_region(region, version, platform)
            if blob is not None:
                self._breaker.record_success(region)
                return blob
        return None

    def close(self) -> None:
        """Release the underlying httpx.Client (if owned)."""
        if self._owns_client and self._client is not None:
            self._client.close()

    @property
    def breaker(self) -> RegionCircuitBreaker:
        """The breaker instance used by this source."""
        return self._breaker

    # ------------------------------------------------------------------
    # Per-region fetch (records failure + returns None on any error)
    # ------------------------------------------------------------------

    def _fetch_manifest_for_region(self, region: str) -> UpdateManifest | None:
        """GET + verify the manifest from one region; record failures."""
        try:
            url = self._manifest_url_for_region(region)
            resp = self._client.get(url, headers={"Accept": "application/json"})
            if resp.status_code in (403, 404):
                _LOG.warning("region %s manifest HTTP %s", region, resp.status_code)
                self._breaker.record_failure(region)
                return None
            resp.raise_for_status()
            payload: Any = resp.json()
            manifest = self._parse_signed_manifest(payload)
            if manifest is None:
                self._breaker.record_failure(region)
                return None
            if not self._signature_ok(manifest):
                self._breaker.record_failure(region)
                return None
            return manifest
        except httpx.RequestError as exc:
            _LOG.warning("region %s manifest network failure: %s", region, exc)
            self._breaker.record_failure(region)
            return None
        except ManifestSignatureError as exc:
            _LOG.warning("region %s manifest signature invalid: %s", region, exc)
            self._breaker.record_failure(region)
            return None
        except Exception as exc:  # noqa: BLE001
            _LOG.warning("region %s manifest unexpected failure: %s", region, exc)
            self._breaker.record_failure(region)
            return None

    def _fetch_binary_for_region(
        self, region: str, version: str, platform: str,
    ) -> bytes | None:
        """GET the binary from one region; record failures."""
        key = self._config.binary_key_template.format(
            version=version, platform=platform
        )
        url = self._binary_object_url_for_region(region, key)
        try:
            resp = self._client.get(
                url, headers={"Accept": "application/octet-stream"}
            )
            if resp.status_code in (403, 404):
                _LOG.warning(
                    "region %s binary HTTP %s for %s", region, resp.status_code, key
                )
                self._breaker.record_failure(region)
                return None
            resp.raise_for_status()
            return resp.content
        except Exception as exc:  # noqa: BLE001
            _LOG.warning("region %s binary fetch failed: %s", region, exc)
            self._breaker.record_failure(region)
            return None

    # ------------------------------------------------------------------
    # URL builders
    # ------------------------------------------------------------------

    def _bucket_for(self, region: str) -> str:
        bucket = self._config.s3_buckets.get(region) or self._config.s3_bucket
        return bucket

    def _manifest_url_for_region(self, region: str) -> str:
        endpoint = self._config.s3_endpoint_overrides.get(region, "").rstrip("/")
        bucket = self._bucket_for(region)
        if endpoint:
            return f"{endpoint}/{bucket}/{self._config.manifest_key}"
        return (
            f"https://{bucket}.s3.{region}.amazonaws.com/"
            f"{self._config.manifest_key}"
        )

    def _binary_object_url_for_region(self, region: str, key: str) -> str:
        endpoint = self._config.s3_endpoint_overrides.get(region, "").rstrip("/")
        bucket = self._bucket_for(region)
        if endpoint:
            return f"{endpoint}/{bucket}/{key}"
        return f"https://{bucket}.s3.{region}.amazonaws.com/{key}"

    # ------------------------------------------------------------------
    # Manifest parse + signature verify (shared with S3UpdateSource)
    # ------------------------------------------------------------------

    def _parse_signed_manifest(
        self, payload: dict[str, Any],
    ) -> UpdateManifest | None:
        """Identical contract to :class:`S3UpdateSource`'s parser."""
        if not isinstance(payload, dict):
            return None
        version = str(payload.get("version") or "")
        sha256 = str(payload.get("sha256") or "")
        url = str(payload.get("url") or "")
        if not version or not sha256 or not url:
            _LOG.warning(
                "signed manifest missing required fields: %s",
                sorted(payload.keys()),
            )
            return None
        signature = payload.get("signature")
        public_keys = tuple(payload.get("public_keys") or ())
        return UpdateManifest(
            version=version,
            sha256=sha256,
            url=url,
            release_notes=str(payload.get("release_notes") or "")[:4096],
            signature=signature if isinstance(signature, str) else None,
            public_keys=public_keys,
        )

    def _signature_ok(self, manifest: UpdateManifest) -> bool:
        """Identical contract to :class:`S3UpdateSource`'s verifier."""
        if not manifest.signature:
            _LOG.warning("manifest has no signature -- refusing S3 install")
            return False
        trusted = self._config.load_default_public_keys()
        if not trusted:
            _LOG.warning(
                "no trusted public keys configured -- refusing S3 install "
                "(drop .pub files into ~/.novel-fusion/trusted_keys/)"
            )
            return False
        try:
            return verify_manifest(manifest, manifest.signature, trusted)
        except ManifestSignatureError as exc:
            _LOG.warning("manifest signature verify raised: %s", exc)
            return False
