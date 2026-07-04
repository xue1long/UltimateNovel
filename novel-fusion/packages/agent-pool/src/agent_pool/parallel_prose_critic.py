"""ParallelProseCritic -- 3 independent review dimensions (novelist-sqlite tribunal pattern).

3 critics run in parallel via asyncio.gather:
- ProseCritic: checks rhythm, sentence variety, flow
- RedundancyCritic: detects repeated phrases, cloned paragraph structures
- ArcCritic: ensures narrative arc progression within chapter
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from .base import Agent, AgentResult, register
from .rules import load_threshold


# Verdict boundaries for the 3-dim tribunal (read from rules.json;
# safe defaults preserve the original Phase 2 behavior if rules.json is
# missing or the path is absent).
_CLEAN_THRESHOLD = load_threshold(
    "evolution_factory.novel_fusion.quality_gate.parallel_prose_critic_weights.clean_threshold",
    default=0.6,
)
_REVISE_THRESHOLD = load_threshold(
    "evolution_factory.novel_fusion.quality_gate.parallel_prose_critic_weights.revise_threshold",
    default=0.3,
)


@register
class ParallelProseCritic(Agent):
    agent_id = "ParallelProseCritic"

    async def run(self, inputs: dict[str, Any]) -> AgentResult:
        chapter_text = inputs.get("chapter_text", "")
        t_start = time.perf_counter()

        results = await asyncio.gather(
            self._prose_check(chapter_text),
            self._redundancy_check(chapter_text),
            self._arc_check(chapter_text),
        )
        scores: dict[str, float] = {
            "prose": results[0],
            "redundancy": results[1],
            "arc": results[2],
        }
        avg = sum(scores.values()) / 3
        verdict = (
            "clean" if avg >= _CLEAN_THRESHOLD else ("revise" if avg >= _REVISE_THRESHOLD else "block")
        )
        elapsed = int((time.perf_counter() - t_start) * 1000)
        return AgentResult(
            agent_id=self.agent_id,
            ok=True,
            output={
                "scores": scores,
                "avg_score": round(avg, 2),
                "verdict": verdict,
            },
            elapsed_ms=elapsed,
            metadata={},
        )

    async def _prose_check(self, text: str) -> float:
        """Stub: prose rhythm/variety check. Returns 0.8 for now (Phase 4 real)."""
        _ = text
        return 0.8

    async def _redundancy_check(self, text: str) -> float:
        """Stub: repeated phrase detection. Returns 0.7 for now (Phase 4 real)."""
        _ = text
        return 0.7

    async def _arc_check(self, text: str) -> float:
        """Stub: narrative arc check. Returns 0.9 for now (Phase 4 real)."""
        _ = text
        return 0.9
