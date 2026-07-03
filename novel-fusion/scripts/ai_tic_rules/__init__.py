"""novel-fusion AI-tic rules — V1.3 Phase 1 W2.

Three priority SOFT rules from `docs/ai-tic-unified-rule-table.md` §5.1 / §2.2:

- ``pronoun-consistency`` — AI flips a character's pronouns mid-chapter
- ``pov.no-mid-chapter-switch`` — POV switches without scene breaks
- ``narrative.moral-ambiguity-required`` — climax chapters lack moral weight

Each rule is a single pure function (no class, no I/O) that returns a list of
violation dicts. An empty list means PASS.
"""

from .pronoun_consistency import check_pronoun_consistency
from .pov_no_switch import check_pov_no_mid_chapter_switch
from .moral_ambiguity import check_moral_ambiguity

__version__ = "0.2.0"

__all__ = [
    "check_pronoun_consistency",
    "check_pov_no_mid_chapter_switch",
    "check_moral_ambiguity",
]