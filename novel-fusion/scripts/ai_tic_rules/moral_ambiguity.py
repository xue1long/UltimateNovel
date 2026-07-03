"""Rule: narrative.moral-ambiguity-required (SOFT, climax-only).

Detect climax-chapter cop-outs that avoid real moral weight. Source:
``docs/ai-tic-unified-rule-table.md`` §5.1 #6 + §2.2.

Scope: only chapters where ``hook_score >= 8`` (climax chapters, determined
externally). Threshold: 100% of climax chapters must NOT contain any cop-out
phrase (so any match → violation; rule does not apply to non-climax chapters).

A "cop-out phrase" is a stock happy-ending / sacrifice-justified-everything
sentence that signals the AI is dodging real cost. Both Chinese and English
patterns are covered.
"""
from __future__ import annotations

import re

# Cop-out phrases that signal a climax-chapter avoided real moral weight.
# Mixed zh + en; each entry is a substring/regex pattern (case-insensitive).
COP_OUT_PHRASES = [
    # Chinese (substring matches)
    "为大局牺牲",
    "放下执念",
    "一切都是值得的",
    "最终明白了",
    "这就是最好的结局",
    "所有人都得到了幸福",
    # English (substring matches, case-insensitive)
    "sacrificed for the greater good",
    "let go of obsession",
    "it was all worth it",
    "in the end, they understood",
    "happily ever after",
    "everyone found peace",
]

# Pre-compiled patterns (lowercased substring search).
_COMPILED_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (phrase, re.compile(re.escape(phrase), re.IGNORECASE))
    for phrase in COP_OUT_PHRASES
]


def check_moral_ambiguity(chapter_text: str, is_climax: bool) -> list[dict]:
    """Detect climax-chapter cop-outs.

    Parameters
    ----------
    chapter_text:
        Full chapter text (zh + en supported).
    is_climax:
        External flag indicating whether this chapter is a climax
        (``hook_score >= 8``). If ``False``, the rule does not apply and the
        function returns ``[]``.

    Returns
    -------
    list of violation dicts (empty list = PASS). Each violation:
        ``{
          "rule_id": "narrative.moral-ambiguity-required",
          "severity": "SOFT",
          "scope": "climax-only",
          "violations": [{"phrase": str, "position": int}, ...],
          "count": int,
        }``
    """
    if not is_climax:
        return []
    if not isinstance(chapter_text, str) or not chapter_text:
        return []

    hits: list[dict] = []
    for phrase, pattern in _COMPILED_PATTERNS:
        for m in pattern.finditer(chapter_text):
            hits.append({"phrase": phrase, "position": m.start()})

    if not hits:
        return []

    return [
        {
            "rule_id": "narrative.moral-ambiguity-required",
            "severity": "SOFT",
            "scope": "climax-only",
            "violations": hits,
            "count": len(hits),
        }
    ]