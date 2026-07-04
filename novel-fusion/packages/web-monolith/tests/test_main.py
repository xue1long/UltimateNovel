"""Tests for the FastAPI app factory + /healthz + OpenAPI schema."""
from __future__ import annotations


def test_create_app_returns_fastapi_instance():
    """``create_app()`` returns a real ``FastAPI`` instance."""
    from fastapi import FastAPI

    from web_monolith.main import APP_VERSION, create_app

    app = create_app()
    assert isinstance(app, FastAPI)
    assert app.title == "novel-fusion Web Monolith"
    assert app.version == APP_VERSION


def test_healthz_returns_ok(app):
    """``GET /healthz`` returns 200 + ``{status: ok, version: ...}``."""
    _application, client = app
    resp = client.get("/healthz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["version"] == "1.0.0"


def test_openapi_schema_is_generated(app):
    """``/openapi.json`` returns a 3.1 spec with all 5 route families."""
    _application, client = app
    resp = client.get("/openapi.json")
    assert resp.status_code == 200
    schema = resp.json()
    assert schema["openapi"].startswith("3.")
    paths = schema["paths"]
    # /projects, /chapters, /state, /agents, /quality should all be mounted.
    for prefix in ("/projects", "/chapters", "/state", "/agents", "/quality"):
        assert any(p.startswith(prefix) for p in paths), f"missing {prefix} in OpenAPI"


def test_cors_middleware_attached():
    """CORS middleware is added so browsers can call the API in dev."""
    from web_monolith.main import create_app

    app = create_app()
    # FastAPI stores middleware as a stack; we just check at least one
    # middleware class is CORSMiddleware.
    from fastapi.middleware.cors import CORSMiddleware

    middleware_classes = [m.cls for m in app.user_middleware]
    assert CORSMiddleware in middleware_classes
