"""E2E: POST /chapters/{id}/render invokes the L6 editor-markdown pipeline."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


def test_render_endpoint_returns_html_with_h1() -> None:
    """A simple markdown body renders into HTML containing a heading tag."""
    from web_monolith.main import create_app

    app = create_app()
    with TestClient(app) as client:
        # Create the chapter first so the route's auto-upsert path is exercised.
        client.post(
            "/chapters",
            json={
                "project_id": "p_l6",
                "chapter_id": "c_l6",
                "title": "L6 Render",
                "body_md": "",
            },
        )
        resp = client.post(
            "/chapters/c_l6/render",
            json={
                "project_id": "p_l6",
                "body_md": "# L6 Heading\n\nA paragraph.",
            },
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["chapter_id"] == "c_l6"
    assert "<h1>" in body["html"]
    # Either rendered with mistune (preferred) or with the minimal fallback —
    # both must contain a `<h1>` since the body starts with `# L6 Heading`.
    assert "L6 Heading" in body["html"]


def test_render_endpoint_protocol_field() -> None:
    """The response echoes the requested protocol."""
    from web_monolith.main import create_app

    app = create_app()
    with TestClient(app) as client:
        resp = client.post(
            "/chapters/c1/render",
            json={"project_id": "p1", "body_md": "x", "protocol": "tiptap"},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["protocol"] == "tiptap"