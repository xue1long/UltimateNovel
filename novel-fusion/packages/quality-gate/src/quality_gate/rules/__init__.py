"""Quality-gate rule modules."""

from .prose_style import (
    check_s01_adverb_dialogue_tags,
    check_s02_weak_verbs,
    check_s03_filter_words,
    check_s04_cliche_reactions,
    check_s05_telling_not_showing,
    check_s06_unanchored_emotion,
    check_s07_mechanical_paragraph_connectors,
    check_all_prose_rules,
)

__all__ = [
    "check_s01_adverb_dialogue_tags",
    "check_s02_weak_verbs",
    "check_s03_filter_words",
    "check_s04_cliche_reactions",
    "check_s05_telling_not_showing",
    "check_s06_unanchored_emotion",
    "check_s07_mechanical_paragraph_connectors",
    "check_all_prose_rules",
]
