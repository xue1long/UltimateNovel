"""Writer -- InkOS topology agent: draft -> final chapter body.

Reference: InkOS 10-agent topology.  InkOS is AGPL-3.0-or-later;
per ADR-0003 §4.2 this module is ``idea-only`` reuse.

Input:  ``{"plan": list[dict], "pacing": list[dict], "voice": str = "default"}``
Output: ``{"chapter_body": str}`` -- chapter heading + scene blocks.
"""
from __future__ import annotations

import time
from typing import Any

from .base import Agent, AgentResult, register


@register
class Writer(Agent):
    agent_id = "Writer"

    async def run(self, inputs: dict[str, Any]) -> AgentResult:
        t_start = time.perf_counter()
        plan: list[dict[str, Any]] = inputs.get("plan", []) or []
        pacing: list[dict[str, Any]] = inputs.get("pacing", []) or []
        voice: str = inputs.get("voice", "default")

        # Build a scene -> est_words map from pacing for hints.
        word_hints: dict[str, int] = {
            str(p.get("scene", "")): int(p.get("est_words", 0))
            for p in pacing
            if isinstance(p, dict)
        }

        blocks: list[str] = ["# Chapter", ""]
        for idx, entry in enumerate(plan):
            scene_id = str(entry.get("scene", f"scene_{idx:02d}"))
            action = str(entry.get("action", "")).strip()
            character = str(entry.get("character", "narrator"))
            hint = word_hints.get(scene_id, 0)
            hint_str = f" (~{hint} words)" if hint else ""
            blocks.append(
                f"## {scene_id}{hint_str}\n\n"
                f"*({character}, voice={voice})*\n\n"
                f"{action}"
            )

        chapter_body = "\n\n".join(blocks)
        elapsed = int((time.perf_counter() - t_start) * 1000)
        return AgentResult(
            agent_id=self.agent_id,
            ok=True,
            output={
                "chapter_body": chapter_body,
                "scene_count": len(plan),
                "voice": voice,
            },
            elapsed_ms=elapsed,
            metadata={},
        )
