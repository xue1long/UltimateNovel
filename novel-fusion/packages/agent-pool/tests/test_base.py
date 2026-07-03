"""Tests for L4 Agent Pool base framework: registry, dispatch, concurrency.

pytest-asyncio required (>=0.23).
"""

import asyncio
import time
import pytest
from agent_pool.base import Agent, AgentResult, agent_registry, register, dispatch


# ---------------------------------------------------------------------------
# Fixtures: minimal test agents
# ---------------------------------------------------------------------------

@register
class EchoAgent(Agent):
    agent_id = "EchoAgent"

    async def run(self, inputs: dict) -> AgentResult:
        await asyncio.sleep(0)
        return AgentResult(agent_id=self.agent_id, ok=True, output=inputs,
                          elapsed_ms=0)


@register
class SlowAgent(Agent):
    agent_id = "SlowAgent"

    async def run(self, inputs: dict) -> AgentResult:
        await asyncio.sleep(0.05)
        return AgentResult(agent_id=self.agent_id, ok=True, output={"done": True},
                          elapsed_ms=50)


@register
class FailingAgent(Agent):
    agent_id = "FailingAgent"

    async def run(self, inputs: dict) -> AgentResult:
        await asyncio.sleep(0)
        raise RuntimeError("simulated agent crash")


class BrokenAgent(Agent):
    """Intentionally missing run() — should be rejected by ABC."""
    agent_id = "BrokenAgent"


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_register_and_dispatch():
    """Dispatch to a registered agent returns its result."""
    result = await dispatch("EchoAgent", {"key": "value"})
    assert result.ok is True
    assert result.output == {"key": "value"}
    assert result.agent_id == "EchoAgent"
    assert result.error is None


@pytest.mark.asyncio
async def test_dispatch_unknown_agent_returns_error():
    """Dispatching to an agent_id not in the registry returns ok=False."""
    result = await dispatch("NonExistentAgent", {})
    assert result.ok is False
    assert result.output is None
    assert "unknown agent" in result.error
    assert result.agent_id == "NonExistentAgent"


def test_agent_result_frozen():
    """AgentResult is a frozen dataclass — mutation raises FrozenInstanceError."""
    r = AgentResult(agent_id="test", ok=True, output="hello", elapsed_ms=10)
    assert r.output == "hello"
    with pytest.raises(Exception):  # FrozenInstanceError or AttributeError
        r.output = "world"  # type: ignore[misc]


def test_agent_abc_enforces_run_method():
    """Instantiating an Agent subclass without run() raises TypeError."""
    with pytest.raises(TypeError):
        BrokenAgent()  # type: ignore[abstract]


@pytest.mark.asyncio
async def test_concurrent_dispatch():
    """Multiple dispatches run concurrently without interference."""
    tasks = [
        dispatch("EchoAgent", {"n": 0}),
        dispatch("EchoAgent", {"n": 100}),
        dispatch("SlowAgent", {}),
        dispatch("FailingAgent", {}),
    ]
    results = await asyncio.gather(*tasks)

    assert len(results) == 4

    # EchoAgent (n=0)
    assert results[0].ok is True
    assert results[0].output == {"n": 0}

    # EchoAgent (n=100)
    assert results[1].ok is True
    assert results[1].output == {"n": 100}

    # SlowAgent
    assert results[2].ok is True
    assert results[2].output == {"done": True}

    # FailingAgent — should catch the exception and return ok=False
    assert results[3].ok is False
    assert "simulated agent crash" in results[3].error


@pytest.mark.asyncio
async def test_agent_result_error_field():
    """AgentResult captures error strings from exceptions."""
    result = await dispatch("FailingAgent", {})
    assert result.ok is False
    assert result.output is None
    assert "simulated agent crash" in result.error


def test_registry_contains_registered_agents():
    """The registry dict holds all @register-decorated classes."""
    assert "EchoAgent" in agent_registry
    assert "SlowAgent" in agent_registry
    assert "FailingAgent" in agent_registry
    assert "BrokenAgent" not in agent_registry  # not decorated


def test_agent_result_default_metadata():
    """AgentResult metadata defaults to empty dict."""
    r = AgentResult(agent_id="x", ok=True, output=None, elapsed_ms=0)
    assert r.metadata == {}
