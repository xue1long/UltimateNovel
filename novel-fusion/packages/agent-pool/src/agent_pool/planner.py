"""Planner -- InkOS topology agent: outline beats -> chapter plan.

Reference: InkOS 10-agent topology.  InkOS is AGPL-3.0-or-later;
per ADR-0003 §4.2 this module is ``idea-only`` reuse.

Input:  ``{"outline": str, "chapter_id": str}``
Output: ``{"plan": list[dict]}`` -- each plan entry has ``scene``,
        ``action``, ``character`` keys.
"""
from __future__ import annotations

import re
import time
from typing import Any

from .base import Agent, AgentResult, register

_HEADING_RE = re.compile(r"^##\s+(.+?)$", re.MULTILINE)


@register
class Planner(Agent):
    agent_id = "Planner"

    async def run(self, inputs: dict[str, Any]) -> AgentResult:
        t_start = time.perf_counter()
        outline: str = inputs.get("outline", "") or ""
        chapter_id: str = inputs.get("chapter_id", "")

        # Split the outline on H2 headings; treat each as a scene.
        sections = _HEADING_RE.split(outline)
        # First chunk is the text before the first heading -- skip if empty.
        plan: list[dict[str, Any]] = []
        idx = 0
        for i in range(1, len(sections), 2):
            heading = sections[i].strip()
            body = sections[i + 1].strip() if i + 1 < len(sections) else ""
            first_sentence = body.split("\n", 1)[0].strip() if body else ""
            # Heuristic: pull the first CJK name (2-4 chars) from the body as
            # the focal character; fall back to the chapter id when none found.
            m = re.search(r"[一-鿿]{2,4}", body)
            character = m.group(0) if m else chapter_id
            plan.append({
                "scene": f"scene_{idx:02d}",
                "action": first_sentence or heading,
                "character": character,
                "heading": heading,
            })
            idx += 1

        # If no H2 headings were found, fall back to a single scene covering
        # the whole outline -- keeps the planner useful for short outlines.
        if not plan and outline.strip():
            plan.append({
                "scene": "scene_00",
                "action": outline.strip().split("\n", 1)[0],
                "character": chapter_id,
                "heading": "Outline",
            })

        elapsed = int((time.perf_counter() - t_start) * 1000)
        return AgentResult(
            agent_id=self.agent_id,
            ok=True,
            output={"plan": plan, "chapter_id": chapter_id},
            elapsed_ms=elapsed,
            metadata={},
        )
