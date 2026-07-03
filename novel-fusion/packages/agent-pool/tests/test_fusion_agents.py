"""Tests for the 3 fusion-specific L4 agents (Phase 2).

Covers 8+ tests:
- SlopJudge: detects slop, clean text, block threshold
- CanonGuard: unknown character, clean text
- ParallelProseCritic: scores format, verdict clean
- Registry: all 3 agents registered
"""

from __future__ import annotations

import pytest

from agent_pool.base import Agent, AgentResult, agent_registry
from agent_pool.slop_judge import SlopJudge
from agent_pool.canon_guard import CanonGuard
from agent_pool.parallel_prose_critic import ParallelProseCritic


# ---------------------------------------------------------------------------
# SlopJudge
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_slop_judge_detects_delve() -> None:
    """SlopJudge flags 'delve' as a banned tier-1 word."""
    agent = SlopJudge()
    result = await agent.run({"chapter_text": "We must delve into the mystery."})
    assert result.ok
    assert result.output["verdict"] == "revise"  # 1 tic -> revise
    assert "slop-banned-tier1" in result.output["mechanical_tics"]
    assert result.output["mechanical_tics"]["slop-banned-tier1"] == 1


@pytest.mark.asyncio
async def test_slop_judge_clean_text() -> None:
    """SlopJudge returns clean verdict on prose with no mechanical tics."""
    agent = SlopJudge()
    result = await agent.run({
        "chapter_text": (
            "The morning light filtered through the curtains. "
            "She stood by the window, watching the street below."
        )
    })
    assert result.ok
    assert result.output["verdict"] == "clean"
    assert result.output["total_tic_count"] == 0
    assert result.output["llm_judge_score"] == 1.0


@pytest.mark.asyncio
async def test_slop_judge_block_threshold() -> None:
    """SlopJudge returns block when tic count exceeds 3."""
    agent = SlopJudge()
    # Each "delve" + each "myriad" = separate match
    text = " ".join(["delve"] * 4 + ["myriad"] * 4)
    result = await agent.run({"chapter_text": text})
    assert result.ok
    assert result.output["verdict"] == "block"
    assert result.output["total_tic_count"] >= 8


@pytest.mark.asyncio
async def test_slop_judge_result_structure() -> None:
    """AgentResult from SlopJudge has expected fields."""
    agent = SlopJudge()
    result = await agent.run({"chapter_text": "A clean sentence."})
    assert isinstance(result, AgentResult)
    assert result.agent_id == "SlopJudge"
    assert result.ok is True
    assert isinstance(result.output, dict)
    assert "verdict" in result.output
    assert isinstance(result.elapsed_ms, int)
    assert result.elapsed_ms >= 0


# ---------------------------------------------------------------------------
# CanonGuard
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_canon_guard_unknown_character() -> None:
    """CanonGuard flags CJK names not in the bible."""
    agent = CanonGuard()
    result = await agent.run({
        "chapter_text": "Chapter 1. 李四 arrives at the village.",
        "bible": {"characters": ["张三"]},  # 李四 is unknown
    })
    assert result.ok is False  # violations found
    assert result.output["verdict"] == "revise"
    violations: list[str] = result.output["violations"]
    assert any("李四" in v for v in violations)


@pytest.mark.asyncio
async def test_canon_guard_clean() -> None:
    """CanonGuard returns clean when all characters are known."""
    agent = CanonGuard()
    result = await agent.run({
        "chapter_text": "Chapter 1. 张三 meets 李四 at the gate.",
        "bible": {"characters": ["张三", "李四"]},
    })
    assert result.ok is True
    assert result.output["verdict"] == "clean"
    assert result.output["violations"] == []


# ---------------------------------------------------------------------------
# ParallelProseCritic
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_parallel_prose_critic_scores_format() -> None:
    """ParallelProseCritic returns 3 scores with expected keys and ranges."""
    agent = ParallelProseCritic()
    result = await agent.run({"chapter_text": "Any text. The stubs ignore it."})
    assert result.ok
    scores = result.output["scores"]
    assert set(scores.keys()) == {"prose", "redundancy", "arc"}
    for v in scores.values():
        assert 0.0 <= v <= 1.0


@pytest.mark.asyncio
async def test_parallel_prose_critic_verdict_clean() -> None:
    """ParallelProseCritic returns 'clean' on default stub scores (avg 0.8)."""
    agent = ParallelProseCritic()
    result = await agent.run({"chapter_text": "Stub text."})
    assert result.ok
    # prose=0.8, redundancy=0.7, arc=0.9 => avg=0.8 => >=0.6 => clean
    assert result.output["avg_score"] == 0.8
    assert result.output["verdict"] == "clean"


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

def test_agents_registered_in_registry() -> None:
    """All 3 agents appear in the global agent_registry."""
    expected = {"SlopJudge", "CanonGuard", "ParallelProseCritic"}
    assert expected.issubset(set(agent_registry.keys()))


def test_registered_agents_are_agent_subclasses() -> None:
    """Every registered agent is a subclass of Agent."""
    for name, cls in agent_registry.items():
        assert issubclass(cls, Agent), f"{name} is not a subclass of Agent"


def test_registered_agents_have_agent_id() -> None:
    """Every registered agent has a non-empty agent_id."""
    for name, cls in agent_registry.items():
        assert cls.agent_id, f"{name} has empty agent_id"
        assert cls.agent_id == name  # convention: agent_id matches class name
