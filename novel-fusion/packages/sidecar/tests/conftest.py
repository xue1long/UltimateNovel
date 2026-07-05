"""Pytest config — make ``workflow_pkg`` + ``sidecar`` importable without installing.

Test layout:  ``novel-fusion/packages/sidecar/tests/conftest.py``
Siblings:     ``novel-fusion/packages/{workflow-engine,sidecar}/src/``

So parents[0]=tests, parents[1]=sidecar, parents[2]=packages, parents[3]=novel-fusion.
"""
from __future__ import annotations

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
# In pytest's collection context, parents[0]=sidecar/, parents[1]=packages/, parents[2]=novel-fusion/
_SIDECAR_SRC = _HERE.parents[0] / "src"  # sidecar/src
_WF_SRC = _HERE.parents[1] / "workflow-engine" / "src"  # packages/workflow-engine/src
for p in (str(_WF_SRC), str(_SIDECAR_SRC)):
    if p not in sys.path:
        sys.path.insert(0, p)