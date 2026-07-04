"""Radar -- InkOS topology agent: ingest chapter and return an ink summary.

Reference: InkOS 10-agent topology (Radar/Planner/Composer/Architect/Writer/
Observer/Reflector/Normalizer/Auditor/Reviser).  InkOS is AGPL-3.0-or-later;
per ADR-0003 §4.2 this module is ``idea-only`` reuse -- the topology and
prompt structure are borrowed, the code is fresh.

Input:  ``{"body": str, "max_chars": int = 200}``
Output: ``{"summary": str, "key_points": list[str]}``
"""
from __future__ import annotations

import re
import time
from typing import Any

from .base import Agent, AgentResult, register

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?。!?\n])\s+")


@register
class Radar(Agent):
    agent_id = "Radar"

    async def run(self, inputs: dict[str, Any]) -> AgentResult:
        t_start = time.perf_counter()
        body: str = inputs.get("body", "") or ""
        max_chars: int = int(inputs.get("max_chars", 200))

        # Split into sentences and take the first 3 substantive ones as key_points.
        sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(body) if s.strip()]
        key_points = sentences[:3]

        # Summary = first max_chars characters of the body, trimmed to a word boundary.
        raw_summary = body[:max_chars].rstrip()
        if max_chars < len(body):
            # Trim to the last whitespace so we don't cut words mid-way.
            last_space = raw_summary.rfind(" ")
            if last_space > max_chars // 2:
                raw_summary = raw_summary[:last_space].rstrip()
            raw_summary += "..."

        elapsed = int((time.perf_counter() - t_start) * 1000)
        return AgentResult(
            agent_id=self.agent_id,
            ok=True,
            output={"summary": raw_summary, "key_points": key_points},
            elapsed_ms=elapsed,
            metadata={},
        )
