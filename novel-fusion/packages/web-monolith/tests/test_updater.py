"""Tests for the PyInstaller auto-update channel (ADR-0022 §7 R3 / §6.3 W6).

These tests are network-free: every httpx call is routed through a
``MockTransport`` so the suite never touches the real GitHub API.  The
atomic-swap applier is exercised against ``tmp_path`` so we can prove
the mid-update crash contract without touching the live binary.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml

from web_monolith.updater.applier import apply_update
from web_monolith.updater.checker import check_for_update
from web_monolith.updater.config import DEFAULT_UPDATE_URL, UpdaterConfig, load_config
from web_monolith.updater.downloader import (
    Sha256MismatchError,
    download_and_verify,
    os_replace_atomic,
)
from web_monolith.updater.manifest import UpdateManifest, parse_github_release


# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------


def _release_payload(version: str = "0.2.0", exe_url: str = "https://x/nf.exe",
                     sha_url: str = "https://x/nf.exe.sha256") -> dict[str, Any]:
    """Build a minimal but valid GitHub ``releases/latest`` payload."""
    return {
        "tag_name": "v" + version,
        "name": "v" + version,
        "body": "## Changes\n- new shiny binary",
        "assets": [
            {"name": "novel-fusion.exe", "browser_download_url": exe_url},
            {"name": "novel-fusion.exe.sha256", "browser_download_url": sha_url},
        ],
    }


def _mock_client(handler) -> httpx.Client:
    """Build an ``httpx.Client`` whose requests are dispatched to ``handler``."""
    transport = httpx.MockTransport(handler)
    return httpx.Client(timeout=5.0, transport=transport)


# ---------------------------------------------------------------------------
# 1. Manifest parsing
# ---------------------------------------------------------------------------


def test_manifest_parse_github_release() -> None:
    """``parse_github_release`` extracts version/url/sha from a GitHub payload."""
    payload = _release_payload("0.2.0", "https://x/nf.exe", "https://x/nf.exe.sha256")
    manifest = parse_github_release(json.dumps(payload))

    assert isinstance(manifest, UpdateManifest)
    assert manifest.version == "0.2.0"  # leading "v" stripped
    assert manifest.url == "https://x/nf.exe"
    assert manifest.sha256 == "https://x/nf.exe.sha256"
    assert "new shiny binary" in manifest.release_notes

    # Dict input path should match.
    manifest_from_dict = parse_github_release(payload)
    assert manifest_from_dict.version == manifest.version


def test_manifest_is_newer_than_semver() -> None:
    """``is_newer_than`` follows the MAJOR.MINOR.PATCH[pre] ordering.

    A pre-release of the same version is OLDER than the final:
    ``0.2.0a9 < 0.2.0 < 0.2.0b1 < 0.2.1``.
    """
    m = UpdateManifest(version="0.2.0", sha256="x", url="u")
    assert m.is_newer_than("0.1.0")
    # The final of a given MAJOR.MINOR.PATCH is newer than its pre-release.
    assert m.is_newer_than("0.2.0a9")
    # Same final version is not strictly newer.
    assert not m.is_newer_than("0.2.0")
    # A later patch beats the current final.
    assert not m.is_newer_than("0.2.1")
    # Major bump always wins.
    assert not m.is_newer_than("1.0.0")
    # A later pre-release of the same version is still older than the final.
    assert m.is_newer_than("0.2.0rc1")  # rc1 < 0.2.0
    # And a later pre-release of the next patch is still older than the
    # following final.
    later_pre = UpdateManifest(version="0.2.1", sha256="x", url="u")
    assert later_pre.is_newer_than("0.2.0")
    # ``0.2.1`` is strictly newer than its own rc (``0.2.1rc5``).
    assert later_pre.is_newer_than("0.2.1rc5")


# ---------------------------------------------------------------------------
# 2. Checker (no real network)
# ---------------------------------------------------------------------------


def test_check_for_update_no_new_version() -> None:
    """When the manifest equals the running version, return ``None``."""
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/releases/latest")
        return httpx.Response(200, json=_release_payload("0.1.0a1"))

    with _mock_client(handler) as client:
        result = check_for_update("0.1.0a1", client=client)

    assert result is None


def test_check_for_update_finds_new_version() -> None:
    """When the manifest is newer, return the parsed :class:`UpdateManifest`."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_release_payload("0.2.0"))

    with _mock_client(handler) as client:
        result = check_for_update("0.1.0a1", client=client)

    assert result is not None
    assert result.version == "0.2.0"
    assert result.url == "https://x/nf.exe"
    assert result.sha256 == "https://x/nf.exe.sha256"


def test_check_for_update_network_failure_degrades_gracefully() -> None:
    """A network exception must not propagate — return ``None`` instead."""
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("simulated offline", request=request)

    with _mock_client(handler) as client:
        # Must not raise.
        result = check_for_update("0.1.0a1", client=client)

    assert result is None


def test_check_for_update_disabled_config() -> None:
    """``enabled: False`` short-circuits before any network call."""
    cfg = UpdaterConfig(enabled=False)
    # No client provided — would fail if the checker tried to use it.
    assert check_for_update("0.1.0a1", config=cfg) is None


# ---------------------------------------------------------------------------
# 3. Downloader + SHA-256 verification
# ---------------------------------------------------------------------------


def test_downloader_sha256_verify_pass(tmp_path: Path) -> None:
    """Streaming download + correct SHA-256 yields the file on disk."""
    body = b"hello-novel-fusion-binary"
    digest = hashlib.sha256(body).hexdigest()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(".sha256"):
            return httpx.Response(200, text=f"{digest}  novel-fusion.exe\n")
        return httpx.Response(
            200,
            content=body,
            headers={"Content-Length": str(len(body))},
        )

    manifest = UpdateManifest(
        version="0.2.0", sha256=digest, url="https://x/nf.exe",
    )
    dest = tmp_path / "novel-fusion.exe.new"

    with _mock_client(handler) as client:
        result = download_and_verify(manifest, dest, client=client)

    assert result == dest
    assert dest.read_bytes() == body


def test_downloader_sha256_verify_fail(tmp_path: Path) -> None:
    """A mismatched digest must raise and remove the partial download."""
    body = b"corrupted-binary"
    manifest = UpdateManifest(
        version="0.2.0",
        sha256="0" * 64,  # intentionally wrong
        url="https://x/nf.exe",
    )
    dest = tmp_path / "novel-fusion.exe.new"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=body)

    with _mock_client(handler) as client:
        with pytest.raises(Sha256MismatchError):
            download_and_verify(manifest, dest, client=client)

    # Partial file must be cleaned up.
    assert not dest.exists()
    assert not (tmp_path / "novel-fusion.exe.new.part").exists()


def test_downloader_refuses_without_sha256(tmp_path: Path) -> None:
    """A manifest without a sidecar must be rejected outright."""
    manifest = UpdateManifest(version="0.2.0", sha256="", url="https://x/nf.exe")
    dest = tmp_path / "novel-fusion.exe.new"

    with pytest.raises(RuntimeError):
        download_and_verify(manifest, dest)


# ---------------------------------------------------------------------------
# 4. Applier + atomic swap
# ---------------------------------------------------------------------------


def test_applier_atomic_swap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``apply_update`` moves ``.new`` over ``.old`` -> live binary."""
    # Pretend the live binary is in tmp_path so we don't touch sys.executable.
    live = tmp_path / "novel-fusion.exe"
    live.write_bytes(b"OLD-BINARY")
    new = tmp_path / "novel-fusion.exe.new"
    new.write_bytes(b"NEW-BINARY")

    # _live_binary_path() returns sys.executable when frozen — patch it.
    monkeypatch.setattr(
        "web_monolith.updater.applier._live_binary_path",
        lambda _nb: live,
    )

    result = apply_update(new, restart=False)

    assert result == live
    assert live.read_bytes() == b"NEW-BINARY"
    # The previous binary is preserved as a ``.old`` sidecar (rollback target).
    assert (tmp_path / "novel-fusion.exe.old").read_bytes() == b"OLD-BINARY"
    # The ``.new`` sidecar is consumed.
    assert not new.exists()


def test_applier_rolls_back_on_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When the swap fails, the previous binary must be restored."""
    live = tmp_path / "novel-fusion.exe"
    live.write_bytes(b"OLD-BINARY")
    new = tmp_path / "novel-fusion.exe.new"
    new.write_bytes(b"NEW-BINARY")

    monkeypatch.setattr(
        "web_monolith.updater.applier._live_binary_path",
        lambda _nb: live,
    )

    def boom(_src, _dst):
        raise OSError("simulated filesystem error")

    monkeypatch.setattr("web_monolith.updater.applier.os_replace_atomic", boom)

    with pytest.raises(OSError):
        apply_update(new, restart=False)

    # The previous binary is restored from the .old sidecar.
    assert live.read_bytes() == b"OLD-BINARY"


# ---------------------------------------------------------------------------
# 5. YAML config
# ---------------------------------------------------------------------------


def test_updater_yaml_parsing_defaults(tmp_path: Path) -> None:
    """A missing YAML file yields the documented defaults."""
    cfg = load_config(tmp_path / "missing.yaml")
    assert isinstance(cfg, UpdaterConfig)
    assert cfg.enabled is True
    assert cfg.auto_apply is False
    assert cfg.channel == "stable"
    assert cfg.update_url == DEFAULT_UPDATE_URL
    assert cfg.request_timeout_s == pytest.approx(5.0)


def test_updater_yaml_parsing_overrides(tmp_path: Path) -> None:
    """A populated YAML file overrides the defaults."""
    path = tmp_path / "updater.yaml"
    path.write_text(yaml.safe_dump({
        "enabled": True,
        "auto_apply": True,
        "channel": "beta",
        "update_url": "https://selfhost.example.com/manifest",
        "request_timeout_s": 12.5,
    }))

    cfg = load_config(path)
    assert cfg.auto_apply is True
    assert cfg.channel == "beta"
    assert cfg.update_url == "https://selfhost.example.com/manifest"
    assert cfg.request_timeout_s == pytest.approx(12.5)


def test_updater_yaml_invalid_raises(tmp_path: Path) -> None:
    """A bad channel value must fail validation (Pydantic) loudly."""
    path = tmp_path / "updater.yaml"
    path.write_text("channel: nonsense-channel\n")
    with pytest.raises(Exception):
        load_config(path)


# ---------------------------------------------------------------------------
# 6. os_replace_atomic — direct sanity check
# ---------------------------------------------------------------------------


def test_os_replace_atomic_noop_same_path(tmp_path: Path) -> None:
    """A no-op when src == dst (guards against Windows in-place replace)."""
    p = tmp_path / "x"
    p.write_text("hi")
    os_replace_atomic(p, p)  # must not raise
    assert p.read_text() == "hi"


def test_os_replace_atomic_renames(tmp_path: Path) -> None:
    """Standard rename across two distinct paths."""
    src = tmp_path / "a"
    dst = tmp_path / "b"
    src.write_text("payload")
    os_replace_atomic(src, dst)
    assert not src.exists()
    assert dst.read_text() == "payload"
