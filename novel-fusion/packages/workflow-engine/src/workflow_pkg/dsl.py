"""L3 Workflow Engine: Python-ish DSL placeholder for Phase 2/4.

Phase 1 W3 ships a *stub* API only. Phase 2 (L4 Agent Pool) and Phase 4
(Editor backends) will add the full ``on()`` / ``then()`` / ``parallel()`` /
``branch()`` / ``loop()`` combinators. Until then, this module provides a
single entry point — :func:`workflow` — that returns a :class:`WorkflowSpec`
holding the workflow name. The spec is intentionally minimal: it gives
downstream code a stable target to import against (so other modules can
type-annotate ``WorkflowSpec``), and it exercises the import / class /
dataclass surface that the real Phase 2 DSL will build on.

Example Phase 2 syntax (deferred — do not implement in Phase 1)::

    workflow("chapter-5"):
        on(event.draft.commit):
            parallel(
                call(reviewer.critique),
                call(ai_tic.check),
            ) -> if all(clean): then(memory.commit)

Why a placeholder and not the real DSL
-------------------------------------
The full DSL touches three Phase 2 deliverables that do not yet exist:

1. L4 Agent Pool registry (ADR-0003 §4.1 W5)
2. L5 Quality Gate verdict pipeline (ADR-0003 §4.3 W7-W8)
3. Observability event bus (ADR-0003 §5.3 W11)

Without those three, the DSL would have nothing meaningful to wire to.
Shipping a stub now keeps the public surface stable so Phase 1 modules
(L1/L2/L3 + checker) can be wired against ``workflow_pkg.workflow`` without
needing to be rewritten when the real DSL lands.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterator, List, Optional

from .state_machine import WorkflowState

__version__ = "0.3.0"


@dataclass(frozen=True)
class WorkflowSpec:
    """A named workflow definition.

    In Phase 1 W3 this holds just the name. Phase 2 will add an ordered
    list of step definitions; Phase 4 will add editor backend bindings.
    Treat it as an opaque handle for now.

    Attributes
    ----------
    name:
        The workflow identifier (e.g. ``"chapter-5"``). Must be a non-empty
        string; the dataclass does not validate this — the :func:`workflow`
        factory does.
    initial_state:
        The :class:`WorkflowState` at which this workflow starts. Defaults
        to ``WorkflowState.DRAFT`` (the first state in the 11-state
        contract; matches ``LEGAL_TRANSITIONS``).
    steps:
        Empty list in Phase 1 W3. Phase 2 will populate it with step
        records (event triggers, agent calls, branch conditions).
    metadata:
        Free-form key/value bag for tooling (the orchestrator in Phase 2
        will read ``metadata["owner"]`` / ``metadata["cost_tier"]`` / etc.).
    """

    name: str
    initial_state: WorkflowState = WorkflowState.DRAFT
    steps: List[Any] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # ``frozen=True`` + validation: dataclass forbids normal ``__setattr__``,
        # so we re-set via ``object.__setattr__`` if we ever want to mutate
        # post-init (we don't, but the pattern is documented for Phase 2).
        if not self.name or not isinstance(self.name, str):
            # Use object.__setattr__ to bypass the frozen check when raising —
            # we are about to raise, not mutate, but the test pattern for
            # frozen dataclasses is to raise before any mutation.
            raise ValueError(
                f"WorkflowSpec.name 必须是非空字符串; got {self.name!r}"
            )

    def add_step(self, step: Any) -> "WorkflowSpec":
        """Return a new :class:`WorkflowSpec` with ``step`` appended.

        Returns a new instance rather than mutating in place, to preserve
        the ``frozen=True`` invariant. The caller rebinds, e.g.::

            spec = spec.add_step(my_step)
        """
        return WorkflowSpec(
            name=self.name,
            initial_state=self.initial_state,
            steps=[*self.steps, step],
            metadata=dict(self.metadata),
        )

    def __iter__(self) -> Iterator[Any]:
        """Iterate over the steps. Empty in Phase 1 W3."""
        return iter(self.steps)


def workflow(
    name: str,
    *,
    initial_state: WorkflowState = WorkflowState.DRAFT,
    metadata: Optional[dict[str, Any]] = None,
) -> WorkflowSpec:
    """DSL entry point — return a :class:`WorkflowSpec` bound to ``name``.

    The trailing-colon form shown in the Phase 2 example
    (``workflow("chapter-5"): ...``) is *not* supported in Phase 1 W3 —
    Python syntax cannot suspend a function for indented body. Phase 2
    will replace this with a ``@workflow`` decorator + ``with`` block
    pattern (or a fluent builder); for now, callers chain via
    :meth:`WorkflowSpec.add_step`.

    Parameters
    ----------
    name:
        Workflow identifier.
    initial_state:
        Where the workflow starts. Defaults to ``DRAFT`` (first state in
        the 11-state contract).
    metadata:
        Optional free-form dict copied into the spec.

    Returns
    -------
    WorkflowSpec
        A frozen handle the caller can pass to the Phase 2 orchestrator.
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"workflow(name) 的 name 必须是非空字符串; got {name!r}")
    return WorkflowSpec(
        name=name,
        initial_state=initial_state,
        steps=[],
        metadata=dict(metadata) if metadata else {},
    )


__all__ = [
    "WorkflowSpec",
    "workflow",
]
