"""Local conftest: make ``publishing_cover_scheduler`` + cross-package deps importable.

Adds the package's own ``src/`` directory + sibling package src/
directories to ``sys.path``. Lets ``pytest`` collect tests when the
package isn't pip-installed (CI splits, fresh checkouts, etc.) and
cross-package imports (``workflow_pkg.persist``, ``web_monolith.ws``,
``llm_adapter``) resolve.

The root ``novel-fusion/conftest.py`` does the same when ``pytest`` is
launched from the repo root with ``packages/*/tests`` as testpaths, but
launching pytest directly inside this package (dev workflow) needs an
explicit local conftest.
"""
from __future__ import annotations

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_PKG = _HERE.parent
_NOVEL_FUSION_PKGS = _PKG.parent  # novel-fusion/packages/

# Insert this package's src/ first.
_pkg_src = _PKG / "src"
if _pkg_src.is_dir():
    spath = str(_pkg_src)
    if spath not in sys.path:
        sys.path.insert(0, spath)

# Then each sibling package's src/.
for sibling in (
    "workflow-engine",
    "llm-adapter",
    "web-monolith",
    "memory",
):
    sibling_src = _NOVEL_FUSION_PKGS / sibling / "src"
    if sibling_src.is_dir():
        spath = str(sibling_src)
        if spath not in sys.path:
            sys.path.insert(0, spath)
