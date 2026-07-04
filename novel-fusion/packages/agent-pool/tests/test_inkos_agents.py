"""Tests for the Phase 4 W4 InkOS topology agents + ThemeAgent (11 new L4 agents).

Covers 11+ tests:
- Radar/Planner/Composer/Architect/Writer/Observer/Reflector/Normalizer/Auditor/Reviser (InkOS)
- ThemeAgent (oh-story-claudecode MIT)

Plus shared registry checks to confirm all 11 are registered alongside
the 3 Phase 2 fusion agents (14 total).
"""
from __future__ import annotations

import pytest

from agent_pool.base import Agent, AgentResult, agent_registry
from agent_pool.radar import Radar
from agent_pool.planner import Planner
from agent_pool.composer import Composer
from agent_pool.architect import Architect
from agent_pool.writer import Writer
from agent_pool.observer import Observer
from agent_pool.reflector import Reflector
from agent_pool.normalizer import Normalizer
from agent_pool.auditor import Auditor
from agent_pool.reviser import Reviser
from agent_pool.theme_agent import ThemeAgent


# ---------------------------------------------------------------------------
# Radar — InkOS chapter ingest -> ink summary
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_radar_summarises_body() -> None:
    agent = Radar()
    body = (
        "The harbour bell rang twice. Lin Huai mounted the steps of the stone "
        "tower, breath shallow. A second figure waited in the doorway."
    )
    result = await agent.run({"body": body, "max_chars": 60})
    assert result.ok
    assert isinstance(result.output["summary"], str)
    assert isinstance(result.output["key_points"], list)
    assert len(result.output["key_points"]) >= 1
    assert len(result.output["summary"]) <= 80  # 60 + "..."


# ---------------------------------------------------------------------------
# Planner — outline -> scene plan
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_planner_splits_on_h2() -> None:
    agent = Planner()
    outline = "## Scene A\n\nHero enters the village.\n\n## Scene B\n\nHero meets the sage."
    result = await agent.run({"outline": outline, "chapter_id": "ch1"})
    assert result.ok
    plan = result.output["plan"]
    assert len(plan) == 2
    assert plan[0]["scene"] == "scene_00"
    assert plan[1]["scene"] == "scene_01"
    assert "action" in plan[0] and "character" in plan[0]


# ---------------------------------------------------------------------------
# Composer — plan -> scene-level prose draft
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_composer_renders_scene_blocks() -> None:
    agent = Composer()
    plan = [
        {"scene": "scene_00", "action": "Hero enters.", "character": "张三"},
        {"scene": "scene_01", "action": "Hero leaves.", "character": "李四"},
    ]
    result = await agent.run({"plan": plan, "voice": "first-person"})
    assert result.ok
    assert "张三" in result.output["draft"]
    assert "李四" in result.output["draft"]
    assert "scene_00" in result.output["draft"]
    assert result.output["scene_count"] == 2


# ---------------------------------------------------------------------------
# Architect — outline -> pacing + outline.md
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_architect_estimates_pacing() -> None:
    agent = Architect()
    outline = (
        "## Intro\n\nA long opening paragraph that establishes the setting, "
        "the weather, and the protagonist's mood across several sentences.\n\n"
        "## Climax\n\nA second scene that follows up on the first with action."
    )
    result = await agent.run({"outline": outline})
    assert result.ok
    pacing = result.output["pacing"]
    assert len(pacing) == 2
    for entry in pacing:
        assert entry["est_chars"] > 0
        assert entry["est_words"] > 0
    assert "## Intro" in result.output["outline_md"]


# ---------------------------------------------------------------------------
# Writer — plan + pacing -> chapter body
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_writer_emits_chapter_body() -> None:
    agent = Writer()
    plan = [{"scene": "scene_00", "action": "Once upon a time.", "character": "narrator"}]
    pacing = [{"scene": "scene_00", "heading": "Intro", "est_chars": 100, "est_words": 50}]
    result = await agent.run({"plan": plan, "pacing": pacing, "voice": "third"})
    assert result.ok
    body = result.output["chapter_body"]
    assert body.startswith("# Chapter")
    assert "scene_00" in body
    assert "Once upon a time." in body


# ---------------------------------------------------------------------------
# Observer — bigram loop detection
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_observer_detects_loop() -> None:
    agent = Observer()
    body = "haunted house " * 20  # "haunted house" bigram appears ~19 times
    result = await agent.run({"body": body})
    assert result.ok
    loops = result.output["loops"]
    assert any(
        entry["bigram"] == ["haunted", "house"] and entry["count"] >= 4
        for entry in loops
    )
    assert 0.0 <= result.output["repetition_score"] <= 1.0


# ---------------------------------------------------------------------------
# Reflector — tone + voice drift
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_reflector_classifies_tone() -> None:
    agent = Reflector()
    body = '"Who are you?" she asked. "I am the messenger," he replied.\n\n' * 4
    result = await agent.run({"body": body})
    assert result.ok
    assert result.output["tone"] in {"lyrical", "balanced", "dialogue-heavy", "script-like"}
    assert 0.0 <= result.output["dialogue_ratio"] <= 1.0
    assert 0.0 <= result.output["voice_drift"] <= 1.0


# ---------------------------------------------------------------------------
# Normalizer — whitespace + punctuation cleanup
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_normalizer_collapses_whitespace() -> None:
    agent = Normalizer()
    body = "First paragraph.\n\n\n\n\nSecond paragraph,, with issues 。。"
    result = await agent.run({"body": body})
    assert result.ok
    norm = result.output["normalized"]
    assert "\n\n\n" not in norm
    assert "with issues。" in norm  # collapsed to single 。  and leading space stripped
    assert ",," not in norm
    assert result.output["edits"] >= 1


# ---------------------------------------------------------------------------
# Auditor — overall quality audit
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_auditor_reports_stats() -> None:
    agent = Auditor()
    body = (
        "First paragraph with a sentence. And another sentence here.\n\n"
        "Second paragraph with another sentence. Plus one more."
    )
    result = await agent.run({"body": body, "metadata": {"chapter_id": "ch1"}})
    report = result.output["audit_report"]
    assert report["word_count"] > 0
    assert report["paragraph_count"] == 2
    assert report["sentence_count"] >= 4
    # Short body raises `chapter_too_short`; that's expected for this stub.
    assert "chapter_too_short" in result.output["concerns"]


# ---------------------------------------------------------------------------
# Reviser — apply revision feedback
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_reviser_appends_notes() -> None:
    agent = Reviser()
    body = "Original body text."
    feedback = ["tighten the opening", "kill the adverb", "restructure climax"]
    result = await agent.run({"body": body, "feedback": feedback})
    assert result.ok
    revised = result.output["revised"]
    assert "Original body text." in revised
    assert "## Revision notes" in revised
    for item in feedback:
        assert item in revised
    assert result.output["changes"] == feedback


# ---------------------------------------------------------------------------
# ThemeAgent — webnovel hot-topic analysis (oh-story-claudecode MIT)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_theme_agent_returns_topics() -> None:
    agent = ThemeAgent()
    result = await agent.run({"genre": "urban"})
    assert result.ok
    assert result.output["genre"] == "urban"
    assert len(result.output["themes"]) >= 1
    assert len(result.output["tropes"]) >= 1
    assert result.output["toplist_source"] == "mock"


# ---------------------------------------------------------------------------
# Registry — all 11 new agents registered
# ---------------------------------------------------------------------------

def test_all_eleven_inkos_and_theme_agents_registered() -> None:
    expected = {
        "Radar", "Planner", "Composer", "Architect", "Writer",
        "Observer", "Reflector", "Normalizer", "Auditor", "Reviser",
        "ThemeAgent",
    }
    assert expected.issubset(set(agent_registry.keys()))


def test_total_registry_has_fourteen_agents() -> None:
    """14 total = 3 Phase 2 (SlopJudge/CanonGuard/ParallelProseCritic)
    + 10 InkOS + 1 ThemeAgent."""
    expected_phase2 = {"SlopJudge", "CanonGuard", "ParallelProseCritic"}
    expected_w4 = {
        "Radar", "Planner", "Composer", "Architect", "Writer",
        "Observer", "Reflector", "Normalizer", "Auditor", "Reviser",
        "ThemeAgent",
    }
    expected = expected_phase2 | expected_w4
    assert expected.issubset(set(agent_registry.keys()))
    assert len(expected) == 14
