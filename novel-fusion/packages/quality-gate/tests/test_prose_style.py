"""Tests for prose_style.py — S01–S07 anti-AI-slop prose checkers."""

import pytest

from quality_gate.rules.prose_style import (
    check_s01_adverb_dialogue_tags,
    check_s02_weak_verbs,
    check_s03_filter_words,
    check_s04_cliche_reactions,
    check_s05_telling_not_showing,
    check_s06_unanchored_emotion,
    check_s07_mechanical_paragraph_connectors,
    check_all_prose_rules,
)


# ---------------------------------------------------------------------------
# S01 — adverb dialogue tags
# ---------------------------------------------------------------------------

class TestS01AdverbDialogueTags:
    """S01: -ly adverbs in dialogue tags (said quickly, replied angrily, etc.)."""

    def test_bare_said_clean(self):
        """Bare 'said' with no adverb is clean."""
        text = 'John said, "Hello."'
        result = check_s01_adverb_dialogue_tags(text)
        assert result == []

    def test_adverb_tag_detected(self):
        """'said quickly' should be flagged."""
        text = '"I\'m fine," he said quickly.'
        result = check_s01_adverb_dialogue_tags(text)
        assert len(result) == 1
        assert result[0]["rule_id"] == "S01.adverb-dialogue-tags"
        assert result[0]["severity"] == "HARD"
        assert "quickly" in result[0]["text"]

    def test_multiple_adverb_tags(self):
        """Multiple adverb-tag violations in one text."""
        text = (
            '"What do you want?" she asked nervously.\n'
            '"I don\'t know," he replied softly.\n'
            '"Fine," John said angrily.'
        )
        result = check_s01_adverb_dialogue_tags(text)
        assert len(result) == 3
        rule_ids = [v["rule_id"] for v in result]
        assert all(r == "S01.adverb-dialogue-tags" for r in rule_ids)

    def test_whispered_nervously(self):
        """'whispered nervously' is a classic LLM dialogue tag."""
        text = '"Don\'t tell anyone," she whispered nervously.'
        result = check_s01_adverb_dialogue_tags(text)
        assert len(result) == 1
        assert "nervously" in result[0]["text"]

    def test_no_false_positive_on_regular_adverb(self):
        """Adverb not in a dialogue tag should not be flagged."""
        text = "She walked quickly down the hall."
        result = check_s01_adverb_dialogue_tags(text)
        assert result == []


# ---------------------------------------------------------------------------
# S02 — weak verbs
# ---------------------------------------------------------------------------

class TestS02WeakVerbs:
    """S02: Weak / progressive verb constructions."""

    @pytest.mark.parametrize(
        "text,description",
        [
            ("He was walking down the street.", "was + -ing"),
            ("They were running late.", "were + -ing"),
            ("She was thinking about the problem.", "was + -ing"),
        ],
    )
    def test_be_progressive(self, text, description):
        """Progressive with 'be' should be flagged."""
        result = check_s02_weak_verbs(text)
        assert len(result) == 1, f"Expected 1 violation for {description}"
        assert result[0]["rule_id"] == "S02.weak-verbs"

    def test_had_been_progressive(self):
        """'had been + -ing' pattern flagged."""
        text = "She had been waiting for hours."
        result = check_s02_weak_verbs(text)
        assert len(result) == 1

    def test_seemed_to(self):
        """'seemed to' flagged as weak catenative."""
        text = "She seemed to understand."
        result = check_s02_weak_verbs(text)
        assert len(result) == 1
        assert "seemed to" in result[0]["text"]

    def test_appeared_to(self):
        """'appeared to' flagged as weak catenative."""
        text = "He appeared to know the answer."
        result = check_s02_weak_verbs(text)
        assert len(result) == 1

    def test_would_slowly(self):
        """'would slowly' flagged."""
        text = "He would slowly walk toward the door."
        result = check_s02_weak_verbs(text)
        assert len(result) == 1

    def test_would_eventually(self):
        """'would eventually' flagged."""
        text = "She would eventually learn the truth."
        result = check_s02_weak_verbs(text)
        assert len(result) == 1

    def test_clean_prose(self):
        """Normal past-tense verbs are clean."""
        text = "He walked down the street. She arrived early. They understood."
        result = check_s02_weak_verbs(text)
        assert result == []

    def test_multiple_weak_verbs(self):
        """Multiple violations in one text."""
        text = (
            "She was walking home. He seemed to hesitate. "
            "They were waiting for news."
        )
        result = check_s02_weak_verbs(text)
        assert len(result) == 3


# ---------------------------------------------------------------------------
# S03 — filter words
# ---------------------------------------------------------------------------

class TestS03FilterWords:
    """S03: Filter-word perception intrusions."""

    @pytest.mark.parametrize(
        "text,match",
        [
            ("I saw that the door was open.", "I saw that"),
            ("I heard him say something strange.", "I heard"),
            ("I noticed the tension in the room.", "I noticed"),
            ("I realized she was lying.", "I realized"),
            ("I watched as the light flickered.", "I watched"),
            ("I felt that something was wrong.", "I felt that"),
            ("I felt as if the world had shifted.", "I felt as if"),
        ],
    )
    def test_filter_word_detected(self, text, match):
        """Filter words should be flagged."""
        result = check_s03_filter_words(text)
        assert len(result) == 1, f"Expected 1 violation for: {text}"
        assert match in result[0]["text"]

    def test_no_false_positive(self):
        """Clean prose without filter words is clean."""
        text = "The door was open. Something strange had been said. Tension filled the room."
        result = check_s03_filter_words(text)
        assert result == []


# ---------------------------------------------------------------------------
# S04 — cliché reactions
# ---------------------------------------------------------------------------

class TestS04ClicheReactions:
    """S04: Cliché physical reaction phrases."""

    @pytest.mark.parametrize(
        "phrase",
        [
            "heart sank",
            "eyes widened",
            "blood boiled",
            "time stood still",
            "breath caught",
            "stomach churned",
            "palms grew sweaty",
        ],
    )
    def test_each_cliche_detected(self, phrase):
        """Each listed cliché phrase should be flagged."""
        text = f"His {phrase} when he heard the news."
        result = check_s04_cliche_reactions(text)
        assert len(result) == 1
        assert result[0]["rule_id"] == "S04.cliche-reactions"
        assert phrase in result[0]["text"]

    def test_clean_prose_no_cliches(self):
        """Normal prose without cliché phrases is clean."""
        text = "He tensed. She flinched. The room went silent."
        result = check_s04_cliche_reactions(text)
        assert result == []


# ---------------------------------------------------------------------------
# S05 — telling not showing
# ---------------------------------------------------------------------------

class TestS05TellingNotShowing:
    """S05: Direct emotion statements (telling instead of showing)."""

    def test_he_was_angry(self):
        """'He was angry.' flagged."""
        text = "He was angry when she opened the letter."
        result = check_s05_telling_not_showing(text)
        assert len(result) == 1
        assert result[0]["rule_id"] == "S05.telling-not-showing"

    def test_he_was_furious(self):
        """'He was furious.' flagged."""
        text = "He was furious."
        result = check_s05_telling_not_showing(text)
        assert len(result) == 1

    def test_she_felt_scared(self):
        """'She felt scared.' flagged."""
        text = "She felt scared."
        result = check_s05_telling_not_showing(text)
        assert len(result) == 1
        assert "scared" in result[0]["text"]

    def test_she_felt_afraid(self):
        """'She felt afraid.' flagged."""
        text = "She felt afraid of the dark."
        result = check_s05_telling_not_showing(text)
        assert len(result) == 1

    def test_they_were_confused(self):
        """'They were confused.' flagged."""
        text = "They were confused by the message."
        result = check_s05_telling_not_showing(text)
        assert len(result) == 1

    def test_no_false_positive(self):
        """Prose showing behavior is clean."""
        text = "He threw the folder on the table. His jaw tightened."
        result = check_s05_telling_not_showing(text)
        assert result == []


# ---------------------------------------------------------------------------
# S06 — unanchored emotion
# ---------------------------------------------------------------------------

class TestS06UnanchoredEmotion:
    """S06: Abstract emotions without sensory anchoring."""

    def test_fear_with_anchor_clean(self):
        """'Fear gripped her.' is anchored — no violation."""
        text = "Fear gripped her."
        result = check_s06_unanchored_emotion(text)
        assert result == []

    def test_fear_with_anchor_chest_clean(self):
        """'Fear spread through her chest.' is anchored."""
        text = "Fear spread through her chest."
        result = check_s06_unanchored_emotion(text)
        assert result == []

    def test_fear_unanchored(self):
        """Bare 'Fear.' with no sensory anchor within 30 chars — violation."""
        text = "Fear. She stood frozen in the doorway, unable to move."
        result = check_s06_unanchored_emotion(text)
        assert len(result) == 1
        assert result[0]["rule_id"] == "S06.unanchored-emotion"

    def test_sadness_unanchored(self):
        """'A wave of sadness' without anchor word — violation."""
        text = "A wave of sadness washed over her."
        result = check_s06_unanchored_emotion(text)
        assert len(result) == 1

    def test_joy_unanchored(self):
        """'Joy' within 30 chars of body anchor is clean."""
        text = "Joy filled her body."
        result = check_s06_unanchored_emotion(text)
        assert result == []

    def test_multiple_unanchored_emotions(self):
        """Multiple unanchored emotion words each get flagged."""
        text = "Fear. Panic. Despair. The silence was total."
        result = check_s06_unanchored_emotion(text)
        assert len(result) == 3


# ---------------------------------------------------------------------------
# S07 — mechanical paragraph connectors
# ---------------------------------------------------------------------------

class TestS07MechanicalParagraphConnectors:
    """S07: 3+ consecutive paragraphs starting with connective adverbs."""

    def test_three_then_paragraphs(self):
        """Three paragraphs starting with 'Then' triggers violation."""
        text = (
            "He opened the door.\n\n"
            "Then she stepped inside.\n\n"
            "Then he followed.\n\n"
            "Then the door closed behind them."
        )
        result = check_s07_mechanical_paragraph_connectors(text)
        assert len(result) >= 1
        assert result[0]["rule_id"] == "S07.mechanical-paragraph-connectors"
        assert result[0]["severity"] == "HARD"

    def test_three_next_paragraphs(self):
        """Three paragraphs starting with 'Next' triggers violation."""
        text = (
            "First he checked the lock.\n\n"
            "Next she looked under the bed.\n\n"
            "Next he opened the closet.\n\n"
            "Next they both froze."
        )
        result = check_s07_mechanical_paragraph_connectors(text)
        assert len(result) >= 1

    def test_mixed_connectors_three(self):
        """Mix of Then / After that / Next still counts."""
        text = (
            "Then he arrived.\n\n"
            "After that she spoke.\n\n"
            "Next they left."
        )
        result = check_s07_mechanical_paragraph_connectors(text)
        assert len(result) >= 1

    def test_only_two_connectors_clean(self):
        """Two connector paragraphs should not trigger S07."""
        text = (
            "Then he arrived.\n\n"
            "Then she left."
        )
        result = check_s07_mechanical_paragraph_connectors(text)
        assert result == []

    def test_normal_paragraph_flow_clean(self):
        """Normal varied paragraph openings are clean."""
        text = (
            "He opened the door. She stepped inside.\n\n"
            "The room was dark. A candle flickered on the table.\n\n"
            "She sat down. He remained standing."
        )
        result = check_s07_mechanical_paragraph_connectors(text)
        assert result == []


# ---------------------------------------------------------------------------
# check_all_prose_rules aggregator
# ---------------------------------------------------------------------------

class TestCheckAllProseRules:
    """Integration test: check_all_prose_rules aggregates all 7 rules."""

    def test_clean_prose_returns_empty(self):
        """Completely clean prose produces no violations."""
        text = (
            "He walked down the narrow street. A cold wind blew through "
            "the alley. She stood waiting, her hands in her pockets. "
            '"We need to go," she said.'
        )
        result = check_all_prose_rules(text)
        assert result == []

    def test_all_rules_trigger(self):
        """Text containing violations from every rule produces exactly 7 rules hit."""
        text = (
            '"You need to leave," she said angrily.\n\n'      # S01
            "He was walking away slowly.\n\n"                  # S02
            "I saw that the door was open.\n\n"                # S03
            "His heart sank.\n\n"                              # S04
            "He was angry.\n\n"                               # S05
            "Fear. She couldn't move.\n\n"                    # S06
            "Then he turned.\n\n"                             # S07
            "Then she followed.\n\n"                          # S07
            "Then everything changed."                        # S07
        )
        result = check_all_prose_rules(text)
        rule_ids = {v["rule_id"] for v in result}
        assert "S01.adverb-dialogue-tags" in rule_ids
        assert "S02.weak-verbs" in rule_ids
        assert "S03.filter-words" in rule_ids
        assert "S04.cliche-reactions" in rule_ids
        assert "S05.telling-not-showing" in rule_ids
        assert "S06.unanchored-emotion" in rule_ids
        assert "S07.mechanical-paragraph-connectors" in rule_ids

    def test_line_numbers_present(self):
        """Every violation carries a line number."""
        text = '"Go now," she said quickly.\n\nI noticed the blood on the floor.'
        result = check_all_prose_rules(text)
        for v in result:
            assert "line" in v
            assert isinstance(v["line"], int)
            assert v["line"] > 0

    def test_message_always_present(self):
        """Every violation carries a human-readable message."""
        text = "I saw that the door was open."
        result = check_all_prose_rules(text)
        assert len(result) == 1
        assert "message" in result[0]
        assert len(result[0]["message"]) > 10
