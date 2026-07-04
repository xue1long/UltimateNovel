"""Runtime helper for finding bundled data in a PyInstaller frozen binary.

When novel-fusion is shipped as a single-file ``--onefile`` distribution,
PyInstaller unpacks all ``--add-data`` files into ``sys._MEIPASS`` at
startup and deletes them on exit.  This helper lets :mod:`web_monolith`
look up those assets without caring whether it is running from a checkout
or from a frozen executable.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def get_bundle_path(rel: str) -> Path:
    """Return absolute path to a bundled data file (frozen or not).

    Args:
        rel: Path relative to the ``web-monolith`` package root on disk
            (one level up from ``src/web_monolith/``), or the
            ``_MEIPASS`` root in a frozen binary.  Use forward slashes
            (``frontend/dist``) — ``os.path.join`` normalises on Windows.

    Returns:
        Resolved :class:`pathlib.Path` to the resource.  Callers should
        check ``.exists()`` before reading — non-frozen builds may lack
        the optional frontend ``dist/`` if the Vue build has not run.

    Example:
        ``get_bundle_path("frontend/dist")`` →
        ``<repo>/novel-fusion/packages/web-monolith/frontend/dist``
    """
    if getattr(sys, "frozen", False):
        base = Path(sys._MEIPASS)  # type: ignore[attr-defined]
    else:
        # __file__ = src/web_monolith/_bundled.py; parents[2] = web-monolith/
        base = Path(__file__).resolve().parents[2]
    return base / rel


__all__ = ["get_bundle_path"]