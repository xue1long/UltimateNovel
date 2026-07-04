"""Update downloader — streams a binary to disk + verifies SHA-256.

The downloader streams the response in 64 KiB chunks (so we never
buffer a 27 MB binary in memory) and computes a SHA-256 digest in
the same pass.  The download is *not* considered complete until the
digest matches the expected hex string from the manifest; a mismatch
removes the partial file so the user is never left with a corrupt
``.new`` sidecar.
"""
from __future__ import annotations

import hashlib
import logging
import shutil
from pathlib import Path
from typing import Callable

import httpx

from .manifest import UpdateManifest

_LOG = logging.getLogger(__name__)

#: Stream chunk size — matches ``shutil.copyfileobj``'s default and
#: keeps peak memory below 100 KiB for a streaming download.
_CHUNK_SIZE = 64 * 1024

#: Public callback signature: ``progress(bytes_done, bytes_total)``.
#: ``bytes_total`` may be ``None`` when the upstream did not send a
#: ``Content-Length`` header.
ProgressCallback = Callable[[int, int | None], None]


def download_and_verify(
    manifest: UpdateManifest,
    dest: Path,
    *,
    client: httpx.Client | None = None,
    on_progress: ProgressCallback | None = None,
) -> Path:
    """Download ``manifest.url`` to ``dest`` and verify its SHA-256.

    Returns the path to the verified file.  Raises
    :class:`Sha256MismatchError` when the digest does not match and
    :class:`RuntimeError` when the manifest is missing a sidecar.
    """
    if not manifest.sha256:
        raise RuntimeError(
            "manifest is missing a .sha256 sidecar; refusing to install"
        )

    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")

    owns_client = client is None
    http = client or httpx.Client(timeout=30.0, follow_redirects=True)
    try:
        with http.stream("GET", manifest.url) as resp:
            resp.raise_for_status()
            total = _content_length(resp.headers.get("Content-Length"))
            hasher = hashlib.sha256()
            done = 0
            with tmp.open("wb") as handle:
                for chunk in resp.iter_bytes(chunk_size=_CHUNK_SIZE):
                    if not chunk:
                        continue
                    handle.write(chunk)
                    hasher.update(chunk)
                    done += len(chunk)
                    if on_progress is not None:
                        on_progress(done, total)
        digest = hasher.hexdigest().lower()
        expected = manifest.sha256.strip().lower().split()[0]  # tolerate "hash filename"
        if digest != expected:
            try:
                tmp.unlink()
            except OSError:
                pass
            raise Sha256MismatchError(
                f"SHA-256 mismatch: expected {expected}, got {digest}"
            )
        # Atomic promote: ``.part`` -> final destination.
        os_replace_atomic(tmp, dest)
        _LOG.info("update downloaded: %s (%d bytes)", dest, done)
        return dest
    finally:
        if owns_client:
            http.close()


def _content_length(header_value: str | None) -> int | None:
    if not header_value:
        return None
    try:
        return int(header_value)
    except ValueError:
        return None


def os_replace_atomic(src: Path, dst: Path) -> None:
    """``os.replace`` wrapper that is a no-op when ``src == dst``.

    On Windows ``os.replace`` will fail with ``PermissionError`` if
    the destination is currently executing (which it is — that's the
    whole point of the auto-updater).  The :func:`applier` module
    works around that by renaming the live binary to a ``.old``
    sidecar first, so by the time we get here the move is safe.
    """
    if src == dst:
        return
    # ``shutil.move`` falls back to copy+unlink across volumes; we
    # use ``os.replace`` directly to keep the rename atomic on the
    # same filesystem (the case we care about for sidecar downloads).
    import os

    os.replace(src, dst)


class Sha256MismatchError(RuntimeError):
    """Raised when the downloaded binary's SHA-256 does not match the manifest."""


__all__ = [
    "ProgressCallback",
    "Sha256MismatchError",
    "download_and_verify",
    "os_replace_atomic",
]


# Re-export ``shutil`` for callers that want to use ``shutil.copy`` etc.
_ = shutil  # keep the import live; helps test mocks that patch it
