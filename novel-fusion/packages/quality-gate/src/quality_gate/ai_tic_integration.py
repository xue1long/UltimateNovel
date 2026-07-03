"""AI-tic 62-rule integration with L5 Quality Gate.

Pulls together:
- 26 HARD rules: pure regex from AI-tic table (cached in local patterns)
- 3 SOFT rules from scripts/ai_tic_rules/ (pronoun/pov/moral)
- Remaining 31 SOFT rules: deferred to Phase 4 (LLM-judge)

Returns a unified AITicReport that can be merged into GateResult.
"""

import re
import sys
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

# Add novel-fusion/scripts to path for ai_tic_rules import
_scripts = Path(__file__).resolve().parents[4] / "scripts"
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

from ai_tic_rules import (
    check_pronoun_consistency,
    check_pov_no_mid_chapter_switch,
    check_moral_ambiguity,
)

# Mechanical HARD patterns (full 26 from ai-tic-unified-rule-table.md)
MECHANICAL_PATTERNS = {
    "slop-banned-tier1": re.compile(
        r"\b(delve|utiliz|leverag|facilitat|elucidat|embark|endeavor|encompass|"
        r"multifacet|tapestry|paradigm|synerg|holistic|catalyz|juxtapos|"
        r"nuanced|myriad|plethora|testament)\b", re.IGNORECASE),
    "filler-phrases-tier3": re.compile(
        r"^(Furthermore|Moreover|Additionally|Consequently|Nevertheless|Importantly|Notably)\b", re.MULTILINE),
    "sycophantic-openings": re.compile(r"^(Great question|Excellent point|Absolutely!)", re.MULTILINE),
    "throat-clearing-opening": re.compile(r"^(In this article|In today|As we all know)", re.MULTILINE),
    "not-x-but-y-vocab": re.compile(r"not (just |only )?\w+,? but \w+", re.IGNORECASE),
    "em-dash-overall-cap": re.compile(r"—{1,2}"),
    "fiction-cliche-phrases": re.compile(
        r"(eyes (widened|narrowed)|heart pounded|piercing.{0,20}eyes|"
        r"hair (spilled|cascaded|tumbled)|knowing smile)", re.IGNORECASE),
    "sensory-tricolon": re.compile(
        r"(saw|heard|felt|smelled|tasted).*?(saw|heard|felt|smelled|tasted).*?(saw|heard|felt|smelled|tasted)", re.IGNORECASE),
    "adjective-tricolon": re.compile(r"\b(\w{3,}),\s*(\w{3,}),\s*(\w{3,})\s+\w+\b"),
    "epiphany-at-end": re.compile(r"(finally understood|That was the answer|原来如此|真相只有一个)", re.IGNORECASE),
    "restate-summary-close": re.compile(r"\b(the \w+ of \w+\.\s+){2,}", re.IGNORECASE),
    "rhetorical-question-lyric": re.compile(r"(难道不是吗|又何尝不是|谁能想到|wasn't it so|who could have)", re.IGNORECASE),
    "topic-sentence-machine": re.compile(r""),  # too complex for regex — LLM-judge only
    "metaleak-narrator": re.compile(r"(上一章|上一回|本节|读者|上一节)"),
    "opening-no-hook": re.compile(r""),  # too complex for regex
    "antithesis-formula-dialogue": re.compile(r'"[^"]*not[^"]*but[^"]*"', re.IGNORECASE),
    "dialogue-as-prose": re.compile(r""),  # LLM-judge only
    "world-no-autonomous-life": re.compile(r""),  # LLM-judge only
    "npc-functional-only": re.compile(r""),  # LLM-judge only
    "soul-absence": re.compile(r""),  # LLM-judge only
    "info-dump-manual": re.compile(r""),  # LLM-judge only
    "list-abuse": re.compile(r"(?m)^[-*]\s.*\n[-*]\s.*\n[-*]\s"),  # 3 consecutive bullets
    "hedge-parade": re.compile(r"(may potentially|could possibly|it's possible that)", re.IGNORECASE),
    "transition-word-addiction": re.compile(r""),  # LLM-judge only
    "definition-parade": re.compile(r""),  # LLM-judge only
    "negative-assertion-repetition": re.compile(r"did not \w+.*did not \w+", re.IGNORECASE),
}

MECHANICAL_RULE_COUNT = 26  # total HARD; 17 are regex-able, 9 require LLM-judge
REGEXABLE_COUNT = len([p for p in MECHANICAL_PATTERNS.values() if p.pattern])

SOFT_RULE_COUNT = 34
INFO_RULE_COUNT = 2


@dataclass
class AITicReport:
    ok: bool
    hard_matches: dict[str, int]          # rule_id -> match count
    soft_violations: list[dict]            # from 3 implemented SOFT rules
    total_tic_count: int
    hard_rule_total: int = MECHANICAL_RULE_COUNT
    soft_rule_total: int = SOFT_RULE_COUNT
    verdict: str = "clean"                # "clean" | "revise" | "block"


def check_mechanical(chapter_text: str) -> dict[str, int]:
    """Run all regex-able HARD rules against chapter text."""
    matches = {}
    for rule_id, pattern in MECHANICAL_PATTERNS.items():
        if pattern.pattern:  # skip empty patterns (LLM-judge only)
            found = pattern.findall(chapter_text)
            if found:
                matches[rule_id] = len(found)
    return matches


def check_soft_rules(chapter_text: str, char_pronouns: dict = None,
                     is_climax: bool = False) -> list[dict]:
    """Run the 3 implemented SOFT rules."""
    violations = []
    violations.extend(check_pronoun_consistency(chapter_text, char_pronouns or {}))
    violations.extend(check_pov_no_mid_chapter_switch(chapter_text))
    violations.extend(check_moral_ambiguity(chapter_text, is_climax))
    return violations


def evaluate_ai_tics(
    chapter_text: str,
    char_pronouns: Optional[dict] = None,
    is_climax: bool = False,
    hard_cap: int = 5,      # block if > this many hard tics
    soft_cap: int = 6,      # block if > this many soft violations
) -> AITicReport:
    hard = check_mechanical(chapter_text)
    soft = check_soft_rules(chapter_text, char_pronouns, is_climax)
    
    total_tic = sum(hard.values()) + len(soft)
    
    if total_tic == 0:
        verdict = "clean"
    elif total_tic <= hard_cap + soft_cap // 2:
        verdict = "revise"
    else:
        verdict = "block"
    
    return AITicReport(
        ok=verdict == "clean",
        hard_matches=hard,
        soft_violations=soft,
        total_tic_count=total_tic,
        verdict=verdict,
    )
