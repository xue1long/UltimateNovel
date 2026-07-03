"""Rule: pronoun-consistency (SOFT).

Detect when AI flips a character's pronouns mid-chapter (he/she/it, 他/她/它,
复数/单数切换等). Source: ``docs/ai-tic-unified-rule-table.md`` §5.1 #1 + §2.2.

Threshold: ≤1 switch per chapter (returned as violation if > 1 switch found
across any character in the chapter).

Algorithm
---------
1. For each ``char_id`` in ``char_pronouns``, scan the chapter text for
   character mentions. A mention is either the literal ``char_id`` string OR
   any canonical pronoun from ``char_pronouns[char_id]``.
2. For every mention, find the closest pronoun within ±WINDOW (default 500
   chars) that is **NOT** at the mention's own position. If that closest
   pronoun is not in the canonical set for this character, it counts as a
   switch (and we record prev_expected vs. found).
3. Aggregate per-character switches; emit a violation per character whose
   switch_count > 0.

Mixed-mode coverage: both Chinese (他/她/它/他们/她们/它们) and English
(he/she/it/they/him/her/them + possessive + reflexive) pronouns are
recognized.
"""
from __future__ import annotations

import re

# Default sliding-window in characters for "closest pronoun within N chars".
PRONOUN_WINDOW = 500

# All pronouns we care about (Chinese + English).
_ZH_PRONOUN_PATTERN = re.compile(
    r"(他|她|它|他们|她们|它们|他自己|她自己|它自己|他们自己)"
)

# Word-boundary variant for English — used to avoid "her" matching inside
# "where" etc. Chinese pronouns are 1-char wide so we don't need \b there.
_EN_PRONOUN_BOUNDARY_PATTERN = re.compile(
    r"\b(he|she|it|they|him|her|them|"
    r"his|hers|its|their|theirs|"
    r"himself|herself|themselves)\b",
    re.IGNORECASE,
)


def _normalize_pronoun(p: str) -> str:
    """Lowercase + strip — so 'He' / 'HE' / 'he' match."""
    return p.strip().lower()


def _canonical_set(char_id: str, char_pronouns: dict[str, list[str]]) -> set[str]:
    """Build the set of canonical pronouns for ``char_id`` (lowercased)."""
    raw = char_pronouns.get(char_id, [])
    return {_normalize_pronoun(p) for p in raw if isinstance(p, str) and p.strip()}


def _closest_pronoun_excluding(
    text: str,
    mention_pos: int,
    mention_len: int,
    window: int,
) -> tuple[str, int] | None:
    """Find the closest pronoun within ±window of mention_pos.

    Excludes any pronoun that overlaps with the mention itself (i.e. located
    within ``[mention_pos, mention_pos + mention_len)``). This stops the
    pronoun that *is* the mention from masking real nearby switches.

    Returns ``(token, position)`` or ``None`` if nothing in range.
    """
    lo = max(0, mention_pos - window)
    hi = min(len(text), mention_pos + window + mention_len)
    best: tuple[str, int] | None = None
    best_dist = window + 1

    mention_lo = mention_pos
    mention_hi = mention_pos + mention_len

    def _consider(token: str, start: int) -> None:
        nonlocal best, best_dist
        # Skip pronouns that overlap the mention itself.
        end = start + len(token)
        if start < mention_hi and end > mention_lo:
            return
        dist = abs(start - mention_pos)
        if dist < best_dist:
            best = (token, start)
            best_dist = dist

    # English pronouns (word-bounded)
    for m in _EN_PRONOUN_BOUNDARY_PATTERN.finditer(text, lo, hi):
        _consider(m.group(0).lower(), m.start())

    # Chinese pronouns
    for m in _ZH_PRONOUN_PATTERN.finditer(text, lo, hi):
        _consider(m.group(0), m.start())

    return best


def _mention_length(text: str, pos: int) -> int:
    """Return length of the match at pos (used to skip self-overlap)."""
    rest = text[pos:]
    if rest and _ZH_PRONOUN_PATTERN.match(rest):
        m = _ZH_PRONOUN_PATTERN.match(rest)
        if m:
            return m.end() - m.start()
    return 1


def _find_mentions(
    text: str, char_id: str, pronouns: set[str]
) -> list[tuple[int, int]]:
    """Find all mention (position, length) tuples for ``char_id``.

    A mention is either the literal name OR one of the canonical pronouns.
    """
    matches: list[tuple[int, int]] = []
    if not char_id:
        return matches

    # Literal name (longest match, non-overlapping).
    for m in re.finditer(re.escape(char_id), text):
        matches.append((m.start(), m.end() - m.start()))

    # Canonical pronouns for this character (English uses word-boundary).
    for p in sorted(pronouns, key=len, reverse=True):
        if not p:
            continue
        # Detect zh vs en: zh tokens contain CJK only.
        if re.fullmatch(r"[一-鿿]+", p):
            for m in re.finditer(re.escape(p), text):
                matches.append((m.start(), m.end() - m.start()))
        else:
            for m in re.finditer(
                r"\b" + re.escape(p) + r"\b", text, flags=re.IGNORECASE
            ):
                matches.append((m.start(), m.end() - m.start()))

    # Deduplicate overlapping matches by position (keep first).
    matches.sort(key=lambda x: (x[0], -x[1]))
    deduped: list[tuple[int, int]] = []
    last_end = -1
    for s, ln in matches:
        if s < last_end:
            continue
        deduped.append((s, ln))
        last_end = s + ln
    return deduped


def check_pronoun_consistency(
    chapter_text: str,
    char_pronouns: dict[str, list[str]],
) -> list[dict]:
    """Detect mid-chapter pronoun flips for known characters.

    Parameters
    ----------
    chapter_text:
        Full chapter text (any language; mixed-mode supported).
    char_pronouns:
        ``{char_id: [pronoun, ...]}``. Pronouns are matched case-insensitively
        (English) and exactly (Chinese single-char pronouns).

    Returns
    -------
    list of violation dicts (empty list = PASS). Each violation:
        ``{
          "rule_id": "pronoun-consistency",
          "severity": "SOFT",
          "char_id": str,
          "violations": [(position, "expected pronoun", "found pronoun"), ...],
          "switch_count": int,
        }``
    """
    if not isinstance(chapter_text, str) or not chapter_text:
        return []
    if not isinstance(char_pronouns, dict):
        return []

    violations_out: list[dict] = []

    for char_id, pronouns_list in char_pronouns.items():
        canonical = _canonical_set(char_id, char_pronouns)
        if not canonical:
            # No canonical pronouns → can't determine expected; skip.
            continue

        mentions = _find_mentions(chapter_text, char_id, canonical)
        if len(mentions) < 2:
            # Need at least 2 mentions to detect a flip.
            continue

        canonical_first = sorted(canonical)[0] if canonical else ""
        per_char_violations: list[tuple[int, str, str]] = []
        switch_count = 0
        prev_expected: str | None = None

        for pos, length in mentions:
            closest = _closest_pronoun_excluding(
                chapter_text, pos, length, PRONOUN_WINDOW
            )
            if closest is None:
                continue
            found_pronoun, _found_pos = closest
            found_norm = _normalize_pronoun(found_pronoun)

            if found_norm in canonical:
                # Consistent.
                prev_expected = found_norm
                continue

            # Non-canonical pronoun near this mention. Counts as a switch if
            # the previous expected pronoun was different from this one.
            if prev_expected is not None and prev_expected != found_norm:
                per_char_violations.append((pos, prev_expected, found_pronoun))
                switch_count += 1
            elif prev_expected is None:
                # First pronoun encountered is non-canonical — still flag.
                per_char_violations.append((pos, canonical_first, found_pronoun))
                switch_count += 1
            prev_expected = found_norm

        if switch_count > 0:
            violations_out.append(
                {
                    "rule_id": "pronoun-consistency",
                    "severity": "SOFT",
                    "char_id": char_id,
                    "violations": per_char_violations,
                    "switch_count": switch_count,
                }
            )

    return violations_out