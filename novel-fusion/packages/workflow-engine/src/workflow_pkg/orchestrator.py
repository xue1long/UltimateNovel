"""L4 agent pool scheduler interface (Phase 1 W3 stub).

Phase 1 W3 ships the *interface* only. The actual L4 agent invocation
(Writing / Reviewing / Revising / etc.) is implemented in Phase 2 W5-W6
(per ADR-0003 §4.1); this module's job in Phase 1 is to:

  1. Define the structured intent dataclass :class:`AgentIntent`.
  2. Emit that intent to the L3 state machine via :func:`emit_intent`,
     so downstream observers (the orchestrator, audit log, observability
     artifacts in Phase 3 W11) can record what *would* have been sent to
     L4 if it existed.
  3. Validate the (state, next_state, intent) triple against the legal
     transition table so a malformed intent fails fast.

The intent payload is intentionally a plain dict (``inputs`` /
``expected_output``) so Phase 2 can extend it without touching L3.

Stdlib only — no I/O, no async, no LLM calls. The emission is in-process.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Optional

from .state_machine import WorkflowState, transition

__version__ = "1.0.0"


# Type alias for the expected_output literal — kept narrow on purpose.
ExpectedOutput = Literal["chapter_md", "review_verdict", "revision_md", "outline_md", "bible_md"]

# In-process event sink. Phase 2 will replace this with a real bus / queue;
# Phase 1 just appends to a module-level list so tests can introspect it.
_intent_log: list[dict] = []


def _reset_intent_log() -> None:
    """Clear the in-process intent log. Test helper."""
    _intent_log.clear()


def get_intent_log() -> list[dict]:
    """Return a copy of the current in-process intent log."""
    return list(_intent_log)


@dataclass
class AgentIntent:
    """Structured intent to an L4 agent.

    Attributes:
        agent_id: Logical name of the L4 agent (e.g. "Writer",
            "Reviewer", "Reviser", "Architect", "Planner").
        inputs: Payload dict to pass to the agent.
        expected_output: One of the canonical output kinds.
        round: 1-based revision round (1 for first attempt; >1 for revise).
        metadata: Free-form key/value bag for observability / routing.
    """

    agent_id: str
    inputs: dict = field(default_factory=dict)
    expected_output: str = "chapter_md"
    round: int = 1
    metadata: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.agent_id, str) or not self.agent_id.strip():
            raise ValueError(
                f"AgentIntent.agent_id must be a non-empty string; "
                f"got {self.agent_id!r}"
            )
        allowed = {"chapter_md", "review_verdict", "revision_md", "outline_md", "bible_md"}
        if self.expected_output not in allowed:
            raise ValueError(
                f"AgentIntent.expected_output must be one of {sorted(allowed)}; "
                f"got {self.expected_output!r}"
            )
        if not isinstance(self.round, int) or self.round < 1:
            raise ValueError(
                f"AgentIntent.round must be a positive int; got {self.round!r}"
            )


def emit_intent(
    state: WorkflowState,
    next_state: WorkflowState,
    intent: AgentIntent,
    *,
    task_id: Optional[str] = None,
) -> dict:
    """Emit an AgentIntent to the L3 in-process sink.

    Phase 1 W3: this does NOT actually call any L4 agent. It validates the
    transition, appends a structured event to the in-process log, and
    returns the event dict so callers can route it further.

    Args:
        state: The WorkflowState we're leaving from.
        next_state: The WorkflowState we're transitioning to.
        intent: The AgentIntent payload.
        task_id: Optional orchestrator task id to thread into the event.

    Returns:
        The emitted event dict (also appended to the module-level log).

    Raises:
        ValueError: if ``intent`` is not an AgentIntent, or if ``state ->
            next_state`` is not a legal edge in the state machine.
    """
    if not isinstance(intent, AgentIntent):
        raise ValueError(
            f"intent must be an AgentIntent; got {type(intent).__name__}"
        )
    # Validate the edge against the no-skip doctrine. Raises on illegal.
    transition(state, next_state)

    event = {
        "kind": "agent_intent",
        "from_state": state.value,
        "to_state": next_state.value,
        "agent_id": intent.agent_id,
        "inputs": dict(intent.inputs),
        "expected_output": intent.expected_output,
        "round": intent.round,
        "metadata": dict(intent.metadata),
    }
    if task_id is not None:
        event["task_id"] = task_id

    _intent_log.append(event)
    return event


def emit_intent_safe(
    state: WorkflowState,
    next_state: WorkflowState,
    intent: AgentIntent,
    *,
    task_id: Optional[str] = None,
) -> tuple[bool, Optional[dict], Optional[str]]:
    """Best-effort variant of :func:`emit_intent`.

    Returns (ok, event, error_message). Useful for the orchestrator's
    fan-out where one bad intent must not crash the loop.
    """
    try:
        event = emit_intent(state, next_state, intent, task_id=task_id)
        return True, event, None
    except (ValueError, TypeError) as exc:
        return False, None, f"{type(exc).__name__}: {exc}"


__all__ = [
    "AgentIntent",
    "emit_intent",
    "emit_intent_safe",
    "get_intent_log",
    "_reset_intent_log",
]