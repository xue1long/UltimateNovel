"""Bounded revision loop (Phase 1 W3 implementation).

This module ships the 3-round revise hard cap (MAX_REVISE_ROUNDS) and the
async/sync pair :func:`run_revision_loop` / :func:`run_revision_loop_sync`.
Phase 1 W3 implements the *control flow* only; the actual writer /
reviewer / reviser calls are dispatched by the Phase 2 L4 agent pool.

The cap is intentionally a module-level constant so the checkers can
grep for it. The parent-repo ``circuit_breaker.max_consecutive_failures``
threshold (default 3) is the canonical source for the value; we hard
default to 3.

API contract (locked by ``tests/test_retry.py``):

* ``MAX_REVISE_ROUNDS == 3``
* :class:`RevisionVerdict` enum with members ``CLEAN`` / ``REVISE`` / ``BLOCK``.
* :class:`RevisionResult` dataclass with fields ``ok`` / ``exhausted`` /
  ``blocked`` / ``chapter_md`` / ``round``.
* ``run_revision_loop(chapter_md, gate, *, max_rounds=None)`` — async.
  ``gate(chapter_md, round)`` may be sync or async; returns a
  ``(RevisionVerdict, chapter_md)`` tuple.
* ``run_revision_loop_sync(...)`` — sync wrapper using ``asyncio.run``.
* ``max_rounds`` is clamped to ``MAX_REVISE_ROUNDS`` (any larger value is
  silently clamped, so passing ``99`` still hits the cap).
* ``max_rounds=0`` raises ``ValueError`` (programming error).
* Non-tuple returns from the gate raise ``TypeError``.
* ``BLOCK`` exits the loop immediately (no more rounds).
* All-rounds-exhausted returns ``ok=False, exhausted=True``.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Awaitable, Callable, Optional, Tuple, Union

from .state_machine import WorkflowState

__version__ = "0.3.0"


# Hard cap on revision rounds before we degrade to human_review_packet.
# Source: parent-repo rules.json circuit_breaker.max_consecutive_failures.
MAX_REVISE_ROUNDS: int = 3


class RevisionVerdict(str, Enum):
    """Verdict returned by the review gate on each round."""

    CLEAN = "clean"
    REVISE = "revise"
    BLOCK = "block"


@dataclass
class RevisionResult:
    """Outcome of a revision loop run.

    Attributes:
        ok: True iff a CLEAN verdict was reached within the cap.
        exhausted: True iff the cap was hit without ever reaching CLEAN.
        blocked: True iff a BLOCK verdict was returned (immediate exit).
        chapter_md: The final chapter content (post-revision on REVISE;
            the original on CLEAN; the BLOCK-marker on BLOCK).
        round: The 1-based round number at which the loop exited.
    """

    ok: bool
    exhausted: bool
    blocked: bool
    chapter_md: str
    round: int
    history: list = field(default_factory=list)


# A gate is any callable (sync or async) mapping (chapter_md, round) ->
# (RevisionVerdict, chapter_md). We type-hint as a Union for readability.
GateReturn = Tuple[RevisionVerdict, str]
Gate = Callable[[str, int], Union[GateReturn, Awaitable[GateReturn]]]


def _is_awaitable(value: Any) -> bool:
    """Return True if value is awaitable (coroutine / future)."""
    return asyncio.iscoroutine(value) or asyncio.isfuture(value)


async def _call_gate(gate: Gate, chapter_md: str, round_no: int) -> GateReturn:
    """Call the gate (sync or async) and validate its return shape."""
    raw = gate(chapter_md, round_no)
    if _is_awaitable(raw):
        raw = await raw
    if not isinstance(raw, tuple) or len(raw) != 2:
        raise TypeError(
            f"gate() must return a (RevisionVerdict, chapter_md) tuple; "
            f"got {type(raw).__name__}"
        )
    verdict, new_md = raw
    if not isinstance(verdict, RevisionVerdict):
        raise TypeError(
            f"gate() verdict must be a RevisionVerdict; got {type(verdict).__name__}"
        )
    if not isinstance(new_md, str):
        raise TypeError(
            f"gate() chapter_md must be a str; got {type(new_md).__name__}"
        )
    return verdict, new_md


def _clamp_max_rounds(value: Optional[int]) -> int:
    """Clamp the requested max_rounds to the hard cap.

    * None        -> MAX_REVISE_ROUNDS
    * value <= 0  -> ValueError (programming error)
    * value > cap -> cap (hard cap is non-negotiable)
    * otherwise   -> value (allowing tests to lower the cap below 3)
    """
    if value is None:
        return MAX_REVISE_ROUNDS
    if value <= 0:
        raise ValueError(f"max_rounds must be > 0; got {value}")
    return min(value, MAX_REVISE_ROUNDS)


async def run_revision_loop(
    chapter_md: str,
    gate: Gate,
    *,
    max_rounds: Optional[int] = None,
) -> RevisionResult:
    """Async revision loop with bounded cap.

    Args:
        chapter_md: The chapter content to start from.
        gate: A callable (sync or async) ``(chapter_md, round) -> (verdict, new_md)``.
        max_rounds: Cap override. ``None`` -> ``MAX_REVISE_ROUNDS``. Values
            above the cap are clamped. Zero or negative raise ``ValueError``.

    Returns:
        :class:`RevisionResult` describing the outcome.
    """
    cap = _clamp_max_rounds(max_rounds)
    history: list = []
    current_md = chapter_md

    for round_no in range(1, cap + 1):
        verdict, new_md = await _call_gate(gate, current_md, round_no)
        current_md = new_md
        history.append({"round": round_no, "verdict": verdict.value})

        if verdict == RevisionVerdict.CLEAN:
            return RevisionResult(
                ok=True,
                exhausted=False,
                blocked=False,
                chapter_md=current_md,
                round=round_no,
                history=history,
            )
        if verdict == RevisionVerdict.BLOCK:
            return RevisionResult(
                ok=False,
                exhausted=False,
                blocked=True,
                chapter_md=current_md,
                round=round_no,
                history=history,
            )
        # REVISE -> loop continues with the revised chapter_md

    return RevisionResult(
        ok=False,
        exhausted=True,
        blocked=False,
        chapter_md=current_md,
        round=cap,
        history=history,
    )


def run_revision_loop_sync(
    chapter_md: str,
    gate: Gate,
    *,
    max_rounds: Optional[int] = None,
) -> RevisionResult:
    """Sync wrapper around :func:`run_revision_loop`.

    Drives the async implementation via :func:`asyncio.run`. Convenience
    for callers that don't want to manage an event loop themselves
    (the dominant case in tests and CLI entry points).
    """
    return asyncio.run(
        run_revision_loop(chapter_md, gate, max_rounds=max_rounds)
    )


__all__ = [
    "MAX_REVISE_ROUNDS",
    "RevisionVerdict",
    "RevisionResult",
    "run_revision_loop",
    "run_revision_loop_sync",
]
