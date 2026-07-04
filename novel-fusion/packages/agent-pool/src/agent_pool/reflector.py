"""Reflector -- InkOS topology agent: LLM-judge on tone / voice / intent.

Reference: InkOS 10-agent topology.  InkOS is AGPL-3.0-or-later;
per ADR-0003 §4.2 this module is ``idea-only`` reuse.  This is a
deterministic stub that estimates tone via dialogue ratio and voice
drift via word-overlap with a voice reference.

Input:  ``{"body": str, "voice_reference": str = ""}``
Output: ``{"tone": str, "voice_drift": float, "suggestions": list[str]}``
"""
from __future__ import annotations

import re
import time
from typing import Any

from .base import Agent, AgentResult, register

_DIALOGUE_RE = re.compile(r'[""「」『』][^""「」『』]*[""「」『』]')
_WORD_RE = re.compile(r"[A-Za-z一-鿿]+")


def _classify_tone(dialogue_ratio: float) -> str:
    if dialogue_ratio < 0.05:
        return "lyrical"
    if dialogue_ratio < 0.25:
        return "balanced"
    if dialogue_ratio < 0.6:
        return "dialogue-heavy"
    return "script-like"


@register
class Reflector(Agent):
    agent_id = "Reflector"

    async def run(self, inputs: dict[str, Any]) -> AgentResult:
        t_start = time.perf_counter()
        body: str = inputs.get("body", "") or ""
        voice_ref: str = inputs.get("voice_reference", "") or ""

        # Tone: dialogue vs narration ratio.
        dialogue_chars = sum(len(m.group(0)) for m in _DIALOGUE_RE.finditer(body))
        body_len = max(1, len(body))
        dialogue_ratio = dialogue_chars / body_len
        tone = _classify_tone(dialogue_ratio)

        # Voice drift: 1 - Jaccard overlap of unique tokens vs the reference.
        body_tokens = {t.lower() for t in _WORD_RE.findall(body)}
        ref_tokens = {t.lower() for t in _WORD_RE.findall(voice_ref)}
        if not ref_tokens:
            voice_drift = 0.0
        else:
            overlap = len(body_tokens & ref_tokens)
            union = max(1, len(body_tokens | ref_tokens))
            voice_drift = round(1.0 - (overlap / union), 4)

        suggestions: list[str] = []
        if voice_drift > 0.7:
            suggestions.append("Voice drifts far from reference; tighten cadence.")
        if dialogue_ratio > 0.6:
            suggestions.append("Excess dialogue -- balance with narration beats.")
        if dialogue_ratio < 0.05 and len(body) > 500:
            suggestions.append("Pure narration; consider injecting dialogue.")

        elapsed = int((time.perf_counter() - t_start) * 1000)
        return AgentResult(
            agent_id=self.agent_id,
            ok=True,
            output={
                "tone": tone,
                "dialogue_ratio": round(dialogue_ratio, 4),
                "voice_drift": voice_drift,
                "suggestions": suggestions,
            },
            elapsed_ms=elapsed,
            metadata={},
        )
