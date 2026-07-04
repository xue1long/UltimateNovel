"""Shared test fixtures for the Vue 3 frontend e2e tests."""
from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure the web-monolith src/ is on sys.path so the e2e tests can import
# web_monolith.* without a full pip install.
ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

# Also expose the L6 editor-markdown src/ so the /render endpoint can resolve
# its optional import.
EDITOR_SRC = ROOT.parent / "editor-markdown" / "src"
if str(EDITOR_SRC) not in sys.path:
    sys.path.insert(0, str(EDITOR_SRC))

# Expose the frontend root so the e2e tests can ``from e2e_tests import ...``.
FRONTEND_ROOT = Path(__file__).resolve().parents[1]
if str(FRONTEND_ROOT) not in sys.path:
    sys.path.insert(0, str(FRONTEND_ROOT))

DIST_DIR = FRONTEND_ROOT / "dist"