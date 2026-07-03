"""test_3_rules.py — Unit tests for the 3 priority AI-tic rules.

Covers:
- pronoun_consistency (check_pronoun_consistency)
- pov_no_switch (check_pov_no_mid_chapter_switch)
- moral_ambiguity (check_moral_ambiguity)

Stdlib-only tests; pytest for runner.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Make the ai_tic_rules package importable when this file is run directly
# (e.g. ``pytest scripts/ai_tic_rules/test_3_rules.py``).
PACKAGE_PARENT = Path(__file__).resolve().parent.parent
if str(PACKAGE_PARENT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_PARENT))

from ai_tic_rules import (  # noqa: E402
    check_moral_ambiguity,
    check_pov_no_mid_chapter_switch,
    check_pronoun_consistency,
)


# ---------------------------------------------------------------------------
# pronoun-consistency
# ---------------------------------------------------------------------------

def test_pronoun_consistency_detects_switch():
    """他→她 切换 — 应检出至少 1 个 violation。"""
    chapter = "张三走了进来。他环顾四周。她看见了他。"
    result = check_pronoun_consistency(chapter, {"张三": ["他"]})
    assert len(result) >= 1
    assert result[0]["switch_count"] >= 1
    assert result[0]["rule_id"] == "pronoun-consistency"
    assert result[0]["severity"] == "SOFT"
    assert result[0]["char_id"] == "张三"


def test_pronoun_consistency_passes_consistent():
    """全程用 '他' — 应 PASS(空列表)。"""
    chapter = "张三走了进来。他笑了。他点头。他走了。"
    result = check_pronoun_consistency(chapter, {"张三": ["他"]})
    assert result == []


def test_pronoun_consistency_english_she_he_switch():
    """英文 she → he 中途翻转 — 应检出。"""
    chapter = "Alice walked in. She looked around. He saw her."
    result = check_pronoun_consistency(chapter, {"Alice": ["she", "her"]})
    assert len(result) >= 1
    assert result[0]["char_id"] == "Alice"
    assert result[0]["switch_count"] >= 1


def test_pronoun_consistency_empty_text_returns_empty():
    """空文本 → PASS。"""
    assert check_pronoun_consistency("", {"Alice": ["she"]}) == []


def test_pronoun_consistency_no_mentions_returns_empty():
    """角色未出现在文本中 → PASS。"""
    chapter = "大雨倾盆而下。"
    result = check_pronoun_consistency(chapter, {"Alice": ["she"]})
    assert result == []


# ---------------------------------------------------------------------------
# pov.no-mid-chapter-switch
# ---------------------------------------------------------------------------

def test_pov_no_switch_detects_mid_chapter():
    """他→我 中间无 *** — 应检出 violation。"""
    chapter = "他走进门。我看到了他。"
    result = check_pov_no_mid_chapter_switch(chapter)
    assert len(result) >= 1
    assert result[0]["rule_id"] == "pov.no-mid-chapter-switch"
    assert result[0]["switch_count"] >= 1
    # violation tuple: (position, from_pov, to_pov, distance)
    pos, from_pov, to_pov, dist = result[0]["violations"][0]
    assert from_pov in ("third_limited", "first_person")
    assert to_pov in ("third_limited", "first_person")
    assert from_pov != to_pov
    assert dist < 200


def test_pov_no_switch_passes_with_scene_break():
    """他 → 我 中间有 *** 场景分隔 — 应 PASS。"""
    chapter = "他走进门。\n\n***\n\n我看到了他。"
    result = check_pov_no_mid_chapter_switch(chapter)
    assert result == []


def test_pov_no_switch_passes_with_triple_blank_line():
    """三连换行(\\n\\n\\n)也是合法 scene break — 应 PASS。"""
    chapter = "他走进门。\n\n\n我看到了他。"
    result = check_pov_no_mid_chapter_switch(chapter)
    assert result == []


def test_pov_no_switch_single_pov_passes():
    """只有 first_person POV — 应 PASS。"""
    chapter = "我走进门。我环顾四周。我看见了他。"
    result = check_pov_no_mid_chapter_switch(chapter)
    assert result == []


def test_pov_no_switch_empty_text_returns_empty():
    """空文本 → PASS。"""
    assert check_pov_no_mid_chapter_switch("") == []


# ---------------------------------------------------------------------------
# narrative.moral-ambiguity-required (climax-only)
# ---------------------------------------------------------------------------

def test_moral_ambiguity_skipped_non_climax():
    """非 climax 章,即使出现 cop-out 短语 → PASS(规则不适用)。"""
    chapter = "为大局牺牲，角色们最终得到了幸福。"
    result = check_moral_ambiguity(chapter, is_climax=False)
    assert result == []


def test_moral_ambiguity_detects_climax_copout():
    """climax 章出现 '为大局牺牲' + '得到了幸福' — 应检出 violation。"""
    chapter = "为大局牺牲，角色们最终得到了幸福。"
    result = check_moral_ambiguity(chapter, is_climax=True)
    assert len(result) >= 1
    assert result[0]["rule_id"] == "narrative.moral-ambiguity-required"
    assert result[0]["severity"] == "SOFT"
    assert result[0]["scope"] == "climax-only"
    # 至少有 1 个命中(为大局牺牲 / 所有人都得到了幸福 之一)
    assert result[0]["count"] >= 1
    found_phrases = {v["phrase"] for v in result[0]["violations"]}
    assert found_phrases & {"为大局牺牲", "所有人都得到了幸福"}


def test_moral_ambiguity_passes_climax_with_ambiguity():
    """climax 章无 cop-out 短语 — 应 PASS。"""
    chapter = "角色做出了错误的选择，背负了无法挽回的代价。"
    result = check_moral_ambiguity(chapter, is_climax=True)
    assert result == []


def test_moral_ambiguity_english_copout_in_climax():
    """climax 章英文 'happily ever after' — 应检出。"""
    chapter = "And they all lived happily ever after."
    result = check_moral_ambiguity(chapter, is_climax=True)
    assert len(result) >= 1
    found_phrases = {v["phrase"] for v in result[0]["violations"]}
    assert "happily ever after" in found_phrases


def test_moral_ambiguity_empty_text_returns_empty():
    """空 climax 文本 → PASS。"""
    assert check_moral_ambiguity("", is_climax=True) == []


# ---------------------------------------------------------------------------
# Smoke test: package-level import
# ---------------------------------------------------------------------------

def test_package_exports():
    """__init__ exports 3 functions with __version__."""
    import ai_tic_rules

    assert ai_tic_rules.__version__ == "0.2.0"
    assert callable(ai_tic_rules.check_pronoun_consistency)
    assert callable(ai_tic_rules.check_pov_no_mid_chapter_switch)
    assert callable(ai_tic_rules.check_moral_ambiguity)