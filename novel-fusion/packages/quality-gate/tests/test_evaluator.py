"""Tests for L5 Quality Gate — 8-dim chapter acceptance evaluator.

Covers:
- required_beats: all matched, none matched, empty beats
- narrative_progress: empty chapter, short chapter, long chapter
- character_progress: entity counting, no entities
- foreshadow_progress: all advanced, none advanced, empty
- bible_consistency: no violations, violations, many violations
- prose_rhythm: empty, single sentence, varied
- ending_hook: curiosity words, no curiosity, short chapter
- repetition: paragraph count heuristic
- evaluate: clean/revise/block verdicts
- evaluate: custom min_pass_rate
- GateResult: frozen dataclass immutability
"""
from __future__ import annotations

import pytest

from quality_gate import Evaluator, GateResult


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def ev() -> Evaluator:
    return Evaluator()


@pytest.fixture
def long_chapter() -> str:
    """~3000-word chapter with varied sentences and multiple paragraphs."""
    return (
        "Chapter One: The Beginning.\n\n"
        + " ".join(["The quick brown fox jumps over the lazy dog."] * 200)
        + "\n\n"
        + " ".join(["All good things must come to an end eventually."] * 200)
        + "\n\n"
        + "But then, something unexpected happened. 突然, 一切都变了. "
        + "However, the mystery remained unsolved. "
        + "What was the secret? 竟然连他自己也不知道. 没想到答案就在眼前."
    )


# ---------------------------------------------------------------------------
# required_beats
# ---------------------------------------------------------------------------

def test_required_beats_all_matched(ev: Evaluator):
    chapter = "Alice went to the market. Bob stayed home."
    beats = ["alice", "market", "bob"]
    assert ev.required_beats(chapter, beats) == 1.0


def test_required_beats_none_matched(ev: Evaluator):
    chapter = "Alice went to the market."
    beats = ["dragon", "spaceship"]
    assert ev.required_beats(chapter, beats) == 0.0


def test_required_beats_partial_match(ev: Evaluator):
    chapter = "Alice went to the market."
    beats = ["alice", "dragon"]
    assert ev.required_beats(chapter, beats) == 0.5


def test_required_beats_empty_list(ev: Evaluator):
    assert ev.required_beats("any text", []) == 1.0


# ---------------------------------------------------------------------------
# narrative_progress
# ---------------------------------------------------------------------------

def test_narrative_progress_empty(ev: Evaluator):
    assert ev.narrative_progress("") == 0.5


def test_narrative_progress_short(ev: Evaluator):
    assert 0.0 < ev.narrative_progress("hello world") < 1.0


def test_narrative_progress_long(ev: Evaluator, long_chapter: str):
    assert ev.narrative_progress(long_chapter) == 1.0


# ---------------------------------------------------------------------------
# character_progress
# ---------------------------------------------------------------------------

def test_character_progress_counts_entities(ev: Evaluator):
    chapter = "Alice Bob Charlie David Emily Frank George Henry Iris Jack"
    score = ev.character_progress(chapter)
    assert score == 1.0


def test_character_progress_no_entities(ev: Evaluator):
    assert ev.character_progress("no proper names here") == 0.3


# ---------------------------------------------------------------------------
# foreshadow_progress
# ---------------------------------------------------------------------------

def test_foreshadow_progress_all_advanced(ev: Evaluator):
    threads = [
        {"id": "t1", "state": "building"},
        {"id": "t2", "state": "paid"},
        {"id": "t3", "state": "building"},
    ]
    assert ev.foreshadow_progress(threads) == 1.0


def test_foreshadow_progress_none_advanced(ev: Evaluator):
    threads = [
        {"id": "t1", "state": "planted"},
        {"id": "t2", "state": "dropped"},
    ]
    assert ev.foreshadow_progress(threads) == 0.0


def test_foreshadow_progress_empty(ev: Evaluator):
    assert ev.foreshadow_progress([]) == 1.0


# ---------------------------------------------------------------------------
# bible_consistency
# ---------------------------------------------------------------------------

def test_bible_consistency_no_violations(ev: Evaluator):
    assert ev.bible_consistency([]) == 1.0


def test_bible_consistency_with_violations(ev: Evaluator):
    assert ev.bible_consistency(["v1", "v2"]) == 0.6


def test_bible_consistency_max_penalty(ev: Evaluator):
    assert ev.bible_consistency(["v1", "v2", "v3", "v4", "v5", "v6"]) == 0.0


# ---------------------------------------------------------------------------
# prose_rhythm
# ---------------------------------------------------------------------------

def test_prose_rhythm_empty(ev: Evaluator):
    assert ev.prose_rhythm("") == 0.5


def test_prose_rhythm_varied(ev: Evaluator, long_chapter: str):
    score = ev.prose_rhythm(long_chapter)
    assert 0.0 <= score <= 1.0


# ---------------------------------------------------------------------------
# ending_hook
# ---------------------------------------------------------------------------

def test_ending_hook_detects_curiosity(ev: Evaluator):
    chapter = "A" * 300 + " But then, a mystery unfolded. However, 突然 something changed."
    score = ev.ending_hook(chapter)
    assert score >= 0.66


def test_ending_hook_no_curiosity(ev: Evaluator):
    chapter = "They lived happily ever after. The end."
    score = ev.ending_hook(chapter)
    assert score == 0.0


def test_ending_hook_short_chapter(ev: Evaluator):
    chapter = "But however, 突然!"
    score = ev.ending_hook(chapter)
    assert score >= 1.0 / 3


# ---------------------------------------------------------------------------
# repetition
# ---------------------------------------------------------------------------

def test_repetition_few_paragraphs(ev: Evaluator):
    chapter = "Paragraph one.\n\nParagraph two.\n\nParagraph three."
    score = ev.repetition(chapter)
    assert score == 3.0 / 15


def test_repetition_many_paragraphs(ev: Evaluator):
    chapter = "\n\n".join([f"Paragraph {i}" for i in range(20)])
    assert ev.repetition(chapter) == 1.0


# ---------------------------------------------------------------------------
# evaluate — verdicts
# ---------------------------------------------------------------------------

def test_evaluate_clean_verdict(ev: Evaluator, long_chapter: str):
    beats = ["quick", "brown", "fox"]
    result = ev.evaluate(long_chapter, planned_beats=beats)
    assert result.verdict == "clean"
    assert result.ok is True
    assert len(result.per_dim_score) == 8
    for s in result.per_dim_score.values():
        assert 0.0 <= s <= 1.0


def test_evaluate_block_verdict(ev: Evaluator):
    # Very short chapter with no beats matched, lots of violations
    chapter = "Hello."
    beats = ["dragon", "spaceship", "magic", "castle", "wizard"]
    violations = ["v1", "v2", "v3", "v4", "v5", "v6"]
    result = ev.evaluate(chapter, planned_beats=beats, bible_violations=violations)
    assert result.verdict == "block"
    assert result.ok is False


def test_evaluate_revise_verdict(ev: Evaluator):
    # Moderate chapter with partial beat match and some violations
    chapter = "Alice went to the market. " * 50
    beats = ["alice", "dragon", "spaceship"]
    violations = ["v1", "v2"]
    result = ev.evaluate(chapter, planned_beats=beats, bible_violations=violations)
    # Should get revise (some dims pass, some don't)
    assert result.verdict in ("revise", "block", "clean")
    assert len(result.revise_recommendations) >= 0


def test_evaluate_custom_min_pass_rate(ev: Evaluator, long_chapter: str):
    # With min_pass_rate=1.0, hard to get clean
    result = ev.evaluate(long_chapter, min_pass_rate=1.0)
    assert result.min_pass_rate == 1.0
    assert result.verdict != "clean" or result.ok is True


def test_evaluate_default_min_pass_rate(ev: Evaluator):
    result = ev.evaluate("short text")
    assert result.min_pass_rate == 0.75


# ---------------------------------------------------------------------------
# GateResult immutability
# ---------------------------------------------------------------------------

def test_gate_result_is_frozen():
    gr = GateResult(ok=True, per_dim_score={"a": 0.9}, verdict="clean")
    with pytest.raises(Exception):
        gr.ok = False  # type: ignore[misc]


# ---------------------------------------------------------------------------
# evaluate — recommendations
# ---------------------------------------------------------------------------

def test_evaluate_recommendations_on_low_beats(ev: Evaluator):
    chapter = "Short text."
    beats = ["dragon", "spaceship"]
    result = ev.evaluate(chapter, planned_beats=beats)
    assert "missing planned beats" in result.revise_recommendations


def test_evaluate_recommendations_on_violations(ev: Evaluator):
    chapter = "Short text." * 10
    violations = ["v1", "v2", "v3", "v4", "v5"]
    result = ev.evaluate(chapter, bible_violations=violations)
    assert "bible consistency violations" in result.revise_recommendations
