"""Update checker — picks :class:`GitHubUpdateSource` or :class:`S3UpdateSource`.

The checker is intentionally side-effect free: it returns
``UpdateManifest | None`` so the caller (the CLI subcommand handler)
can decide what to do with the result.  Every network call is wrapped
in a broad ``except Exception`` because the contract is "network
failure == log and continue" — a broken update channel must never
prevent the binary from booting.

V1.9 #28 (``s3_signed_update_channel``) addition
-----------------------------------------------
The original V1.8 checker was hard-coded to the GitHub ``releases/
latest`` endpoint.  V1.9 keeps that path as ``github_source`` and
adds ``s3_source`` (signed manifest + signed binary on S3 / CloudFront
fronted origin).  A small :class:`SourceManager` routes between them
based on ``UpdaterConfig.update_source``.

V2.0 #31 (``multiregion_s3_failover``) addition
-----------------------------------------------
A new ``"s3-multiregion"`` source walks three S3 regions in priority
order (``us-east-1`` -> ``eu-west-1`` -> ``ap-northeast-1``) under a
:class:`RegionCircuitBreaker` so a regional outage degrades to the
next healthy region within the same update-check call.  This is the
default ``update_source`` for V2.0 production; ``"s3"`` and
``"github"`` remain working fallbacks.
"""
from __future__ import annotations

import logging
from typing import Protocol

import httpx

from .config import UpdaterConfig
from .manifest import UpdateManifest, parse_github_release
from .s3_source import MultiRegionS3UpdateSource, S3UpdateSource

_LOG = logging.getLogger(__name__)


class UpdateSource(Protocol):
    """Interface every update source must implement.

    Both :class:`GitHubUpdateSource` and :class:`S3UpdateSource` honour
    this protocol; the V1.9 :class:`SourceManager` dispatches to
    whichever one ``UpdaterConfig.update_source`` names.
    """

    def fetch_manifest(self) -> UpdateManifest | None: ...

    def fetch_binary(self, version: str, platform: str) -> bytes | None: ...

    def close(self) -> None: ...


class GitHubUpdateSource:
    """V1.8 GitHub Releases update source (back-compat).

    Kept as a stand-alone class so the V1.8 ``test_updater.py``
    suite (which mocks the GitHub endpoint directly) keeps working
    unchanged.  V1.9 production should use :class:`S3UpdateSource`.
    """

    def __init__(
        self,
        config: UpdaterConfig,
        *,
        client: httpx.Client | None = None,
    ) -> None:
        self._config = config
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=config.request_timeout_s)

    def fetch_manifest(self) -> UpdateManifest | None:
        """Return the parsed ``releases/latest`` manifest or ``None`` on failure."""
        try:
            resp = self._client.get(
                self._config.update_url,
                headers={"Accept": "application/vnd.github+json"},
            )
            resp.raise_for_status()
            manifest = parse_github_release(resp.json())
            if not manifest.url:
                _LOG.info("update check: no binary asset in latest release")
                return None
            return manifest
        except Exception as exc:  # noqa: BLE001
            _LOG.warning("github source fetch failed: %s", exc)
            return None

    def fetch_binary(self, version: str, platform: str) -> bytes | None:
        """GitHub binary fetch — not exercised by V1.8 (the binary URL is in the manifest)."""
        # In V1.8, the manifest carries an absolute url to the asset;
        # the binary fetcher is the responsibility of ``downloader.py``.
        return None

    def close(self) -> None:
        if self._owns_client and self._client is not None:
            self._client.close()


class SourceManager:
    """Selects and caches the configured :class:`UpdateSource`.

    Lives at module scope so the CLI's ``--check-update`` and
    ``--apply-update`` paths share the same source instance — keeping
    the connection pool alive across both calls when they happen back
    to back.
    """

    def __init__(self, config: UpdaterConfig) -> None:
        self._config = config
        self._source: UpdateSource | None = None

    def source(self) -> UpdateSource:
        """Return the configured source (constructed lazily on first call)."""
        if self._source is None:
            self._source = _build_source(self._config)
        return self._source

    def close(self) -> None:
        if self._source is not None:
            self._source.close()
            self._source = None


def _build_source(config: UpdaterConfig) -> UpdateSource:
    """Construct the source named by ``config.update_source``.

    * ``"s3-multiregion"`` (V2.0 default, production) → :class:`MultiRegionS3UpdateSource`.
    * ``"s3"`` (V1.9 back-compat) → :class:`S3UpdateSource`.
    * ``"github"`` (V1.8 back-compat) → :class:`GitHubUpdateSource`.
    """
    if config.update_source == "s3-multiregion":
        _LOG.debug(
            "updater source: s3-multiregion (V2.0 production, %d regions)",
            len(config.s3_regions),
        )
        return MultiRegionS3UpdateSource(config)
    if config.update_source == "github":
        _LOG.debug("updater source: github (V1.8 back-compat)")
        return GitHubUpdateSource(config)
    _LOG.debug("updater source: s3 (V1.9 back-compat)")
    return S3UpdateSource(config)


def check_for_update(
    current_version: str,
    *,
    config: UpdaterConfig | None = None,
    client: httpx.Client | None = None,
) -> UpdateManifest | None:
    """Return a newer :class:`UpdateManifest` or ``None``.

    Parameters
    ----------
    current_version:
        The version of the running binary (e.g. ``"0.1.0a1"``).
    config:
        Optional pre-loaded config; defaults to ``UpdaterConfig()``
        which uses the public S3 / CloudFront channel (V1.9 #28).
    client:
        Optional pre-built ``httpx.Client``.  Back-compat for V1.8
        tests — when given, the V1.8 GitHub path is used regardless
        of ``config.update_source`` so the existing tests stay green.
    """
    cfg = config or UpdaterConfig()
    if not cfg.enabled:
        return None

    # V1.8 back-compat: an injected client means the test suite is
    # driving the legacy GitHub path; don't route to S3 and break it.
    if client is not None:
        return _check_github_once(current_version, cfg, client)

    manager = SourceManager(cfg)
    try:
        source = manager.source()
        manifest = source.fetch_manifest()
    finally:
        # The CLI calls ``check_for_update`` exactly once per launch,
        # so closing immediately is fine; the source's ``fetch_binary``
        # path (apply-update) rebuilds it via a fresh SourceManager.
        manager.close()

    if manifest is None:
        return None
    if not manifest.is_newer_than(current_version):
        _LOG.info("update check: up-to-date (current=%s)", current_version)
        return None
    return manifest


def _check_github_once(
    current_version: str,
    cfg: UpdaterConfig,
    http: httpx.Client,
) -> UpdateManifest | None:
    """One-shot GitHub fetch + version compare (split out for testing).

    Preserved verbatim from V1.8 so ``test_updater.py`` keeps working
    without any edits.
    """
    try:
        return _check_once(current_version, cfg, http)
    except Exception as exc:  # noqa: BLE001 — graceful degradation per ADR-0022
        _LOG.warning("update check failed: %s", exc)
        return None


def _check_once(
    current_version: str,
    cfg: UpdaterConfig,
    http: httpx.Client,
) -> UpdateManifest | None:
    """One-shot manifest fetch + version compare (split out for testing)."""
    resp = http.get(
        cfg.update_url,
        headers={"Accept": "application/vnd.github+json"},
    )
    resp.raise_for_status()
    payload = resp.json()
    manifest = parse_github_release(payload)
    if not manifest.url:
        _LOG.info("update check: no binary asset in latest release")
        return None
    if not manifest.is_newer_than(current_version):
        _LOG.info("update check: up-to-date (current=%s)", current_version)
        return None
    return manifest


__all__ = [
    "GitHubUpdateSource",
    "MultiRegionS3UpdateSource",
    "SourceManager",
    "S3UpdateSource",
    "UpdateSource",
    "check_for_update",
]
