"""Tests for ``workflow_pkg.dsl`` (Phase 1 W3).

Phase 1 W3 ships the DSL as a *placeholder* only — a single
:func:`workflow` factory returning a :class:`WorkflowSpec` handle. Phase 2
(L4 Agent Pool) and Phase 4 (Editor backends) will replace this with the
full ``on()`` / ``then()`` / ``parallel()`` / ``branch()`` / ``loop()``
combinators. These tests lock in the placeholder surface so other modules
can wire against it without churn when the real DSL lands.

Covers:

* ``workflow(name)`` returns a :class:`WorkflowSpec` with the given name
* The default ``initial_state`` is :data:`WorkflowState.DRAFT`
* ``WorkflowSpec`` is frozen (immutable after construction)
* ``WorkflowSpec.add_step()`` returns a *new* spec (no in-place mutation)
* Empty / non-string names are rejected
* The metadata dict is copied, not aliased
"""
from __future__ import annotations

import pytest

from workflow_pkg import WorkflowSpec, workflow
from workflow_pkg.state_machine import WorkflowState


# ---------- workflow() factory ----------------------------------------------

def test_workflow_factory_returns_spec_with_name() -> None:
    """``workflow("chapter-5")`` returns a :class:`WorkflowSpec` bound to that name."""
    spec = workflow("chapter-5")
    assert isinstance(spec, WorkflowSpec)
    assert spec.name == "chapter-5"


def test_workflow_factory_default_initial_state_is_draft() -> None:
    """The default ``initial_state`` is the first state in the 11-state contract."""
    spec = workflow("chapter-5")
    assert spec.initial_state is WorkflowState.DRAFT


def test_workflow_factory_accepts_explicit_initial_state() -> None:
    """``workflow(name, initial_state=X)`` honors the override."""
    spec = workflow("chapter-5", initial_state=WorkflowState.OUTLINE)
    assert spec.initial_state is WorkflowState.OUTLINE


def test_workflow_factory_rejects_empty_name() -> None:
    """Empty string is not a valid workflow name."""
    with pytest.raises(ValueError):
        workflow("")


def test_workflow_factory_rejects_non_string_name() -> None:
    """Non-string names are rejected up front."""
    with pytest.raises(ValueError):
        workflow(42)  # type: ignore[arg-type]


# ---------- WorkflowSpec surface --------------------------------------------

def test_workflow_spec_is_frozen() -> None:
    """``WorkflowSpec`` is a frozen dataclass; mutation must raise."""
    spec = workflow("chapter-5")
    with pytest.raises(Exception):
        # Frozen dataclass forbids setattr
        spec.name = "chapter-6"  # type: ignore[misc]


def test_workflow_spec_add_step_returns_new_spec() -> None:
    """``add_step`` returns a new spec; the original is untouched."""
    spec = workflow("chapter-5")
    spec2 = spec.add_step({"event": "draft.commit"})
    # The new spec has the step...
    assert len(spec2.steps) == 1
    assert spec2.steps[0] == {"event": "draft.commit"}
    # ...and the original does not.
    assert spec.steps == []


def test_workflow_spec_iter_yields_steps() -> None:
    """``WorkflowSpec`` is iterable over its steps (empty in Phase 1 W3)."""
    spec = workflow("chapter-5")
    steps = list(spec)
    assert steps == []


def test_workflow_factory_copies_metadata() -> None:
    """The metadata dict is copied, not aliased, to keep the spec immutable."""
    md = {"owner": "writer_agent"}
    spec = workflow("chapter-5", metadata=md)
    # Mutating the caller's dict must not affect the spec.
    md["owner"] = "tampered"
    assert spec.metadata["owner"] == "writer_agent"


def test_workflow_spec_rejects_empty_name_on_construction() -> None:
    """Bypassing the factory by direct construction still rejects empty names."""
    with pytest.raises(ValueError):
        WorkflowSpec(name="")
