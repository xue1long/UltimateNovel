"""Tests for the /projects route family."""
from __future__ import annotations


def test_create_project(app):
    """POST /projects creates a new project and returns 201."""
    _app, client = app
    resp = client.post(
        "/projects",
        json={"name": "Test Novel", "description": "Phase 4 W1 test"},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["name"] == "Test Novel"
    assert body["description"] == "Phase 4 W1 test"
    assert "id" in body
    assert "created_at" in body


def test_list_projects_returns_created(app):
    """GET /projects returns the list of created projects."""
    _app, client = app
    client.post("/projects", json={"name": "A", "description": ""})
    client.post("/projects", json={"name": "B", "description": "second"})
    resp = client.get("/projects")
    assert resp.status_code == 200
    body = resp.json()
    assert isinstance(body, list)
    names = {p["name"] for p in body}
    assert {"A", "B"}.issubset(names)


def test_get_project_returns_one(app):
    """GET /projects/{id} returns the project with that id."""
    _app, client = app
    create = client.post("/projects", json={"name": "Solo", "description": "x"})
    project_id = create.json()["id"]
    resp = client.get(f"/projects/{project_id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == project_id


def test_get_project_404_when_missing(app):
    """GET /projects/{id} returns 404 for unknown ids."""
    _app, client = app
    resp = client.get("/projects/does-not-exist")
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"]


def test_create_project_rejects_unknown_field(app):
    """``extra=forbid`` on ``ProjectCreate`` rejects unknown fields with 422."""
    _app, client = app
    resp = client.post(
        "/projects",
        json={"name": "X", "description": "", "unknown": "boom"},
    )
    assert resp.status_code == 422
