"""Composer -- InkOS topology agent: plan -> scene-level prose draft.

Reference: InkOS 10-agent topology.  InkOS is AGPL-3.0-or-later;
per ADR-0003 §4.2 this module is ``idea-only`` reuse.

Input:  ``{"plan": list[dict], "voice": str = "default"}``
Output: ``{"draft": str}`` -- the concatenated scene drafts.
"""
from __future__ import annotations

import time
from typing import Any

from .base import Agent, AgentResult, register


@register
class Composer(Agent):
    agent_id = "Composer"

    async def run(self, inputs: dict[str, Any]) -> AgentResult:
        t_start = time.perf_counter()
        plan: list[dict[str, Any]] = inputs.get("plan", []) or []
        voice: str = inputs.get("voice", "default")

        parts: list[str] = []
        for entry in plan:
            scene = str(entry.get("scene", "scene"))
            action = str(entry.get("action", "")).strip()
            character = str(entry.get("character", "")).strip()
            paragraph = (
                f"[{scene}] [{character or 'narrator'}/{voice}] "
                f"{action}"
            )
            parts.append(paragraph)

        draft = "\n\n".join(parts) if parts else ""

        elapsed = int((time.perf_counter() - t_start) * 1000)
        return AgentResult(
            agent_id=self.agent_id,
            ok=True,
            output={
                "draft": draft,
                "scene_count": len(plan),
                "voice": voice,
            },
            elapsed_ms=elapsed,
            metadata={},
        )
