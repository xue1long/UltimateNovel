"""Rule: pov.no-mid-chapter-switch (SOFT).

Detect POV switches within <200 chars without a scene-break marker
(``***`` / ``---`` / ``* * *`` / triple blank line). Source:
``docs/ai-tic-unified-rule-table.md`` §5.1 #3 + §2.2.

Threshold: 0 switches per chapter (any mid-chapter POV switch → violation).

Algorithm
---------
1. Define POV marker tokens (first_person / third_limited / third_omniscient)
   for both Chinese and English.
2. Split the chapter into segments at every scene-break marker.
3. Within each segment, walk the text and detect "sentence-start anchors":
   a POV marker that appears at the beginning of a sentence (after
   sentence-ending punctuation or at the start of the segment). This avoids
   false positives from pronoun *objects* in first-person narration
   ("我看见了他" — 我 is narrator, 他 is object, no switch).
4. If two consecutive sentence-start anchors within a segment are <200 chars
   apart AND the POV categories differ, that's a switch.
5. Aggregate all switches; emit one violation per chapter with the list.
"""
from __future__ import annotations

import re

# POV marker tokens (zh + en). A token counts as a POV anchor only when
# found at sentence start (see ``_SENTENCE_START_PATTERN``).
POV_MARKERS: dict[str, list[str]] = {
    "first_person": ["我", "我的", "我们", "I ", "my ", "our ", "we "],
    "third_limited": ["他", "她", "它", "he ", "she ", "they "],
    "third_omniscient": ["众人", "所有人", "everyone", "all "],
}

# Scene-break markers — segments are split at these positions.
SCENE_BREAK_MARKERS = ["***", "---", "* * *", "\n\n\n"]

# Distance threshold for "mid-chapter switch" (chars).
POV_SWITCH_WINDOW = 200

# Sentence-ending punctuation (zh + en). Whitespace after is OK.
_SENTENCE_END = r"[。！？.!?\n]"

# Build one regex per POV category: match the marker at the START of a
# sentence (or after whitespace at the very beginning of the segment).
# We use a lookahead so the match consumes only the marker token.
_COMPILED_POV_SENTENCE_START: dict[str, list[re.Pattern[str]]] = {}
for _pov, _tokens in POV_MARKERS.items():
    compiled: list[re.Pattern[str]] = []
    for _tok in _tokens:
        # Marker preceded by: start-of-string, or sentence-end + whitespace.
        # Trailing space is part of the en markers; for zh we add a non-CJK
        # boundary check to avoid matching the middle of "我们" when looking
        # for "我".
        escaped = re.escape(_tok.rstrip())  # strip trailing space for regex
        if re.fullmatch(r"[一-鿿]+", _tok.rstrip()):
            # Chinese: require non-CJK char (or sentence-end) immediately
            # before. No right-side boundary — Chinese pronouns can be
            # followed by verbs (我看到了).
            pattern = re.compile(
                r"(?:^|(?<=" + _SENTENCE_END + r"))\s*"
                r"(?<![一-鿿])" + escaped
            )
        else:
            # English: word-boundary.
            pattern = re.compile(
                r"(?:^|(?<=" + _SENTENCE_END + r"))\s*\b"
                + escaped + r"\b"
            )
        compiled.append(pattern)
    _COMPILED_POV_SENTENCE_START[_pov] = compiled


def _segment_by_scene_breaks(text: str) -> list[tuple[int, int]]:
    """Return list of (start, end) segments split at scene-break markers."""
    if not text:
        return []
    breaks: list[int] = [0]
    for marker in SCENE_BREAK_MARKERS:
        idx = 0
        while True:
            j = text.find(marker, idx)
            if j == -1:
                break
            breaks.append(j)
            breaks.append(j + len(marker))
            idx = j + len(marker)
    breaks.append(len(text))
    breaks = sorted(set(breaks))
    return [(breaks[i], breaks[i + 1]) for i in range(len(breaks) - 1)]


def _collect_pov_anchors(
    segment: str,
    offset: int,
) -> list[tuple[int, str]]:
    """Find all (absolute_position, pov_category) sentence-start anchors."""
    anchors: list[tuple[int, str]] = []
    for pov, patterns in _COMPILED_POV_SENTENCE_START.items():
        for pat in patterns:
            for m in pat.finditer(segment):
                anchors.append((offset + m.start(), pov))
    anchors.sort(key=lambda x: x[0])
    return anchors


def check_pov_no_mid_chapter_switch(chapter_text: str) -> list[dict]:
    """Detect mid-chapter POV switches without scene breaks.

    Parameters
    ----------
    chapter_text:
        Full chapter text (zh + en supported).

    Returns
    -------
    list of violation dicts (empty list = PASS). Each violation:
        ``{
          "rule_id": "pov.no-mid-chapter-switch",
          "severity": "SOFT",
          "violations": [(position, "from_pov", "to_pov", "distance_chars"), ...],
          "switch_count": int,
        }``
    """
    if not isinstance(chapter_text, str) or not chapter_text:
        return []

    segments = _segment_by_scene_breaks(chapter_text)
    all_switches: list[tuple[int, str, str, int]] = []

    for seg_start, seg_end in segments:
        segment = chapter_text[seg_start:seg_end]
        if not segment.strip():
            continue
        anchors = _collect_pov_anchors(segment, seg_start)
        if len(anchors) < 2:
            continue

        # Walk consecutive anchors; flag when categories differ within window.
        for i in range(len(anchors) - 1):
            pos_a, pov_a = anchors[i]
            pos_b, pov_b = anchors[i + 1]
            distance = pos_b - pos_a
            if distance < POV_SWITCH_WINDOW and pov_a != pov_b:
                all_switches.append((pos_b, pov_a, pov_b, distance))

    if not all_switches:
        return []

    return [
        {
            "rule_id": "pov.no-mid-chapter-switch",
            "severity": "SOFT",
            "violations": all_switches,
            "switch_count": len(all_switches),
        }
    ]