"""FastAPI routers for the L7 web monolith (Phase 4 W1)."""
from .ab_marketplace import router as ab_marketplace_router  # V2.7 task 1 — A/B test marketplace
from .agents import router as agents_router
from .analytics import router as analytics_router  # V2.6 task 2 — per-tenant analytics
from .billing import router as billing_router  # V2.8 task 1 — Stripe test-mode billing
from .chapters import router as chapters_router
from .context import context_router  # Task 4.2 — Context Orchestration (select/format/size-estimate)
from .fanfic import router as fanfic_router  # Task 5.1 — 同人系统 (canon/au/ooc/cp)
from .gdpr import router as gdpr_router  # V2.1 task K — GDPR endpoints
from .hooks import hooks_router  # Task 5.2 — Hook Governance (admission / arbiter / lifecycle / policy / brief)
from .mobile import router as mobile_router  # V2.3 task N — mobile companion
from .projects import router as projects_router
from .quality import router as quality_router
from .snapshots import diff_router as snapshots_diff_router, router as snapshots_router  # Task 5.4 — Snapshot Manager
from .state import router as state_router
from .validation import router as validation_router  # Task 5.3 — Post-Write Validator + Foundation Reviewer
from .voice_library import router as voice_library_router  # V2.4 task Q — voice marketplace
from .voice_leaderboard import router as voice_leaderboard_router  # V2.5 task 2 — leaderboard + A/B test

__all__ = [
    "ab_marketplace_router",
    "agents_router",
    "analytics_router",
    "billing_router",
    "chapters_router",
    "context_router",  # Task 4.2 — Context Orchestration endpoints
    "fanfic_router",  # Task 5.1 — 同人系统 endpoints
    "gdpr_router",
    "hooks_router",  # Task 5.2 — Hook Governance endpoints
    "mobile_router",
    "projects_router",
    "quality_router",
    "snapshots_diff_router",  # Task 5.4 — diff endpoint
    "snapshots_router",  # Task 5.4 — Snapshot Manager endpoints
    "state_router",
    "validation_router",  # Task 5.3
    "voice_library_router",
    "voice_leaderboard_router",
]
