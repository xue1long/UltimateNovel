"""L3 11-state workflow state machine — Phase 0 framework stub.

Layer 3 of the 8-layer novel-fusion architecture.
See docs/novel-fusion-design.md §2.3 and adr/0002-novel-fusion-phase1-implementation.md §4.

This module is a framework shell. Business logic is NOT implemented.
Phase 1 implementation is pending V1.2 decision-circle vote.

---------------------------------------------------------------------------
Contract surface (Phase 1, Protocol docstring — not yet implemented):

    # 11 states:
    #   draft -> outline -> bible -> planted -> drafted ->
    #   revised -> quality_gated -> committed | redo -> (loop) -> archived
    WorkflowState = Literal[
        "draft", "outline", "bible", "planted", "drafted",
        "revised", "quality_gated", "committed", "redo",
        "archived", "failed",
    ]

    class StateMachine(Protocol):
        async def current(self) -> WorkflowState: ...
        async def transition(self, to: WorkflowState) -> None: ...
        async def can_redo(self) -> bool: ...

    async def commit(chapter_id: str) -> CommitReceipt: ...
    async def redo(chapter_id: str, to: WorkflowState) -> RedoReceipt: ...
    async def persist(state: WorkflowState, payload: dict) -> None: ...
    async def retry(fn: Callable, *, attempts: int = 3) -> Any: ...

---------------------------------------------------------------------------
"""
__version__ = "0.1.0-frame"

raise NotImplementedError(
    "L3 Workflow Engine state machine is a Phase 0 framework stub. "
    "See adr/0002-novel-fusion-phase1-implementation.md §4 for the Phase 1 design."
)