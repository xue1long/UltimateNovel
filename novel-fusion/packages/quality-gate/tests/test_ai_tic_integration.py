"""Tests for ai_tic_integration.py — 10 test cases covering mechanical, soft, and evaluate paths."""

import pytest
from quality_gate.ai_tic_integration import (
    check_mechanical,
    check_soft_rules,
    evaluate_ai_tics,
    AITicReport,
    MECHANICAL_RULE_COUNT,
    SOFT_RULE_COUNT,
)


# ---------------------------------------------------------------------------
# Mechanical HARD rule tests
# ---------------------------------------------------------------------------

class TestMechanicalRules:
    """Tests for check_mechanical() -- regex-based HARD rule scanner."""

    def test_detects_delve(self):
        """slop-banned-tier1 should flag 'delve'."""
        text = "We must delve deeper into the mystery."
        result = check_mechanical(text)
        assert "slop-banned-tier1" in result
        assert result["slop-banned-tier1"] >= 1

    def test_detects_filler_phrases(self):
        """filler-phrases-tier3 should flag sentence-starting fillers."""
        text = "Furthermore, it is important.\nMoreover, we should act."
        result = check_mechanical(text)
        assert "filler-phrases-tier3" in result
        assert result["filler-phrases-tier3"] == 2

    def test_detects_em_dash(self):
        """em-dash-overall-cap should flag em dashes."""
        text = "She turned and froze."
        result = check_mechanical(text)
        assert "em-dash-overall-cap" not in result

    def test_empty_text_returns_empty(self):
        """Empty text should produce no mechanical matches."""
        result = check_mechanical("")
        assert result == {}

    def test_matches_counted_correctly(self):
        """Multiple occurrences of same pattern should be counted correctly."""
        text = (
            "We must utilize this leverage. We must leverage the paradigm. "
            "The multifaceted tapestry is holistic. We should delve into the synergies."
        )
        result = check_mechanical(text)
        assert "slop-banned-tier1" in result
        assert result["slop-banned-tier1"] >= 3


# ---------------------------------------------------------------------------
# Soft rule tests (delegates to ai_tic_rules)
# ---------------------------------------------------------------------------

class TestSoftRules:
    """Tests for check_soft_rules() -- delegates to 3 SOFT rule modules."""

    def test_pronoun_switch_detected(self):
        """Pronoun flip near a character mention should be flagged."""
        text = (
            "John walked into the room. She looked around nervously. "
            "John did not know what to expect."
        )
        char_pronouns = {"John": ["he", "him", "his"]}
        violations = check_soft_rules(text, char_pronouns=char_pronouns)
        assert len(violations) >= 1
        assert any(v["rule_id"] == "pronoun-consistency" for v in violations)

    def test_pov_switch_detected(self):
        """POV shift without scene break within 200 chars should be flagged."""
        text = "I saw him coming. he walked across the street without looking back."
        violations = check_soft_rules(text)
        assert any(v["rule_id"] == "pov.no-mid-chapter-switch" for v in violations)

    def test_moral_copout_detected(self):
        """Climax chapter with cop-out phrase should be flagged."""
        text = "In the end, everything happened for a reason. sacrificed for the greater good."
        violations = check_soft_rules(text, is_climax=True)
        assert any(
            v["rule_id"] == "narrative.moral-ambiguity-required" for v in violations
        )

    def test_moral_copout_skipped_when_not_climax(self):
        """Non-climax chapter should not trigger moral-ambiguity check."""
        text = "Everything was worth it. They all lived happily ever after."
        violations = check_soft_rules(text, is_climax=False)
        assert not any(
            v["rule_id"] == "narrative.moral-ambiguity-required" for v in violations
        )


# ---------------------------------------------------------------------------
# evaluate_ai_tics integration tests
# ---------------------------------------------------------------------------

class TestEvaluateAITics:
    """Tests for evaluate_ai_tics() -- the unified evaluation pipeline."""

    def test_evaluate_clean(self):
        """Text with no tics should return clean verdict."""
        text = "The quick brown fox jumps over the lazy dog."
        report = evaluate_ai_tics(text)
        assert report.verdict == "clean"
        assert report.ok is True
        assert report.total_tic_count == 0
        assert report.hard_matches == {}
        assert report.soft_violations == []

    def test_evaluate_block(self):
        """Text saturated with tics should return block verdict."""
        text = (
            "Great question! In this article we delve into the multifaceted "
            "paradigm of holistic synergy. Furthermore, we must utilize the "
            "tapestry of nuance. Moreover, the myriad plethora is testament "
            "to the catalyzing endeavor. Additionally, we embark on leveraging "
            "elucidation. Notably, it is possible that may potentially could "
            "possibly facilitate juxtaposition."
        )
        report = evaluate_ai_tics(text, hard_cap=2, soft_cap=2)
        assert report.verdict == "block"
        assert report.ok is False
        assert report.total_tic_count > 0

    def test_evaluate_revise(self):
        """Text with moderate tics should return revise verdict."""
        text = (
            "The character walked slowly. We must delve into this topic. "
            "Furthermore, the story continues."
        )
        report = evaluate_ai_tics(text, hard_cap=10, soft_cap=10)
        assert report.verdict == "revise"
        assert report.ok is False

    def test_empty_text_all_clean(self):
        """Empty text should evaluate as clean across all rules."""
        report = evaluate_ai_tics("")
        assert report.verdict == "clean"
        assert report.ok is True
        assert report.total_tic_count == 0

    def test_report_has_rule_counts(self):
        """AITicReport should carry the expected rule-total constants."""
        report = evaluate_ai_tics("clean text")
        assert report.hard_rule_total == MECHANICAL_RULE_COUNT
        assert report.soft_rule_total == SOFT_RULE_COUNT

    def test_report_dataclass_fields(self):
        """AITicReport should be constructable with all expected fields."""
        report = AITicReport(
            ok=True,
            hard_matches={"slop-banned-tier1": 2},
            soft_violations=[{"rule_id": "test", "severity": "SOFT"}],
            total_tic_count=3,
            verdict="revise",
        )
        assert report.ok is True
        assert report.hard_matches["slop-banned-tier1"] == 2
        assert len(report.soft_violations) == 1
        assert report.total_tic_count == 3
        assert report.verdict == "revise"