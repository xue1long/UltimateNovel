"""Normalizer -- InkOS topology agent: cleanup whitespace and punctuation.

Reference: InkOS 10-agent topology.  InkOS is AGPL-3.0-or-later;
per ADR-0003 §4.2 this module is ``idea-only`` reuse.

Input:  ``{"body": str}``
Output: ``{"normalized": str, "edits": int}``
"""
from __future__ import annotations

import re
import time
from typing import Any

from .base import Agent, AgentResult, register

_TRIPLE_NL_RE = re.compile(r"\n{3,}")
_DOUBLE_FULLSTOP_RE = re.compile(r"([。!?,;；！？，、])\1+")
_SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+([,.;:!?，。；：！？])")
_TRAILING_WS_RE = re.compile(r"[ \t]+\n")


@register
class Normalizer(Agent):
    agent_id = "Normalizer"

    async def run(self, inputs: dict[str, Any]) -> AgentResult:
        t_start = time.perf_counter()
        body: str = inputs.get("body", "") or ""

        edits = 0
        text = body

        # Collapse 3+ blank lines down to a single blank line.
        new_text, n = _TRIPLE_NL_RE.subn("\n\n", text)
        edits += n
        text = new_text

        # Strip trailing whitespace at end of lines.
        new_text, n = _TRAILING_WS_RE.subn("\n", text)
        edits += n
        text = new_text

        # Remove spaces immediately before punctuation.
        new_text, n = _SPACE_BEFORE_PUNCT_RE.subn(r"\1", text)
        edits += n
        text = new_text

        # Collapse repeated CJK punctuation.
        new_text, n = _DOUBLE_FULLSTOP_RE.subn(r"\1", text)
        edits += n
        text = new_text

        # Final strip.
        if text != text.strip():
            edits += 1
        text = text.strip()

        elapsed = int((time.perf_counter() - t_start) * 1000)
        return AgentResult(
            agent_id=self.agent_id,
            ok=True,
            output={"normalized": text, "edits": edits},
            elapsed_ms=elapsed,
            metadata={},
        )
