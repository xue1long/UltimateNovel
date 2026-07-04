from .base import Agent, AgentResult, agent_registry, register, dispatch
from .slop_judge import SlopJudge
from .canon_guard import CanonGuard
from .parallel_prose_critic import ParallelProseCritic
# Phase 4 W4 — InkOS 10-agent topology + ThemeAgent (MIT oh-story-claudecode)
from .radar import Radar
from .planner import Planner
from .composer import Composer
from .architect import Architect
from .writer import Writer
from .observer import Observer
from .reflector import Reflector
from .normalizer import Normalizer
from .auditor import Auditor
from .reviser import Reviser
from .theme_agent import ThemeAgent

__all__ = [
    "Agent", "AgentResult", "agent_registry", "register", "dispatch",
    # Phase 2 — fusion-specific agents
    "SlopJudge", "CanonGuard", "ParallelProseCritic",
    # Phase 4 W4 — InkOS topology agents
    "Radar", "Planner", "Composer", "Architect", "Writer",
    "Observer", "Reflector", "Normalizer", "Auditor", "Reviser",
    # Phase 4 W4 — webnovel theme agent (oh-story-claudecode MIT)
    "ThemeAgent",
]
__version__ = "1.0.0"
