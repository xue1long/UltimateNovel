"""Root conftest: add all novel-fusion package src/ directories to sys.path.

Each package uses a src/ layout but ships its own tests/ directory; pytest's
rootdir discovery does not prepend src/ to sys.path automatically. This
conftest walks `packages/*/src` once and inserts each one ahead of site-packages
so test files can `from <pkg> import ...` directly.
"""
from __future__ import annotations

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_PKG_ROOT = _HERE / "packages"
if _PKG_ROOT.is_dir():
    for src_dir in sorted(_PKG_ROOT.glob("*/src")):
        spath = str(src_dir)
        if spath not in sys.path:
            sys.path.insert(0, spath)
