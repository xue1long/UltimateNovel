"""FastAPI app factory + lifespan for the L7 web monolith (Phase 4 W1).

The factory wires the L1/L2/L3/L5 adapters onto ``app.state`` during
the lifespan event, then mounts the five route families.  Tests can
build a fresh app via :func:`create_app` and override the adapters by
re-assigning ``app.state.<adapter>`` before issuing requests.
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from ._bundled import get_bundle_path
from .adapters import (
    build_default_llm_adapter,
    build_default_memory_adapter,
    build_default_quality_adapter,
    build_default_workflow_adapter,
)
from .audit import get_emitter
from .auth import AuthMiddleware, MembershipRegistry, QuotaChecker
from .auth.providers import AuthProviderRegistry
from .tenancy.middleware import TenantMiddleware  # V2.6 task 2 — analytics scope guard
from .routes import (
    ab_marketplace_router,  # V2.7 task 1 — cross-tenant A/B test marketplace
    agents_router,
    analytics_router,
    billing_router,  # V2.8 task 1 — Stripe test-mode billing
    chapters_router,
    context_router,  # Task 4.2 — Context Orchestration (select/format/size-estimate)
    fanfic_router,  # Task 5.1 — 同人系统 (canon/au/ooc/cp)
    gdpr_router,
    hooks_router,  # Task 5.2 — Hook Governance
    mobile_router,
    projects_router,
    quality_router,
    snapshots_diff_router,  # Task 5.4 — snapshot diff endpoint
    snapshots_router,  # Task 5.4 — chapter snapshots + rollback
    state_router,
    validation_router,  # Task 5.3 — Post-Write Validator + Foundation Reviewer
    voice_library_router,
    voice_leaderboard_router,
)
from .ws import router as ws_router  # Phase 4 W4: WebSocket progress endpoint

APP_VERSION = "1.0.0"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialise L1/L2/L3/L5 adapters on startup; release on shutdown.

    The adapters are built lazily so a missing optional package
    (e.g. ``llm_adapter`` in CI) falls back to the in-process stub
    without aborting the boot.
    """
    app.state.llm = build_default_llm_adapter()
    app.state.memory = build_default_memory_adapter()
    app.state.workflow = build_default_workflow_adapter()
    app.state.quality_gate = build_default_quality_adapter()
    # V2.1 task K — audit emitter + membership registry (GDPR).
    # ``get_emitter`` honours a test-installed singleton so per-test
    # AuditStore (under tmp_path) is used instead of the global DB.
    app.state.audit = get_emitter()
    # V2.1 task J — replace K's in-memory placeholder with a SQLite-backed
    # registry so membership survives process restarts and stores per-project
    # roles (OWNER / CONTRIBUTOR / VIEWER).
    app.state.membership = MembershipRegistry()
    # V2.1 task J — per-project quota checker; reads ~/.novel-fusion/quotas.yaml
    # and consults the L2 adapter for storage rollups.
    app.state.quota_checker = QuotaChecker(
        l2_adapter=app.state.memory,
        audit_emitter=app.state.audit,
    )
    try:
        yield
    finally:
        # Cleanup hook — Phase 4 W1 adapters are in-process stubs so there
        # is nothing to release; kept here for W2 persistence adapters.
        for attr in (
            "llm",
            "memory",
            "workflow",
            "quality_gate",
            "audit",
            "membership",
            "quota_checker",
        ):
            if hasattr(app.state, attr):
                setattr(app.state, attr, None)


def create_app() -> FastAPI:
    """Build the FastAPI app with all five route families mounted."""
    app = FastAPI(
        title="novel-fusion Web Monolith",
        version=APP_VERSION,
        lifespan=lifespan,
    )
    # V2.1 task J — AuthMiddleware must be added BEFORE CORSMiddleware so the
    # X-User-* headers it injects are visible to downstream handlers and to
    # the CORS preflight response.
    app.add_middleware(AuthMiddleware)
    # V2.6 task 2 — TenantMiddleware enforces ``request.state.tenant_id``
    # for the analytics routes; previously the middleware existed but
    # was unmounted (tests bypass with ``TenantMiddleware.set_tenant_store_override``).
    app.add_middleware(TenantMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(projects_router)
    app.include_router(chapters_router)
    app.include_router(context_router)  # Task 4.2 — Context Orchestration
    app.include_router(state_router)
    app.include_router(agents_router)
    app.include_router(quality_router)
    app.include_router(fanfic_router)  # Task 5.1 — 同人系统 (canon/au/ooc/cp)
    app.include_router(gdpr_router)  # V2.1 task K — GDPR endpoints
    app.include_router(hooks_router)  # Task 5.2 — Hook Governance
    app.include_router(mobile_router)  # V2.3 task N — mobile companion
    app.include_router(voice_library_router)  # V2.4 task Q — voice marketplace
    app.include_router(voice_leaderboard_router)  # V2.5 task 2 — leaderboard + A/B tests
    app.include_router(analytics_router)  # V2.6 task 2 — per-tenant analytics dashboard API
    app.include_router(ab_marketplace_router)  # V2.7 task 1 — cross-tenant A/B test marketplace
    app.include_router(billing_router)  # V2.8 task 1 — Stripe test-mode billing
    app.include_router(validation_router)  # Task 5.3 — Post-Write Validator + Foundation Reviewer
    app.include_router(snapshots_router)  # Task 5.4 — state snapshot CRUD + rollback
    app.include_router(snapshots_diff_router)  # Task 5.4 — /snapshots/diff
    app.include_router(ws_router)  # Phase 4 W4

    @app.get("/healthz", tags=["meta"])
    def healthz() -> dict[str, str]:
        """Liveness probe — returns 200 with the app version."""
        return {"status": "ok", "version": APP_VERSION}

    # Phase 4 W2 — mount the Vue 3 frontend dist/ if it has been built.
    # The static mount is intentionally last so the API routes above win
    # every collision.  Missing dist/ is a no-op so tests/CI without npm
    # still work.  Phase 4 W5–W6: ``get_bundle_path`` resolves the dist
    # under ``sys._MEIPASS`` when running from a PyInstaller binary.
    # NB: ``get_bundle_path`` anchors at the package root
    # (``web_monolith/src/web_monolith/``), so the call passes the path
    # *relative to that root* — i.e. ``frontend/dist``, not the full
    # ``web_monolith/frontend/dist``.
    _static_dir = get_bundle_path("frontend/dist")
    if _static_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(_static_dir), html=True), name="static")

    return app


# Phase 4 W5 — uvicorn entrypoint expects a module-level ``app`` attribute
# (``uvicorn web_monolith.main:app`` in the Dockerfile / systemd unit).
# Lazy-init so ``from web_monolith import app`` doesn't pay the FastAPI
# construction cost on every test that only wants the package.
app: FastAPI = create_app()


__all__ = ["APP_VERSION", "create_app", "lifespan", "app"]
