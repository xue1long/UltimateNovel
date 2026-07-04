"""Update applier — atomic swap + (optional) restart.

The applier is responsible for the destructive half of the update:
moving the just-downloaded ``.new`` sidecar over the live binary,
cleaning up the previous ``.old`` sidecar, and (when requested)
re-execing the new binary.

The mid-update crash contract (ADR-0022 §7 R3):
* The downloader writes to ``<bin>.new``.
* The applier first renames ``<bin>`` to ``<bin>.old`` — only then
  does it ``os.replace()`` ``<bin>.new`` -> ``<bin>``.
* If the process dies between those two renames, on the next boot
  the live ``<bin>`` is still the old (working) binary, the
  ``<bin>.old`` is a dead copy, and ``<bin>.new`` is the partial new
  one.  The next update run will clean up ``<bin>.old`` and retry.
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from .downloader import os_replace_atomic

_LOG = logging.getLogger(__name__)


def apply_update(new_binary: Path, *, restart: bool = False) -> Path:
    """Atomically swap ``new_binary`` over the live binary.

    Parameters
    ----------
    new_binary:
        Path to the freshly downloaded ``.new`` sidecar.  This is
        the *only* thing that gets renamed; the function figures
        out where the live binary lives.
    restart:
        When ``True``, the current process is replaced (via
        :func:`restart_into_new_binary`) with the freshly-installed
        binary.  This is what the ``--apply-update`` subcommand
        passes; the bare ``--check-update`` flow leaves it ``False``
        so the running server keeps serving traffic.

    Returns
    -------
    The path to the now-live binary (after the swap).  When
    ``restart=True`` this function does not return at all — control
    transfers to the new process.
    """
    new_binary = Path(new_binary).resolve()
    if not new_binary.is_file():
        raise FileNotFoundError(f"new binary not found: {new_binary}")

    live = _live_binary_path(new_binary)
    if not live.is_file():
        # Source-tree dev (no PyInstaller bundle) — there is no live
        # binary to swap over.  Just rename the sidecar in place.
        _LOG.info("apply_update: no live binary; promoting sidecar in place")
        final = new_binary.with_suffix("")
        os_replace_atomic(new_binary, final)
        return final

    old_sidecar = live.with_suffix(live.suffix + ".old")
    # Clean any leftover ``.old`` from a previous botched swap.
    if old_sidecar.is_file():
        try:
            old_sidecar.unlink()
        except OSError as exc:  # pragma: no cover — best-effort cleanup
            _LOG.warning("could not remove stale .old sidecar: %s", exc)

    # On Windows the running binary cannot be replaced in place, so
    # we move it aside first.  On POSIX this is effectively a no-op
    # (os.replace atomically swaps), but doing it the same way keeps
    # the contract uniform across platforms.
    try:
        os.replace(live, old_sidecar)
    except OSError:
        # POSIX: ``os.replace`` on the running executable is allowed;
        # the except branch is here purely for symmetry / paranoia.
        old_sidecar = live  # type: ignore[assignment]

    try:
        os_replace_atomic(new_binary, live)
    except Exception:
        # Rollback: move the old binary back into place so we never
        # leave the user with a missing executable.
        if old_sidecar.is_file() and old_sidecar != live:
            try:
                os.replace(old_sidecar, live)
            except OSError:  # pragma: no cover — last-ditch effort
                pass
        raise

    _LOG.info("update applied: %s (previous saved as %s)", live, old_sidecar)

    if restart:
        restart_into_new_binary(live)

    return live


def restart_into_new_binary(binary: Path) -> None:
    """Replace the current process with ``binary`` (POSIX + Windows).

    On POSIX we use :func:`os.execvp`.  On Windows there is no
    true ``exec``; we spawn the new binary with the same argv and
    exit the current process — the new binary is detached so it
    survives our exit.
    """
    binary = Path(binary).resolve()
    if not binary.is_file():
        raise FileNotFoundError(f"binary not found: {binary}")
    _LOG.info("restarting into %s", binary)
    if os.name == "nt":  # pragma: no cover — exercised on Windows only
        import subprocess

        subprocess.Popen([str(binary), *sys.argv[1:]], close_fds=True)
        sys.exit(0)
    os.execvp(str(binary), [str(binary), *sys.argv[1:]])


def _live_binary_path(new_binary: Path) -> Path:
    """Resolve the path of the live binary being updated.

    For a PyInstaller bundle the live binary is the same name as
    ``sys.executable`` minus the trailing ``.new`` / ``.old`` suffix.
    For source-tree dev (``python -m web_monolith``) there is no
    live binary and we return a non-existent path so the applier
    degrades to an in-place rename.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve()
    # Source-tree fallback: strip the trailing ``.new`` if any.
    if new_binary.suffix == ".new":
        return new_binary.with_suffix("")
    return new_binary


__all__ = ["apply_update", "restart_into_new_binary"]
