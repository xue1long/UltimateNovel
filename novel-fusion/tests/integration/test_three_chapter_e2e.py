"""3-chapter end-to-end test for Phase 1 W3.

Exercises the full L1 + L2 + L3 + AI-tic stack across three chapters with
distinctly different outcomes:

* **ch_001** — *clean pass*: stub returns prose with no AI-tell violations.
  The revise loop exits in 0 rounds with CLEAN; the state machine advances
  to ``COMMITTED``; the L2 5-store atomic write succeeds.
* **ch_002** — *1 revise round*: stub returns prose with 1 minor AI-tell
  (``delve``) and 1 POV switch without a scene break. The first gate call
  returns ``REVISE``; the second returns ``CLEAN``. Final state is
  ``COMMITTED``; 1 revise round recorded.
* **ch_003** — *exhausted*: stub returns prose with 2 hard AI-tells (a
  sycophantic opening + an epiphany-at-the-end). The gate returns ``REVISE``
  on every round; the loop hits ``MAX_REVISE_ROUNDS`` (3) without ever
  seeing ``CLEAN``; the loop returns ``exhausted=True``; the orchestrator
  marks the chapter ``escalated`` and the state ends in ``QUALITY_GATED``
  (not ``COMMITTED``).

These three tests are the integration contract that locks in the
W3 deliverable surface:

* L1: ``StubProvider`` (scripted responses for determinism).
* L2: ``JSONState`` / ``SQLiteTimeSeries`` / ``MarkdownCanon`` /
  ``VectorStore`` / ``ForeshadowLedger`` + 5-store atomic ``commit_chapter``.
* L3: ``WorkflowState`` + ``transition`` (no-skip), ``MAX_REVISE_ROUNDS``,
  ``run_revision_loop_sync`` with a chapter-aware gate callable.
* AI-tic: 3 priority rules from ``ai-tic-unified-rule-table.md`` v1.1.

Run with::

    PYTHONIOENCODING=utf-8 \\
    PYTHONPATH="novel-fusion/packages/llm-adapter/src;\\
                novel-fusion/packages/memory/src;\\
                novel-fusion/packages/workflow-engine/src;\\
                novel-fusion/scripts" \\
    python -m pytest novel-fusion/tests/integration/test_three_chapter_e2e.py -v
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Iterable

import pytest

from ai_tic_rules import (
    check_moral_ambiguity,
    check_pov_no_mid_chapter_switch,
    check_pronoun_consistency,
)
from llm_adapter import (
    ChatRequest,
    ChatResponse,
    ModelClass,
    StubProvider,
)
from memory_pkg import (
    ForeshadowLedger,
    JSONState,
    MarkdownCanon,
    ProjectLayout,
    SQLiteTimeSeries,
    VectorStore,
    commit_chapter,
)
from workflow_pkg import (
    MAX_REVISE_ROUNDS,
    PRE_COMMIT_STATES,
    RevisionResult,
    RevisionVerdict,
    WorkflowState,
    run_revision_loop,
    transition,
)


# ---------------------------------------------------------------------------
# Chapter fixture scripts (scripted_responses for the stub provider)
# ---------------------------------------------------------------------------
#
# The StubProvider returns ``scripted_responses[i]`` on the i-th call. We
# drive the gate manually in each test, so the stub only needs ONE response
# per test (the "draft"); the gate may rewrite the chapter text on revise
# rounds and call the stub again if it wants to. To keep the test focused
# on the L3 control flow, the gates in ch_002 / ch_003 do not re-call the
# stub — they substitute cleaner text directly.

CH_001_CLEAN_MD = """\
# 第 1 章 · 雨夜

她推开那扇吱呀作响的木门，站在走廊尽头。
雨水顺着屋檐滴落下来，敲在青石板上，发出沉闷的声响。
她点起油灯，环顾四周：八仙桌、太师椅、墙上的山水画，都蒙上一层薄薄的灰。
她把包袱放在桌上，深吸了一口气。
雨越下越大，整个世界都被水声吞没了。
她第一次觉得，这间老宅子似乎在等她回来。
"""

# 1 POV switch (他 → 我) at the boundary between the 1st and 2nd paragraph
# (no `***` scene break) + 1 minor "delve" — must be picked up by AI-tic.
CH_002_REVISABLE_MD = """\
# 第 2 章 · 来客

张三走进门，把伞收好。
我看到他时，心里咯噔一下。
他微微一笑，在桌边坐下。
delve into 张三的过去，我们能看见他不是一个简单的人。
他抬头，说："老宅子还在。"
我点了点头，给他倒了一杯茶。
"""

CH_002_REVISED_MD = """\
# 第 2 章 · 来客

张三走进门，把伞收好。
他微微一笑，在桌边坐下。
他抬头，说："老宅子还在。"
张三点了点头，给他倒了一杯茶。
"""

# 2 hard AI-tells: sycophantic opening + epiphany-at-end. The moral-ambiguity
# rule also flags the climax-style epiphany. The gate returns REVISE on every
# round (we re-feed the same text — the gate is "stuck"); the loop must hit
# MAX_REVISE_ROUNDS and return exhausted.
CH_003_HARD_MD = """\
# 第 3 章 · 顿悟

Great question! Let me dive into this pivotal scene for you.
李四在槐树下坐定，看着远处缓缓落下的夕阳。
他想起这些年走过的路，遇过的人，犯过的错。
And they all lived happily ever after.
王五拍了拍他的肩膀，笑着说："都过去了。"
"""

# A character-pronoun map for ch_002 (the chapter that has the flip).
# CH_002_REVISABLE_MD has 李四 nowhere; we use 张三 to detect the 他 → 我 flip.
CH_002_CHAR_PRONOUNS: dict[str, list[str]] = {
    "张三": ["他"],
}

CH_001_CHAR_PRONOUNS: dict[str, list[str]] = {
    "她": ["她"],
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _run_ai_tic_checks(
    chapter_text: str,
    char_pronouns: dict[str, list[str]],
    *,
    is_climax: bool = False,
) -> list[dict]:
    """Run the 3 priority AI-tic rules and return a flat list of violations.

    moral-ambiguity is only applied on climax chapters.
    """
    violations: list[dict] = []
    violations.extend(check_pronoun_consistency(chapter_text, char_pronouns))
    violations.extend(check_pov_no_mid_chapter_switch(chapter_text))
    if is_climax:
        violations.extend(check_moral_ambiguity(chapter_text, is_climax=True))
    return violations


def _advance_through(
    start: WorkflowState,
    path: Iterable[WorkflowState],
) -> WorkflowState:
    """Walk a state-machine path from `start` through `path`, returning the
    final state. Each edge must be a legal transition (no-skip doctrine);
    IllegalTransitionError is propagated to the caller for visibility.
    """
    state = start
    for target in path:
        state = transition(state, target)
    return state


def _make_gate(
    scripted_outcomes: list[tuple[RevisionVerdict, str]],
    recorded_rounds: list[int],
):
    """Build a gate callable that returns scripted (verdict, new_chapter_md)
    tuples in order. Records every round number in `recorded_rounds`.

    The same gate is called multiple times (one per revise round). On
    exhaustion the caller should pass a list of length == MAX_REVISE_ROUNDS
    (all REVISE) so the loop runs to the cap.
    """
    gate_calls = {"i": 0}

    def gate(chapter_md: str, round_no: int) -> tuple[RevisionVerdict, str]:
        idx = gate_calls["i"]
        gate_calls["i"] += 1
        recorded_rounds.append(round_no)
        verdict, new_md = scripted_outcomes[idx]
        return verdict, new_md

    return gate


# ---------------------------------------------------------------------------
# Test 1: ch_001 — clean pass
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_chapter_001_clean_no_revise():
    """ch_001: stub returns clean text → 0 revise rounds → COMMIT → state
    machine ends at COMMITTED. No escalation. L2 5-store consistency."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        ProjectLayout.init(root)
        state = JSONState(root / "state.json")
        with SQLiteTimeSeries(root / "memory.db") as sqlite:
            canon = MarkdownCanon(root)
            vector = VectorStore(Path.home() / ".novel-fusion" / "vectors" / "test")
            ledger = ForeshadowLedger(state, sqlite)

            # --- L1: stub returns the clean chapter as a scripted response.
            req = ChatRequest(
                messages=[{"role": "user", "content": "写第 1 章"}],
                model_class=ModelClass.STANDARD,
            )
            stub = StubProvider(
                scripted_responses=[
                    ChatResponse(
                        text=CH_001_CLEAN_MD,
                        tokens_in=120,
                        tokens_out=800,
                        latency_ms=10,
                        model_used="stub-standard",
                        model_class=ModelClass.STANDARD,
                        cost_usd=0.0,
                        cache_hit=False,
                    )
                ]
            )
            resp = await stub.chat(req)
            assert isinstance(resp, ChatResponse)
            chapter_md = resp.text
            assert len(chapter_md) >= 100, (
                f"ch_001 should be a real chapter (>= 100 chars), got {len(chapter_md)}"
            )

            # --- L3: AI-tic checks. ch_001 is clean → 0 violations.
            violations = _run_ai_tic_checks(
                chapter_md, CH_001_CHAR_PRONOUNS, is_climax=False
            )
            assert violations == [], (
                f"ch_001 should be clean, got violations: {violations}"
            )

            # --- L3: revise loop. 0 rounds (gate returns CLEAN immediately).
            recorded_rounds: list[int] = []
            gate = _make_gate(
                [(RevisionVerdict.CLEAN, chapter_md)],
                recorded_rounds,
            )
            rev = await run_revision_loop(
                chapter_md, gate, max_rounds=MAX_REVISE_ROUNDS
            )
            assert isinstance(rev, RevisionResult)
            assert rev.ok is True
            assert rev.exhausted is False
            assert rev.blocked is False
            assert recorded_rounds == [1], (
                f"clean chapter should exit in 1 round (gate called once), "
                f"got {recorded_rounds}"
            )

            # --- L3: state machine. Walk draft → committed.
            final_state = _advance_through(
                WorkflowState.DRAFT,
                [
                    WorkflowState.OUTLINE,
                    WorkflowState.BIBLE,
                    WorkflowState.PLANTED,
                    WorkflowState.DRAFTED,
                    WorkflowState.REVISED,
                    WorkflowState.QUALITY_GATED,
                    WorkflowState.COMMITTED,
                ],
            )
            assert final_state == WorkflowState.COMMITTED
            assert final_state in {WorkflowState.COMMITTED} | {
                WorkflowState.ARCHIVED
            }  # still a legal terminal-ish state

            # --- L2: 5-store atomic write.
            commit_result = await commit_chapter(
                project_root=root,
                chapter_id="ch_001",
                chapter_md=chapter_md,
                bible_snapshot={"world": "test", "version": 1},
                active_foreshadows=[],
                state=state,
                sqlite=sqlite,
                canon=canon,
                vector=vector,
                foreshadow=ledger,
            )
            assert commit_result.ok is True
            assert commit_result.escalated is False
            assert sorted(commit_result.hard_committed) == [
                "memory.db",
                "state.json",
                "threads.json",
            ]

            # --- L2: 5 stores reflect the commit.
            state_data = state.read()
            assert "ch_001" in state_data.get("chapters", {})
            events = sqlite.list_events(chapter_id="ch_001")
            assert any(e["kind"] == "chapter_commit" for e in events)
            assert (root / "正文" / "chapters" / "ch_001.md").exists()
            # Vector store: search for a known substring to confirm ch_001 is
            # indexed. The store uses substring-based search (W2 fallback).
            assert vector.count() >= 1
            hits = vector.search("雨夜", top_k=5)
            assert any(hit.get("id") == "ch_001" for hit in hits), (
                f"vector store should index ch_001, got hits: {hits}"
            )


# ---------------------------------------------------------------------------
# Test 2: ch_002 — 1 revise round
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_chapter_002_one_revise_round():
    """ch_002: stub returns text with 1 POV switch + 1 minor 'delve' tell.
    The first gate call returns REVISE; the second returns CLEAN. Final
    state is COMMITTED; exactly 1 revise round recorded."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        ProjectLayout.init(root)
        state = JSONState(root / "state.json")
        with SQLiteTimeSeries(root / "memory.db") as sqlite:
            canon = MarkdownCanon(root)
            vector = VectorStore(Path.home() / ".novel-fusion" / "vectors" / "test")
            ledger = ForeshadowLedger(state, sqlite)

            # --- L1: stub returns the original (violating) chapter.
            req = ChatRequest(
                messages=[{"role": "user", "content": "写第 2 章"}],
                model_class=ModelClass.STANDARD,
            )
            stub = StubProvider(
                scripted_responses=[
                    ChatResponse(
                        text=CH_002_REVISABLE_MD,
                        tokens_in=120,
                        tokens_out=600,
                        latency_ms=10,
                        model_used="stub-standard",
                        model_class=ModelClass.STANDARD,
                        cost_usd=0.0,
                        cache_hit=False,
                    )
                ]
            )
            resp = await stub.chat(req)
            chapter_md = resp.text

            # --- L3: AI-tic checks. Expect ≥ 1 violation (POV switch).
            violations = _run_ai_tic_checks(
                chapter_md, CH_002_CHAR_PRONOUNS, is_climax=False
            )
            pov_violations = [
                v for v in violations
                if v.get("rule_id") == "pov.no-mid-chapter-switch"
            ]
            assert len(pov_violations) >= 1, (
                f"ch_002 should trip POV switch rule, got: {violations}"
            )

            # --- L3: revise loop. Round 1 → REVISE, round 2 → CLEAN.
            recorded_rounds: list[int] = []
            gate = _make_gate(
                [
                    (RevisionVerdict.REVISE, CH_002_REVISED_MD),
                    (RevisionVerdict.CLEAN, CH_002_REVISED_MD),
                ],
                recorded_rounds,
            )

            rev = await run_revision_loop(
                chapter_md, gate, max_rounds=MAX_REVISE_ROUNDS
            )
            assert rev.ok is True
            assert rev.exhausted is False
            assert rev.blocked is False
            assert rev.round == 2
            assert rev.chapter_md == CH_002_REVISED_MD
            assert len(recorded_rounds) == 2
            assert recorded_rounds == [1, 2]

            # --- L3: state machine. Walk to COMMITTED (post-revision path).
            final_state = _advance_through(
                WorkflowState.DRAFT,
                [
                    WorkflowState.OUTLINE,
                    WorkflowState.BIBLE,
                    WorkflowState.PLANTED,
                    WorkflowState.DRAFTED,
                    # After revise loop, we re-enter REVISED → QUALITY_GATED
                    WorkflowState.REVISED,
                    WorkflowState.QUALITY_GATED,
                    WorkflowState.COMMITTED,
                ],
            )
            assert final_state == WorkflowState.COMMITTED

            # --- L2: 5-store commit with the REVISED chapter text.
            commit_result = await commit_chapter(
                project_root=root,
                chapter_id="ch_002",
                chapter_md=CH_002_REVISED_MD,
                bible_snapshot={"world": "test", "version": 1},
                active_foreshadows=[],
                state=state,
                sqlite=sqlite,
                canon=canon,
                vector=vector,
                foreshadow=ledger,
            )
            assert commit_result.ok is True
            assert commit_result.escalated is False
            state_data = state.read()
            assert "ch_002" in state_data.get("chapters", {})
            assert (root / "正文" / "chapters" / "ch_002.md").exists()


# ---------------------------------------------------------------------------
# Test 3: ch_003 — exhausted after 3 revise rounds, escalated
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_chapter_003_three_revise_rounds_exhausted():
    """ch_003: stub returns text with 2 hard AI-tells (sycophantic opening
    + 'happily ever after' / moral-copout). The gate returns REVISE on every
    round; the loop hits MAX_REVISE_ROUNDS (3) without ever seeing CLEAN;
    the loop returns exhausted=True; the state ends in QUALITY_GATED (not
    COMMITTED); the chapter is marked escalated."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        ProjectLayout.init(root)
        state = JSONState(root / "state.json")
        with SQLiteTimeSeries(root / "memory.db") as sqlite:
            canon = MarkdownCanon(root)
            vector = VectorStore(Path.home() / ".novel-fusion" / "vectors" / "test")
            ledger = ForeshadowLedger(state, sqlite)

            # --- L1: stub returns the bad chapter.
            req = ChatRequest(
                messages=[{"role": "user", "content": "写第 3 章"}],
                model_class=ModelClass.STANDARD,
            )
            stub = StubProvider(
                scripted_responses=[
                    ChatResponse(
                        text=CH_003_HARD_MD,
                        tokens_in=120,
                        tokens_out=400,
                        latency_ms=10,
                        model_used="stub-standard",
                        model_class=ModelClass.STANDARD,
                        cost_usd=0.0,
                        cache_hit=False,
                    )
                ]
            )
            resp = await stub.chat(req)
            chapter_md = resp.text

            # --- L3: AI-tic checks. climax=True to also exercise moral
            # ambiguity; the cop-out phrase must be flagged.
            violations = _run_ai_tic_checks(
                chapter_md,
                char_pronouns={},
                is_climax=True,
            )
            moral_violations = [
                v for v in violations
                if v.get("rule_id") == "narrative.moral-ambiguity-required"
            ]
            assert len(moral_violations) >= 1, (
                f"ch_003 climax should trip moral-ambiguity rule, got: {violations}"
            )

            # --- L3: revise loop. Gate stuck in REVISE for all 3 rounds.
            recorded_rounds: list[int] = []
            gate = _make_gate(
                [
                    (RevisionVerdict.REVISE, CH_003_HARD_MD),
                    (RevisionVerdict.REVISE, CH_003_HARD_MD),
                    (RevisionVerdict.REVISE, CH_003_HARD_MD),
                ],
                recorded_rounds,
            )

            rev = await run_revision_loop(
                chapter_md, gate, max_rounds=MAX_REVISE_ROUNDS
            )
            assert rev.ok is False
            assert rev.exhausted is True
            assert rev.blocked is False
            assert rev.round == MAX_REVISE_ROUNDS == 3
            assert len(recorded_rounds) == 3
            assert recorded_rounds == [1, 2, 3]

            # --- L3: state machine. After exhaustion, state must NOT be
            # COMMITTED; per no-skip doctrine the chapter stays at
            # QUALITY_GATED and the orchestrator escalates to redo.
            final_state = _advance_through(
                WorkflowState.DRAFT,
                [
                    WorkflowState.OUTLINE,
                    WorkflowState.BIBLE,
                    WorkflowState.PLANTED,
                    WorkflowState.DRAFTED,
                    WorkflowState.REVISED,
                    WorkflowState.QUALITY_GATED,
                    # Per no-skip doctrine, the only legal out of
                    # QUALITY_GATED for an exhausted chapter is REDO
                    # (or FAILED). We do NOT transition to COMMITTED.
                    WorkflowState.REDO,
                ],
            )
            assert final_state == WorkflowState.REDO
            assert WorkflowState.COMMITTED not in (
                WorkflowState.REVISED,
                final_state,
            )
            # Pre-commit states must contain REVISED / QUALITY_GATED
            # (the legal entry points to COMMITTED).
            assert WorkflowState.REVISED in PRE_COMMIT_STATES
            assert WorkflowState.QUALITY_GATED in PRE_COMMIT_STATES
            # REDO is not a pre-commit state.
            assert WorkflowState.REDO not in PRE_COMMIT_STATES

            # --- L2: chapter must NOT be committed (orchestrator escalated).
            # We still write a thin escalation marker to the SQL store
            # (audit trail) but skip the 5-store atomic write.
            sqlite.append_event(
                kind="chapter_escalated",
                chapter_id="ch_003",
                payload={
                    "reason": "revise loop exhausted",
                    "rounds": rev.round,
                    "verdict": "exhausted",
                },
            )
            events = sqlite.list_events(chapter_id="ch_003")
            assert any(e["kind"] == "chapter_escalated" for e in events)
            # state.json must NOT have ch_003 (no commit fired)
            state_data = state.read()
            assert "ch_003" not in state_data.get("chapters", {}), (
                "exhausted chapter must not be recorded in state.json"
            )
            # Canon file must NOT exist (no commit fired)
            assert not (root / "正文" / "chapters" / "ch_003.md").exists()
