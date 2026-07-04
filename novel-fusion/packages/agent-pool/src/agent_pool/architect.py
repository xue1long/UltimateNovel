"""Architect -- InkOS topology agent: outline -> pacing.json + outline.md.

Reference: InkOS 10-agent topology.  InkOS is AGPL-3.0-or-later;
per ADR-0003 §4.2 this module is ``idea-only`` reuse.

Input:  ``{"outline": str}``
Output: ``{"pacing": list[dict], "outline_md": str}`` -- pacing entries
        carry ``scene``, ``est_words``, ``est_chars``; outline_md is the
        cleaned H2-split outline rendered back to markdown.
"""
from __future__ import annotations

import re
import time
from typing import Any

from .base import Agent, AgentResult, register

_HEADING_RE = re.compile(r"^##\s+(.+?)$", re.MULTILINE)


@register
class Architect(Agent):
    agent_id = "Architect"

    async def run(self, inputs: dict[str, Any]) -> AgentResult:
        t_start = time.perf_counter()
        outline: str = inputs.get("outline", "") or ""

        sections = _HEADING_RE.split(outline)
        pacing: list[dict[str, Any]] = []
        rendered: list[str] = []

        idx = 0
        for i in range(1, len(sections), 2):
            heading = sections[i].strip()
            body = sections[i + 1].strip() if i + 1 < len(sections) else ""
            est_chars = len(body)
            # Rough word-count heuristic: 200 chars ~ 100 EN words OR ~100 CJK chars.
            est_words = max(1, round(est_chars / 2.0))
            pacing.append({
                "scene": f"scene_{idx:02d}",
                "heading": heading,
                "est_chars": est_chars,
                "est_words": est_words,
            })
            rendered.append(f"## {heading}\n\n{body}")
            idx += 1

        # Outline had no H2 headings -- one synthetic scene.
        if not pacing and outline.strip():
            est_chars = len(outline.strip())
            pacing.append({
                "scene": "scene_00",
                "heading": "Outline",
                "est_chars": est_chars,
                "est_words": max(1, round(est_chars / 2.0)),
            })
            rendered.append(outline.strip())

        outline_md = "\n\n".join(rendered)
        elapsed = int((time.perf_counter() - t_start) * 1000)
        return AgentResult(
            agent_id=self.agent_id,
            ok=True,
            output={"pacing": pacing, "outline_md": outline_md},
            elapsed_ms=elapsed,
            metadata={},
        )
