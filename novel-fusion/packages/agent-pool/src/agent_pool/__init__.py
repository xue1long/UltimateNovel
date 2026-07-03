from .base import Agent, AgentResult, agent_registry, register, dispatch
from .slop_judge import SlopJudge
from .canon_guard import CanonGuard
from .parallel_prose_critic import ParallelProseCritic

__all__ = ["Agent", "AgentResult", "agent_registry", "register", "dispatch",
           "SlopJudge", "CanonGuard", "ParallelProseCritic"]
__version__ = "0.1.0"
