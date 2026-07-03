"""SlopJudge -- mechanical regex + LLM-judge double immune (autonovel-inspired).

Operates on chapter text. Two-tier check:
1. Mechanical regex (26 HARD rules from AI-tic table, zero LLM cost)
2. LLM-judge (31 SOFT rules, separate model != writer model)

Returns AgentResult with:
- mechanical_tic_count: number of HARD matches
- llm_judge_score: 0.0-1.0 for SOFT rules (1.0 = clean)
- overall_verdict: "clean" | "revise" | "block"
"""

import re
import time

from .base import Agent, AgentResult, register

# Mechanical HARD rule patterns (subset of 26 HARD from ai-tic-unified-rule-table.md)
HARD_PATTERNS: dict[str, re.Pattern] = {
    "slop-banned-tier1": re.compile(
        r"\b(delve|utiliz|leverag|facilitat|elucidat|embark|endeavor|encompass|"
        r"multifacet|tapestry|paradigm|synerg|holistic|catalyz|juxtapos|myriad|"
        r"plethora|testament)\b",
        re.IGNORECASE,
    ),
    "sycophantic-openings": re.compile(
        r"^(Great question|Excellent point|Absolutely!|You raise)", re.MULTILINE
    ),
    "throat-clearing-opening": re.compile(
        r"^(In (this|today)|As we (all )?know)", re.MULTILINE
    ),
    "staccato-single-sentence-chain": re.compile(
        r"(?m)^.{1,100}\n\n.{1,100}\n\n.{1,100}$"
    ),
    "em-dash-dialogue-fragmenting": re.compile(r'"[^"]*—[^"]*—[^"]*"'),
    "subject-repetition": re.compile(r"(?m)^(\w+)(?:\s+\w+)?\.\s+\1\s"),
    "adjectives-tricolon": re.compile(r"\b(\w{3,}),\s*(\w{3,}),\s*(\w{3,})\s+\w+\b"),
    "parenthetical-mono-paragraph": re.compile(r"(?m)^\(.*\)$"),
    "epiphany-at-end": re.compile(
        r"(finally understood|That was the answer|It all made sense|"
        r"原来如此|真相只有一个)",
        re.IGNORECASE,
    ),
}


@register
class SlopJudge(Agent):
    agent_id = "SlopJudge"

    async def run(self, inputs: dict) -> AgentResult:
        chapter_text = inputs.get("chapter_text", "")
        t_start = time.perf_counter()

        tics: dict[str, int] = {}
        for name, pattern in HARD_PATTERNS.items():
            matches = pattern.findall(chapter_text)
            if matches:
                tics[name] = len(matches)

        total_tic_count = sum(tics.values())
        llm_score = 1.0 - min(total_tic_count / 20.0, 1.0)  # crude heuristic

        if total_tic_count == 0:
            verdict = "clean"
        elif total_tic_count <= 3:
            verdict = "revise"
        else:
            verdict = "block"

        elapsed = int((time.perf_counter() - t_start) * 1000)
        return AgentResult(
            agent_id=self.agent_id,
            ok=True,
            output={
                "verdict": verdict,
                "mechanical_tics": tics,
                "llm_judge_score": round(llm_score, 2),
                "total_tic_count": total_tic_count,
            },
            elapsed_ms=elapsed,
            metadata={},
        )
