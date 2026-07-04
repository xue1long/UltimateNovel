"""Tests for the /state and /quality route families."""
from __future__ import annotations


def test_get_project_state_404_when_missing(app):
    """``GET /state/{project_id}`` returns 404 for unknown projects."""
    _app, client = app
    resp = client.get("/state/does-not-exist")
    assert resp.status_code == 404


def test_get_project_state_returns_chapters(app):
    """``GET /state/{project_id}`` returns the project state with chapters."""
    _app, client = app
    client.post("/projects", json={"name": "S", "description": "state test"})
    client.post(
        "/chapters",
        json={"project_id": "s", "chapter_id": "c1", "title": "C1", "body_md": "x"},
    )
    resp = client.get("/state/s")
    assert resp.status_code == 200
    body = resp.json()
    assert body["project_id"] == "s"
    assert any(c["chapter_id"] == "c1" for c in body["chapters"])


def test_quality_review_returns_verdict(app):
    """``POST /quality/review`` returns a verdict + per-dim scores."""
    _app, client = app
    resp = client.post(
        "/quality/review",
        json={"chapter_id": "ch_001", "body_md": "a long chapter " * 50},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["chapter_id"] == "ch_001"
    assert body["verdict"] in {"clean", "revise", "block"}
    assert isinstance(body["per_dimension_scores"], dict)
    assert body["per_dimension_scores"]  # at least one dimension


def test_quality_verdict_caches_and_returns(app):
    """``GET /quality/verdict/{chapter_id}`` returns the cached verdict."""
    _app, client = app
    client.post(
        "/quality/review",
        json={"chapter_id": "ch_002", "body_md": "a long chapter " * 100},
    )
    resp = client.get("/quality/verdict/ch_002")
    assert resp.status_code == 200
    assert resp.json()["chapter_id"] == "ch_002"


def test_quality_verdict_404_when_no_review(app):
    """``GET /quality/verdict/{chapter_id}`` returns 404 with no cached verdict."""
    _app, client = app
    resp = client.get("/quality/verdict/never-reviewed")
    assert resp.status_code == 404
