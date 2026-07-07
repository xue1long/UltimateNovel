"""Prose style checkers (S01–S07) — Anti-AI-slop rules for fiction prose.

P0 rules that detect common LLM prose patterns:
- S01: 副词堆砌 — -ly adverbs in dialogue tags
- S02: 弱动词 — weak/progressive verbs (was walking, seemed to, etc.)
- S03: Filter words — I saw that, I noticed, I realized
- S04: 套路反应 — Cliché physical reactions (heart sank, eyes widened, etc.)
- S05: 说明而非展示 — Telling emotions directly (He was angry, She felt scared)
- S06: 无锚点情感 — Abstract emotions without sensory anchoring
- S07: 机械连接 — 3+ consecutive paragraphs starting with Then/After that/Next

Each ``check_<rule>(text: str) -> list[dict]`` returns a list of violation dicts:
    {
        "rule_id": str,       # e.g. "S01.adverb-dialogue-tags"
        "severity": "HARD",   # all P0 rules are HARD
        "line": int,          # 1-based line number
        "text": str,          # the matched text snippet
        "message": str,       # human-readable description of the violation
    }

If no violations are found, the function returns an empty list.

For S07 (paragraph connectors), line numbers refer to the starting line of
each offending paragraph.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterator

# ---------------------------------------------------------------------------
# Shared
# ---------------------------------------------------------------------------

ADVERB_IN_DIALOGUE_TAG = re.compile(
    r"\b(said|asked|replied|whispered|shouted|exclaimed|muttered|added|"
    r"called|cried|breathed|snapped|grumbled|grunted|laughed|sobbed|"
    r"sighed|growled|moaned|whimpered)\s+\w+ly\b",
    re.IGNORECASE,
)

# S02 — weak verb patterns
_WEAK_BE_PROGRESSIVE = re.compile(
    r"\b(was|were)\s+\w+ing\b", re.IGNORECASE
)
_WEAK_HAD_BEEN = re.compile(r"\bhad\s+been\s+\w+ing\b", re.IGNORECASE)
_WEAK_SEEMED_APPEARED = re.compile(
    r"\b(seemed|appeared)\s+to\b", re.IGNORECASE
)
_WEAK_WOULD_SLOWLY = re.compile(r"\bwould\s+slowly\s+\w+\b", re.IGNORECASE)
_WEAK_WOULD_EVENTUALLY = re.compile(
    r"\bwould\s+eventually\s+\w+\b", re.IGNORECASE
)

# S03 — filter words
# Non-greedy optional groups ensure "saw that" / "heard him say" are matched
# as complete units rather than stopping at "saw" / "heard".
_FILTER_WORDS = re.compile(
    r"\bI\s+"
    r"(saw(?:\s+that)?|"
    r"heard(?:\s+(?:him|her)\s+say)?|"
    r"noticed|realized|watched|"
    r"felt\s+that|felt\s+as\s+if)\b",
    re.IGNORECASE,
)

# S04 — cliché reactions (case-insensitive)
_CLICHE_REACTIONS = re.compile(
    r"\b(heart\s+sank|eyes\s+widened|blood\s+boiled|time\s+stood\s+still|"
    r"breath\s+caught|stomach\s+churned|palms\s+grew\s+sweaty)\b",
    re.IGNORECASE,
)

# S05 — direct emotion statements
_EMOTION_HE_WAS = re.compile(
    r"\bHe\s+was\s+(angry|furious|scared|nervous|anxious|upset|confused|"
    r"afraid|shaken|terrified|panicked|disappointed|frustrated|annoyed)\b",
    re.IGNORECASE,
)
_EMOTION_SHE_FELT = re.compile(
    r"\bShe\s+felt\s+(scared|afraid|nervous|anxious|panicked|terrified|"
    r"sad|hopeless|desperate|empty|numb)\b",
    re.IGNORECASE,
)
_EMOTION_THEY_WERE = re.compile(
    r"\bThey\s+were\s+(confused|scared|nervous|anxious|shaken|paralyzed)\b",
    re.IGNORECASE,
)

# S06 — abstract emotion words
_ABSTRACT_EMOTIONS = re.compile(
    r"\b(fear|sadness|joy|anger|despair|panic|anxiety|dread|"
    r"hopelessness|numbness|confusion|terror|horror)\b",
    re.IGNORECASE,
)
# Sensory anchor words that must appear within 30 chars of the emotion word
_SENSORY_ANCHORS = re.compile(
    r"\b(body|skin|chest|stomach|heart|breath|hand|muscle|grip|gripped|wave|"
    r"flush|shiver|throat|spine|limbs|pulse|spread|clenched)\b",
    re.IGNORECASE,
)

# S07 — paragraph connector words
_PARAGRAPH_CONNECTORS = re.compile(
    r"^\s*(Then|After\s+that|Next|Following\s+this|Subsequently)\b",
    re.MULTILINE,
)

# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


def _line_offsets(text: str) -> list[int]:
    """Return list of byte offsets for each 1-based line start in text."""
    offsets = [0]
    for m in re.finditer(r"\n", text):
        offsets.append(m.end())
    return offsets


def _line_for_offset(text: str, offset: int) -> int:
    """Return 1-based line number for a character offset."""
    line_offsets = _line_offsets(text)
    # binary search
    lo, hi = 0, len(line_offsets)
    while lo < hi - 1:
        mid = (lo + hi) // 2
        if line_offsets[mid] <= offset:
            lo = mid
        else:
            hi = mid
    return lo + 1


def _split_paragraphs(text: str) -> list[tuple[int, str]]:
    """Split text into paragraphs (blank-line separated).

    Returns list of (starting_offset, paragraph_text).
    """
    paras = []
    for m in re.split(r"\n\s*\n", text):
        if m.strip():
            paras.append((m.start(), m.group(0)))
    return paras


# ---------------------------------------------------------------------------
# Rule checkers
# ---------------------------------------------------------------------------


def check_s01_adverb_dialogue_tags(text: str) -> list[dict]:
    """S01: Flag -ly adverbs attached to dialogue tags.

    Pattern: ``said quickly``, ``replied angrily``, etc.
    Fix: Remove the adverb; use an action beat to convey tone.
    """
    violations = []
    for m in ADVERB_IN_DIALOGUE_TAG.finditer(text):
        violations.append(
            {
                "rule_id": "S01.adverb-dialogue-tags",
                "severity": "HARD",
                "line": _line_for_offset(text, m.start()),
                "text": m.group(0),
                "message": (
                    "S01: Dialogue tag with -ly adverb: "
                    f"'{m.group(0)}'. LLMs overuse these tags. "
                    "Strip the adverb and use an action beat to convey tone."
                ),
            }
        )
    return violations


def check_s02_weak_verbs(text: str) -> list[dict]:
    """S02: Flag weak/progressive verb constructions.

    Patterns: was walking, were running, had been thinking, seemed to,
              appeared to, would slowly, would eventually.
    Fix: Replace with simple past: 'He walked' not 'He was walking'.
    """
    violations = []
    patterns = [
        (_WEAK_BE_PROGRESSIVE, "progressive with 'be' (was/were + -ing)"),
        (_WEAK_HAD_BEEN, "past perfect progressive ('had been + -ing')"),
        (
            _WEAK_SEEMED_APPEARED,
            "weak catenative ('seemed to' / 'appeared to')",
        ),
        (
            _WEAK_WOULD_SLOWLY,
            "adverbially-qualified 'would' ('would slowly')",
        ),
        (
            _WEAK_WOULD_EVENTUALLY,
            "adverbially-qualified 'would' ('would eventually')",
        ),
    ]
    for pattern, description in patterns:
        for m in pattern.finditer(text):
            violations.append(
                {
                    "rule_id": "S02.weak-verbs",
                    "severity": "HARD",
                    "line": _line_for_offset(text, m.start()),
                    "text": m.group(0),
                    "message": (
                        f"S02: Weak verb construction: '{m.group(0)}'. "
                        f"'{description}'. "
                        "Replace with a concrete, decisive verb in simple past."
                    ),
                }
            )
    return violations


def check_s03_filter_words(text: str) -> list[dict]:
    """S03: Flag filter-word perception intrusions.

    Pattern: I saw that, I heard him say, I noticed, I realized, etc.
    Fix: Remove the narrating subject; let the thing be perceived directly.
          'The door was open.' not 'I saw that the door was open.'
    """
    violations = []
    for m in _FILTER_WORDS.finditer(text):
        violations.append(
            {
                "rule_id": "S03.filter-words",
                "severity": "HARD",
                "line": _line_for_offset(text, m.start()),
                "text": m.group(0),
                "message": (
                    "S03: Filter word perception intrusion: "
                    f"'{m.group(0)}'. LLMs announce perception rather than "
                    "presenting it directly. Remove the filter subject and "
                    "let the reader see the thing itself."
                ),
            }
        )
    return violations


def check_s04_cliche_reactions(text: str) -> list[dict]:
    """S04: Flag cliché physical reactions.

    Pattern: heart sank, eyes widened, blood boiled, time stood still, etc.
    Fix: Use a character-specific physical reaction or external behavior
         instead of stock-phrase emotional shorthand.
    """
    violations = []
    for m in _CLICHE_REACTIONS.finditer(text):
        violations.append(
            {
                "rule_id": "S04.cliche-reactions",
                "severity": "HARD",
                "line": _line_for_offset(text, m.start()),
                "text": m.group(0),
                "message": (
                    "S04: Cliché reaction phrase: "
                    f"'{m.group(0)}'. This is stock emotional shorthand "
                    "that reads as AI-generated. Use a more specific, "
                    "character-grounded physical reaction or observable "
                    "behavior."
                ),
            }
        )
    return violations


def check_s05_telling_not_showing(text: str) -> list[dict]:
    """S05: Flag direct emotion statements (telling instead of showing).

    Pattern: He was angry., She felt scared., They were confused.
    Fix: Replace the emotion statement with observable behavior or
         physical sensation.
    """
    violations = []
    for pattern, subject in [
        (_EMOTION_HE_WAS, "He"),
        (_EMOTION_SHE_FELT, "She"),
        (_EMOTION_THEY_WERE, "They"),
    ]:
        for m in pattern.finditer(text):
            violations.append(
                {
                    "rule_id": "S05.telling-not-showing",
                    "severity": "HARD",
                    "line": _line_for_offset(text, m.start()),
                    "text": m.group(0),
                    "message": (
                        f"S05: Direct emotion statement: '{m.group(0)}'. "
                        f"Tells the reader the emotion ({subject} is angry/sad/..."
                        ") rather than showing it through behavior. "
                        "Replace with an observable action or physical "
                        "sensation."
                    ),
                }
            )
    return violations


def check_s06_unanchored_emotion(text: str) -> list[dict]:
    """S06: Flag abstract emotions without sensory anchoring.

    Pattern: emotion words (fear, sadness, joy, etc.) not followed within
    30 chars by a sensory anchor word (body, chest, heart, grip, etc.).
    Fix: Add a physical anchor or sensory detail to the emotion statement.
         'Fear gripped her.' is anchored; 'Fear.' is not.
    """
    violations = []
    for m in _ABSTRACT_EMOTIONS.finditer(text):
        # Look within 30 chars after the match for a sensory anchor
        window_end = min(m.end() + 30, len(text))
        window = text[m.end() : window_end]
        if not _SENSORY_ANCHORS.search(window):
            violations.append(
                {
                    "rule_id": "S06.unanchored-emotion",
                    "severity": "HARD",
                    "line": _line_for_offset(text, m.start()),
                    "text": m.group(0),
                    "message": (
                        "S06: Abstract emotion without sensory anchor: "
                        f"'{m.group(0)}'. The emotion is named but not "
                        "embodied in the body. Add a physical anchor "
                        "(chest, heart, breath, skin, stomach) within "
                        "30 chars to ground it."
                    ),
                }
            )
    return violations


def check_s07_mechanical_paragraph_connectors(text: str) -> list[dict]:
    """S07: Flag 3+ consecutive paragraphs starting with connective adverbs.

    Pattern: 3+ paragraphs in a row opening with Then / After that / Next /
             Following this / Subsequently.
    Fix: Vary paragraph openings. Use action, dialogue, or sensory detail
         to carry the sequence. Occasionally drop the connector entirely.
    """
    violations = []

    # Split on blank lines to get paragraphs with their starting offsets
    # Use a simple approach: paragraphs are blocks separated by one or more
    # blank lines.
    para_pattern = re.compile(r"(.+?)(\n\s*\n|$)", re.DOTALL)
    paragraphs: list[tuple[int, str]] = []  # (start_offset, text)

    for m in para_pattern.finditer(text):
        block = m.group(1).strip()
        if block:
            paragraphs.append((m.start(), block))

    if not paragraphs:
        return violations

    # Slide a window of 3 paragraphs; if all 3 start with a connector,
    # flag the 3rd one. Continue sliding.
    i = 0
    while i <= len(paragraphs) - 3:
        first_three = paragraphs[i : i + 3]
        connector_count = 0
        for offset, para_text in first_three:
            stripped = para_text.lstrip()
            if _PARAGRAPH_CONNECTORS.match(stripped):
                connector_count += 1

        if connector_count >= 3:
            # Flag the third paragraph (last in the consecutive run)
            off, txt = paragraphs[i + 2]
            # Use the text of the offending paragraph as snippet
            snippet = txt[:60] + ("..." if len(txt) > 60 else "")
            violations.append(
                {
                    "rule_id": "S07.mechanical-paragraph-connectors",
                    "severity": "HARD",
                    "line": _line_for_offset(text, off),
                    "text": snippet,
                    "message": (
                        "S07: 3+ consecutive paragraphs starting with "
                        f"connective adverbs (Then/After that/Next/...). "
                        f"Paragraph {i+3} starts with: '{txt[:30]}...'. "
                        "LLMs structure time mechanically. Vary openings — "
                        "use action, dialogue, or sensory detail to carry "
                        "the sequence."
                    ),
                }
            )
            # Skip ahead past this run of connector paragraphs to avoid
            # flagging the same run multiple times.
            i += 3
        else:
            i += 1

    return violations


# ---------------------------------------------------------------------------
# Convenience aggregator
# ---------------------------------------------------------------------------


def check_all_prose_rules(text: str) -> list[dict]:
    """Run all 7 P0 prose-style checkers.

    Returns a flat list of violations from all rules (empty list = PASS).
    Each violation dict carries rule_id, severity, line, text, message.
    """
    all_violations: list[dict] = []
    all_violations.extend(check_s01_adverb_dialogue_tags(text))
    all_violations.extend(check_s02_weak_verbs(text))
    all_violations.extend(check_s03_filter_words(text))
    all_violations.extend(check_s04_cliche_reactions(text))
    all_violations.extend(check_s05_telling_not_showing(text))
    all_violations.extend(check_s06_unanchored_emotion(text))
    all_violations.extend(check_s07_mechanical_paragraph_connectors(text))
    return all_violations
