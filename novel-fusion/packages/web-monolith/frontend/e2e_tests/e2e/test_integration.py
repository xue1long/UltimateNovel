"""E2E: FastAPI serves the built Vue 3 frontend at GET /."""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from e2e_tests import DIST_DIR

# Skip if SKIP_E2E=1 AND no dist/ is present (CI without npm install).
pytestmark = pytest.mark.skipif(
    os.environ.get("SKIP_E2E") == "1" and not DIST_DIR.exists(),
    reason="SKIP_E2E=1 and no dist/ to serve",
)


def _ensure_stub_dist() -> None:
    """Write a minimal dist/ so the integration test is independent of npm."""
    if not DIST_DIR.exists():
        DIST_DIR.mkdir(parents=True, exist_ok=True)
        (DIST_DIR / "index.html").write_text(
            "<!DOCTYPE html><html><head><title>novel-fusion</title></head>"
            "<body><div id=\"app\">novel-fusion Vue 3 stub</div></body></html>",
            encoding="utf-8",
        )


def test_root_serves_index_html() -> None:
    """GET / returns the dist/index.html (or a stub if dist is missing)."""
    _ensure_stub_dist()
    from web_monolith.main import create_app

    app = create_app()
    with TestClient(app) as client:
        resp = client.get("/")
    assert resp.status_code == 200
    body = resp.text
    assert "<!DOCTYPE html>" in body or "<!doctype html>" in body.lower()
    assert "novel-fusion" in body
    assert 'id="app"' in body