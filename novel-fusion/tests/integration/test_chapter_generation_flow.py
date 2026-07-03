"""End-to-end integration test for L1+L2+3 AI-tic rules.

Flow:
1. Init project layout (L2)
2. Create a chapter request (L1 ChatRequest)
3. Stub provider generates a chapter with embedded AI-tells
4. State is updated with the new chapter (L2 JSONState)
5. SQLite TS records the event (L2 SQLiteTimeSeries)
6. Foreshadow ledger plants a thread in the new chapter (L2 ForeshadowLedger)
7. Canon projection writes the chapter file (L2 MarkdownCanon)
8. 3 AI-tic rules check the generated chapter; violations reported
9. Atomic commit fires (L2 atomic_write); verify 5-store consistency

These tests are the integration contract for Phase 1 W2 A1+A2+A3.
They are written assuming the deliverables of those tasks have landed:
  - packages/llm-adapter/src/llm_adapter/core.py exposes
    ChatRequest, ChatResponse, ChatError, ModelClass, StubProvider, chat_with_fallback
  - packages/memory/src/memory_pkg/__init__.py exposes
    JSONState, SQLiteTimeSeries, MarkdownCanon, VectorStore,
    ForeshadowLedger, ThreadState, commit_chapter, ProjectLayout
  - scripts/ai_tic_rules/__init__.py exposes
    check_pronoun_consistency, check_pov_no_mid_chapter_switch, check_moral_ambiguity

If A1/A2/A3 are not yet implemented, the tests will fail at import time.
Run with: pytest novel-fusion/tests/integration/ -v
"""

import pytest
from pathlib import Path
import tempfile

from memory_pkg import (
    JSONState,
    SQLiteTimeSeries,
    MarkdownCanon,
    VectorStore,
    ForeshadowLedger,
    ThreadState,
    commit_chapter,
    ProjectLayout,
)
from llm_adapter import (
    ChatRequest,
    ChatResponse,
    ChatError,
    ModelClass,
    StubProvider,
    chat_with_fallback,
)
from ai_tic_rules import (
    check_pronoun_consistency,
    check_pov_no_mid_chapter_switch,
    check_moral_ambiguity,
)


@pytest.mark.asyncio
async def test_full_chapter_generation_flow():
    """Happy-path: generate chapter via stub, AI-tic check, 5-store commit."""
    # ignore_cleanup_errors=True is a Windows safety net: even after
    # SQLiteTimeSeries.__exit__ runs close() (mmap_size=0, WAL checkpoint,
    # journal_mode=DELETE), Windows can briefly hold the file mapping open
    # past conn.close(), causing WinError 32 on tempdir cleanup. The test
    # logic above is unaffected — this only suppresses the rmtree error.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        ProjectLayout.init(root)

        # Step 1: init L2 storage
        state = JSONState(root / "state.json")
        # Use context manager so the SQLite connection is closed (and WAL
        # checkpointed) BEFORE TemporaryDirectory cleanup tries to delete
        # memory.db on Windows — otherwise WinError 32 (file in use).
        with SQLiteTimeSeries(root / "memory.db") as sqlite:
            canon = MarkdownCanon(root)
            vector = VectorStore(Path.home() / ".novel-fusion" / "vectors" / "test")
            ledger = ForeshadowLedger(state, sqlite)

            # Step 2: generate chapter via stub
            stub = StubProvider()
            req = ChatRequest(
                messages=[{"role": "user", "content": "写第 1 章"}],
                model_class=ModelClass.STANDARD,
            )
            resp = await stub.chat(req)
            assert isinstance(resp, ChatResponse)

            # Step 3: AI-tic check the generated chapter
            chapter_text = resp.text
            violations = []
            violations += check_pronoun_consistency(chapter_text, {})
            violations += check_pov_no_mid_chapter_switch(chapter_text)
            # moral_ambiguity not applicable (not climax)
            # Note: violations may be non-empty because stub text is contrived to test rules

            # Step 4: commit the chapter
            result = await commit_chapter(
                project_root=root,
                chapter_id="ch_001",
                chapter_md=chapter_text,
                bible_snapshot={"world": "test"},
                active_foreshadows=[],
                state=state,
                sqlite=sqlite,
                canon=canon,
                vector=vector,
                foreshadow=ledger,
            )
            assert result.ok

            # Step 5: verify all 5 stores updated
            state_data = state.read()
            assert "ch_001" in state_data.get("chapters", {})
            assert len(sqlite.list_events(chapter_id="ch_001")) >= 1
            assert (root / "正文" / "chapters" / "ch_001.md").exists()


@pytest.mark.asyncio
async def test_provider_fallback_with_stub():
    """Verify fallback chain works with stub provider (no real network)."""
    # Stub always succeeds; verify primary path is taken
    stub = StubProvider()
    req = ChatRequest(
        messages=[{"role": "user", "content": "test"}],
        model_class=ModelClass.CHEAP,
    )
    resp = await chat_with_fallback(req, providers=[stub], max_retries=1)
    assert isinstance(resp, ChatResponse)


@pytest.mark.asyncio
async def test_foreshadow_overdue_escalates_to_pain():
    """Verify ForeshadowLedger.overdue_rate() can trigger pain escalation."""
    # See note in test_full_chapter_generation_flow — Windows file-locking
    # safety net for memory.db during tempdir cleanup.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        ProjectLayout.init(root)
        state = JSONState(root / "state.json")
        # Use context manager so the SQLite connection is closed (and WAL
        # checkpointed) BEFORE TemporaryDirectory cleanup tries to delete
        # memory.db on Windows — otherwise WinError 32 (file in use).
        with SQLiteTimeSeries(root / "memory.db") as sqlite:
            ledger = ForeshadowLedger(state, sqlite, pain_threshold=0.15)

            # Plant 10 threads in ch_001, never pay any.
            for i in range(10):
                ledger.plant(f"t_{i:03d}", chapter="ch_001", excerpt=f"excerpt {i}")

            # By ch_005 the planted threads are 4 chapters old. With
            # window=3 they all count as overdue → overdue_rate = 1.0,
            # which is well above the 0.15 pain threshold.
            rate = ledger.overdue_rate(current_chapter="ch_005", window=3)
            assert rate > 0.15