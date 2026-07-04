"""Observer -- InkOS topology agent: detect loops / repetition.

Reference: InkOS 10-agent topology.  InkOS is AGPL-3.0-or-later;
per ADR-0003 §4.2 this module is ``idea-only`` reuse.

Input:  ``{"body": str}``
Output: ``{"loops": list[dict], "repetition_score": float}`` -- bigrams
        (lowercased word pairs) that appear more than 3 times are flagged.
"""
from __future__ import annotations

import re
import time
from collections import Counter
from typing import Any

from .base import Agent, AgentResult, register

_WORD_RE = re.compile(r"[A-Za-z一-鿿]+")
_LOOP_THRESHOLD = 3


@register
class Observer(Agent):
    agent_id = "Observer"

    async def run(self, inputs: dict[str, Any]) -> AgentResult:
        t_start = time.perf_counter()
        body: str = inputs.get("body", "") or ""

        tokens = _WORD_RE.findall(body.lower())
        bigrams: list[tuple[str, str]] = []
        for i in range(len(tokens) - 1):
            bigrams.append((tokens[i], tokens[i + 1]))

        counts = Counter(bigrams)
        loops: list[dict[str, Any]] = []
        for (a, b), n in counts.most_common():
            if n <= _LOOP_THRESHOLD:
                break
            loops.append({"bigram": [a, b], "count": n})

        # repetition_score: total flagged bigram hits / total bigrams (0..1).
        total = max(1, len(bigrams))
        flagged = sum(int(entry["count"]) for entry in loops)
        repetition_score = round(flagged / total, 4)

        elapsed = int((time.perf_counter() - t_start) * 1000)
        return AgentResult(
            agent_id=self.agent_id,
            ok=True,
            output={
                "loops": loops,
                "repetition_score": repetition_score,
                "token_count": len(tokens),
            },
            elapsed_ms=elapsed,
            metadata={},
        )
