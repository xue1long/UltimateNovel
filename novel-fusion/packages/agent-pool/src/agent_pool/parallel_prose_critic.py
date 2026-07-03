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
            "clean" if avg >= 0.6 else ("revise" if avg >= 0.3 else "block")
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
