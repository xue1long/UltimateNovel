"""Auditor -- InkOS topology agent: meta-review of all 13 prior stages.

Reference: InkOS 10-agent topology.  InkOS is AGPL-3.0-or-later;
per ADR-0003 §4.2 this module is ``idea-only`` reuse.

Input:  ``{"body": str, "metadata": dict}``
Output: ``{"audit_report": dict, "concerns": list[str]}``
"""
from __future__ import annotations

import re
import time
from typing import Any

from .base import Agent, AgentResult, register

_PARAGRAPH_SPLIT_RE = re.compile(r"\n\s*\n")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?。!?])\s+")


@register
class Auditor(Agent):
    agent_id = "Auditor"

    async def run(self, inputs: dict[str, Any]) -> AgentResult:
        t_start = time.perf_counter()
        body: str = inputs.get("body", "") or ""
        metadata: dict[str, Any] = inputs.get("metadata", {}) or {}

        paragraphs = [p for p in _PARAGRAPH_SPLIT_RE.split(body) if p.strip()]
        sentences = [s for s in _SENTENCE_SPLIT_RE.split(body) if s.strip()]
        words = body.split()

        report: dict[str, Any] = {
            "char_count": len(body),
            "word_count": len(words),
            "paragraph_count": len(paragraphs),
            "sentence_count": len(sentences),
            "avg_paragraph_chars": (
                round(sum(len(p) for p in paragraphs) / max(1, len(paragraphs)), 1)
            ),
            "metadata_keys": sorted(metadata.keys()) if isinstance(metadata, dict) else [],
        }

        concerns: list[str] = []
        if len(words) < 50:
            concerns.append("chapter_too_short")
        if len(paragraphs) == 1 and len(body) > 1000:
            concerns.append("single_paragraph_long_body")
        if report["avg_paragraph_chars"] > 800:
            concerns.append("paragraph_overrun")
        if len(sentences) == 0:
            concerns.append("no_sentences_detected")

        elapsed = int((time.perf_counter() - t_start) * 1000)
        return AgentResult(
            agent_id=self.agent_id,
            ok=len(concerns) == 0,
            output={"audit_report": report, "concerns": concerns},
            elapsed_ms=elapsed,
            metadata={},
        )
