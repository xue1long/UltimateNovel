"""L4 Agent Pool: abstract base + registry + dispatch.

14 total agents planned (Phase 2 + Phase 4):
- 10 from InkOS topology: Radar/Planner/Composer/Architect/Writer/Observer/Reflector/Normalizer/Auditor/Reviser
- 3 fusion-specific (implemented in Phase 2): SlopJudge/CanonGuard/ParallelProseCritic
- 1 webnovel-specialized (Phase 4): ThemeAgent (oh-story-claudecode absorption)

Phase 2 delivers the base framework + 3 fusion agents.
Phase 4 adds the 10 InkOS agents + ThemeAgent.
"""

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

@dataclass(frozen=True)
class AgentResult:
    agent_id: str
    ok: bool
    output: Any
    elapsed_ms: int
    error: Optional[str] = None
    metadata: dict = field(default_factory=dict)

class Agent(ABC):
    agent_id: str

    @abstractmethod
    async def run(self, inputs: dict) -> AgentResult: ...

agent_registry: dict[str, type[Agent]] = {}

def register(agent_cls: type[Agent]) -> type[Agent]:
    agent_registry[agent_cls.__name__] = agent_cls
    return agent_cls

async def dispatch(agent_id: str, inputs: dict) -> AgentResult:
    cls = agent_registry.get(agent_id)
    if cls is None:
        return AgentResult(agent_id=agent_id, ok=False, output=None,
                          elapsed_ms=0, error=f"unknown agent: {agent_id}")
    agent = cls()
    start = time.perf_counter()
    try:
        result = await agent.run(inputs)
    except Exception as e:
        elapsed = int((time.perf_counter() - start) * 1000)
        return AgentResult(agent_id=agent_id, ok=False, output=None,
                          elapsed_ms=elapsed, error=str(e))
    return result
