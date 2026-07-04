"""L7 web monolith — FastAPI backend skeleton for novel-fusion (Phase 4 W1).

This package is a thin HTTP facade over the existing novel-fusion layers:

* L1 — ``llm_adapter`` (cheap / standard / premium chat, fallback chain)
* L2 — ``memory_pkg``  (state / canon / vector / foreshadow)
* L3 — ``workflow_pkg`` (11-state state machine, commit, persist, retry)
* L5 — ``quality_gate`` (8-dim evaluator + ai-tic integration)
* L4 — ``agent_pool``  (3 fusion agents: SlopJudge / CanonGuard / ParallelProseCritic)

It exposes the public surface ``create_app()`` which is a fully testable
FastAPI factory.  All adapters live behind ``web_monolith.deps`` so the same
app can be re-used in tests with stubbed adapters.

Public API
----------
* :func:`create_app` — FastAPI app factory.
* :data:`__version__` — package version (mirrors ``pyproject.toml``).
"""
from .main import APP_VERSION, create_app

__version__ = APP_VERSION

__all__ = [
    "create_app",
    "APP_VERSION",
    "__version__",
]
