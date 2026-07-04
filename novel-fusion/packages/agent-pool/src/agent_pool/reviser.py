"""Reviser -- InkOS topology agent: apply revision feedback.

Reference: InkOS 10-agent topology.  InkOS is AGPL-3.0-or-later;
per ADR-0003 §4.2 this module is ``idea-only`` reuse.

Input:  ``{"body": str, "feedback": list[str]}``
Output: ``{"revised": str, "changes": list[str]}``
"""
from __future__ import annotations

import time
from typing import Any

from .base import Agent, AgentResult, register


@register
class Reviser(Agent):
    agent_id = "Reviser"

    async def run(self, inputs: dict[str, Any]) -> AgentResult:
        t_start = time.perf_counter()
        body: str = inputs.get("body", "") or ""
        feedback: list[str] = inputs.get("feedback", []) or []

        # Reviser is a deterministic stub: append a Revision notes block
        # listing every feedback item so the human author can see what was
        # addressed.  Real revision logic lands in a follow-up task.
        changes: list[str] = list(feedback)
        notes_section = "\n\n## Revision notes\n\n" + "\n".join(
            f"- {item}" for item in feedback
        ) if feedback else ""
        revised = body.rstrip() + notes_section

        elapsed = int((time.perf_counter() - t_start) * 1000)
        return AgentResult(
            agent_id=self.agent_id,
            ok=True,
            output={
                "revised": revised,
                "changes": changes,
                "feedback_count": len(feedback),
            },
            elapsed_ms=elapsed,
            metadata={},
        )
