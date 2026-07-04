"""``/agents`` routes — list + invoke L4 fusion agents (Phase 4 W4).

W1 shipped 4 stub agents.  W4 wires the route to the real
``agent_pool`` registry so all 14 agents (3 fusion-specific + 10
InkOS topology + 1 oh-story theme agent) are exposed.

Invoke runs the agent via ``agent_pool.dispatch`` synchronously and
caches the :class:`AgentInvokeResponse` so ``GET .../result/{task_id}``
can return it.  Per the W4 contract the response is still 202 with a
``task_id``; the body now contains the real agent output instead of
the W1 stub.
"""
from __future__ import annotations

import asyncio
import threading
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status

try:
    from agent_pool import agent_registry, dispatch  # type: ignore[import-not-found]
except Exception:  # pragma: no cover -- agent_pool not installed in CI
    agent_registry = {}
    async def dispatch(agent_id: str, inputs: dict[str, Any]):  # type: ignore[no-redef]
        from agent_pool.base import AgentResult  # type: ignore[import-not-found]
        return AgentResult(
            agent_id=agent_id, ok=False, output=None, elapsed_ms=0,
            error="agent_pool not importable",
        )

from ..audit import AuditEmitter
from ..auth import Role, require_auth, require_role
from ..deps import get_audit
from ..routes.gdpr import get_caller
from ..schemas import AgentInvokeRequest, AgentInvokeResponse

router = APIRouter(prefix="/agents", tags=["agents"])

# Short, human-friendly description for each agent_id.  Used by GET /agents.
_AGENT_DESCRIPTIONS: dict[str, str] = {
    # Phase 2 fusion-specific
    "SlopJudge": "Mechanical regex + LLM-judge for AI-tic prose slop",
    "CanonGuard": "Per-paragraph story-bible consistency check",
    "ParallelProseCritic": "3-perspective tribunal prose critique",
    # Phase 4 W4 InkOS topology
    "Radar": "Ingest chapter, return ink summary + key points",
    "Planner": "Outline beats -> chapter scene plan",
    "Composer": "Plan -> scene-level prose draft",
    "Architect": "Outline -> pacing.json + outline.md",
    "Writer": "Draft -> final chapter body",
    "Observer": "Detect loop / repetition in body",
    "Reflector": "LLM-judge stub for tone, voice, intent",
    "Normalizer": "Cleanup whitespace, punctuation",
    "Auditor": "Meta-review of all 13 stages",
    "Reviser": "Apply revision feedback",
    # Phase 4 W4 oh-story-claudecode (MIT)
    "ThemeAgent": "Webnovel hot-topic analysis (mock toplist)",
}

# Map the route's lowercase slug to the registry's PascalCase class name.
_SLUG_TO_CLASS: dict[str, str] = {
    "slop_judge": "SlopJudge",
    "canon_guard": "CanonGuard",
    "parallel_prose_critic": "ParallelProseCritic",
    "base": "Base",  # legacy W1 stub; resolves to "Base" if present
    "radar": "Radar",
    "planner": "Planner",
    "composer": "Composer",
    "architect": "Architect",
    "writer": "Writer",
    "observer": "Observer",
    "reflector": "Reflector",
    "normalizer": "Normalizer",
    "auditor": "Auditor",
    "reviser": "Reviser",
    "theme_agent": "ThemeAgent",
}

# In-memory task store keyed by task_id.
_TASKS: dict[str, AgentInvokeResponse] = {}
_TASKS_LOCK = threading.RLock()


def _class_for_slug(slug: str) -> str | None:
    """Resolve a URL slug (lowercase_snake) to the registered class name."""
    return _SLUG_TO_CLASS.get(slug)


def _list_agents() -> list[dict[str, str]]:
    """Build the GET /agents response from the live registry."""
    items: list[dict[str, str]] = []
    for slug, class_name in sorted(_SLUG_TO_CLASS.items()):
        if class_name not in agent_registry:
            continue
        items.append({
            "name": slug,
            "class": class_name,
            "description": _AGENT_DESCRIPTIONS.get(class_name, ""),
        })
    return items


@router.get("", response_model=list[dict[str, str]])
def list_agents() -> list[dict[str, str]]:
    """Return all registered L4 agents (14 total after Phase 4 W4)."""
    return _list_agents()


@router.post(
    "/{name}/invoke",
    response_model=AgentInvokeResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[
        Depends(require_role(Role.EDITOR)),
    ],
)
async def invoke_agent(
    name: str,
    payload: AgentInvokeRequest,
    request: Request,
    audit: AuditEmitter = Depends(get_audit),
    _user=Depends(require_auth),
) -> AgentInvokeResponse:
    """Invoke an agent and cache its result for later retrieval."""
    class_name = _class_for_slug(name)
    if class_name is None or class_name not in agent_registry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"agent {name!r} not registered",
        )
    task_id = uuid.uuid4().hex
    inputs: dict[str, Any] = dict(payload.inputs or {})

    try:
        result = await dispatch(class_name, inputs)
    except Exception as exc:  # pragma: no cover -- defensive
        response = AgentInvokeResponse(
            task_id=task_id, status="block", result=None, error=str(exc),
        )
    else:
        if result.ok:
            response = AgentInvokeResponse(
                task_id=task_id,
                status="clean",
                result=result.output if isinstance(result.output, dict) else {"value": result.output},
                error=None,
            )
        else:
            response = AgentInvokeResponse(
                task_id=task_id, status="block",
                result=None, error=result.error or "agent run failed",
            )

    with _TASKS_LOCK:
        _TASKS[task_id] = response
    # V2.1 task K — record the agent invocation in the audit chain.
    caller = get_caller(request)
    audit.on_agent_invoke(
        actor_id=caller.user_id,
        agent_name=name,
        task_id=task_id,
        ip_address=caller.ip,
    )
    return response


@router.get("/{name}/result/{task_id}", response_model=AgentInvokeResponse)
def get_agent_result(
    name: str,
    task_id: str,
) -> AgentInvokeResponse:
    """Return the cached result for a previously-invoked task."""
    class_name = _class_for_slug(name)
    if class_name is None or class_name not in agent_registry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"agent {name!r} not registered",
        )
    with _TASKS_LOCK:
        response = _TASKS.get(task_id)
    if response is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"task {task_id!r} not found",
        )
    return response
