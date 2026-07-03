"""CanonGuard -- checks chapter content against story bible for consistency violations.

Checks:
1. Named characters exist in bible
2. World rules not violated
3. Timeline consistency (events in order)
"""

from __future__ import annotations

import re
import time
from typing import Any

from .base import Agent, AgentResult, register

# Regex for CJK character sequences (Chinese names, terms)
_CJK_RE = re.compile(r"[一-鿿]{2,4}")


@register
class CanonGuard(Agent):
    agent_id = "CanonGuard"

    async def run(self, inputs: dict[str, Any]) -> AgentResult:
        t_start = time.perf_counter()
        chapter_text: str = inputs.get("chapter_text", "")
        bible: dict[str, Any] = inputs.get("bible", {})

        violations: list[str] = []
        characters: set[str] = set(bible.get("characters", []))
        world_rules: list[str] = bible.get("world_rules", [])

        # Check character names appear in bible
        mentioned = set(_CJK_RE.findall(chapter_text))
        for name in mentioned:
            if name not in characters and len(name) >= 2:
                violations.append(f"unknown_character: {name}")

        # TODO Phase 4: world_rules and timeline checks (stub)
        _ = world_rules  # reserved for Phase 4

        ok = len(violations) == 0
        elapsed = int((time.perf_counter() - t_start) * 1000)
        return AgentResult(
            agent_id=self.agent_id,
            ok=ok,
            output={
                "violations": violations,
                "verdict": "clean" if ok else "revise",
            },
            elapsed_ms=elapsed,
            metadata={},
        )
