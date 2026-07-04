"""V2.5 task 2 — voice leaderboard + A/B test route tests (3 tests).

Hermetic: every test isolates the ABTestStore singleton via the
``isolated_ab_store`` fixture so the global ``~/.novel-fusion/ab_tests.db``
is never touched.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

# Match the publishing-epub-tts test conftest behaviour — add the
# sibling package src/ dirs to sys.path BEFORE importing anything
# from ``web_monolith`` or ``publishing_epub_tts``.
_PKG_ROOT = Path(__file__).resolve().parents[2]
for src_dir in sorted(_PKG_ROOT.glob("*/src")):
    spath = str(src_dir)
    if spath not in sys.path:
        sys.path.insert(0, spath)


@pytest.fixture
def isolated_ab_store(tmp_path, monkeypatch):
    """Patch the ABTestStore singleton + env var to a tmp_path DB."""
    from web_monolith.routes import voice_leaderboard as lb_mod

    monkeypatch.setattr(lb_mod, "_AB_STORE_SINGLETON", None)
    monkeypatch.setattr(lb_mod, "_AB_STORE_PATH", None)
    db_path = tmp_path / "ab.db"
    monkeypatch.setenv("NOVEL_FUSION_AB_DB", str(db_path))
    from publishing_epub_tts.quality.storage import ABTestStore

    store = ABTestStore(db_path=db_path)
    monkeypatch.setattr(lb_mod, "_AB_STORE_SINGLETON", store)
    monkeypatch.setattr(lb_mod, "_AB_STORE_PATH", db_path)
    yield store, db_path


# ---------------------------------------------------------------------------
# Leaderboard endpoint
# ---------------------------------------------------------------------------


def test_leaderboard_returns_top_20_by_mos(isolated_ab_store):
    """GET /voice-library/leaderboard?metric=mos returns the top 20
    voices ranked by mean MOS (high → best)."""
    from publishing_epub_tts import ABTest, ABTestStore

    store, _ = isolated_ab_store
    _app, client = _make_app_with_store(store)

    # Seed two A/B tests so each voice has a recorded score.
    test_a = ABTest(
        name="alice-vs-bob",
        voice_a="alice",
        voice_b="bob",
        chapter_pairs=[(f"c_a_{i}", f"c_b_{i}") for i in range(3)],
        metric="mos",
        target_renders=3,
    )
    test_b = ABTest(
        name="carol-vs-bob",
        voice_a="carol",
        voice_b="bob",
        chapter_pairs=[(f"c_c_{i}", f"c_b_{i}") for i in range(3)],
        metric="mos",
        target_renders=3,
    )
    test_a_id = store.record_test(test_a)
    test_b_id = store.record_test(test_b)

    # Voice scores: alice=4.5, carol=4.3, bob=3.8 (consistent ranking).
    for ch in [f"c_a_{i}" for i in range(3)]:
        store.record_result(
            test_id=test_a_id,
            chapter_id=ch,
            voice="alice",
            score=4.5,
            mp3_path=f"/tmp/{ch}-alice.mp3",
        )
    for ch in [f"c_b_{i}" for i in range(3)]:
        store.record_result(
            test_id=test_a_id,
            chapter_id=ch,
            voice="bob",
            score=3.8,
            mp3_path=f"/tmp/{ch}-bob.mp3",
        )
    for ch in [f"c_c_{i}" for i in range(3)]:
        store.record_result(
            test_id=test_b_id,
            chapter_id=ch,
            voice="carol",
            score=4.3,
            mp3_path=f"/tmp/{ch}-carol.mp3",
        )
    for ch in [f"c_b_{i}" for i in range(3)]:
        store.record_result(
            test_id=test_b_id,
            chapter_id=ch,
            voice="bob",
            score=3.8,
            mp3_path=f"/tmp/{ch}-bob.mp3",
        )

    resp = client.get("/voice-library/leaderboard", params={"metric": "mos", "limit": 20})
    assert resp.status_code == 200, f"leaderboard failed: {resp.text}"
    body = resp.json()
    assert body["metric"] == "mos"
    voices_in_order = [e["voice"] for e in body["entries"]]
    # Highest MOS first.
    assert voices_in_order == ["alice", "carol", "bob"], (
        f"leaderboard ordering wrong; got {voices_in_order}"
    )
    # Top-20 limit honoured.
    assert len(body["entries"]) <= 20


def test_voice_history_returns_per_voice_scores(isolated_ab_store):
    """GET /voice-library/leaderboard/{voice_id}/history returns the
    historical scores for the voice in newest-first order."""
    from publishing_epub_tts import ABTest, ABTestStore

    store, _ = isolated_ab_store
    _app, client = _make_app_with_store(store)

    test = ABTest(
        name="dave-history",
        voice_a="dave",
        voice_b="eve",
        chapter_pairs=[(f"c_d_{i}", f"c_e_{i}") for i in range(3)],
        metric="mos",
        target_renders=3,
    )
    test_id = store.record_test(test)
    for i, ch in enumerate([f"c_d_{i}" for i in range(3)]):
        store.record_result(
            test_id=test_id,
            chapter_id=ch,
            voice="dave",
            score=4.0 + 0.1 * i,
            mp3_path=f"/tmp/{ch}-dave.mp3",
            rendered_at=f"2026-07-0{i + 1}T00:00:00+00:00",
        )

    resp = client.get("/voice-library/leaderboard/dave/history", params={"limit": 50})
    assert resp.status_code == 200, f"history failed: {resp.text}"
    body = resp.json()
    assert body["voice"] == "dave"
    history = body["history"]
    assert len(history) == 3
    # Newest first: scores [4.0, 4.1, 4.2] → reverse → [4.2, 4.1, 4.0].
    scores = [h["score"] for h in history]
    assert scores == [4.2, 4.1, 4.0], f"expected newest-first; got {scores}"


# ---------------------------------------------------------------------------
# A/B test endpoints
# ---------------------------------------------------------------------------


def test_create_and_run_ab_test_returns_winner(isolated_ab_store):
    """POST /voice-library/ab-tests creates a test, POST /run returns
    a winner + p-value, GET /result replays it consistently."""
    from publishing_epub_tts import ABTestStore

    store, _ = isolated_ab_store
    _app, client = _make_app_with_store(store)

    # Pre-populate MP3 fixtures so the no-op renderer resolves them.
    tmp_path = Path(store.db_path).parent
    chapter_pairs = [(f"c_a_{i}", f"c_b_{i}") for i in range(5)]
    import wave, struct

    for ch, _ in chapter_pairs:
        p = tmp_path / f"{ch}-voice_a.mp3"
        p.write_bytes(b"\x00" * 2000)
    for _, ch in chapter_pairs:
        p = tmp_path / f"{ch}-voice_b.mp3"
        p.write_bytes(b"\x00" * 1000)

    # Create the test.
    payload = {
        "name": "route_create_and_run",
        "voice_a": "voice_a",
        "voice_b": "voice_b",
        "chapter_pairs": [list(p) for p in chapter_pairs],
        "metric": "mos",
        "target_renders": 5,
    }
    create_resp = client.post("/voice-library/ab-tests", json=payload)
    assert create_resp.status_code == 201, f"create failed: {create_resp.text}"
    test_id = create_resp.json()["test_id"]
    assert test_id

    # Run the test — the no-op renderer stub will look for files at
    # the default cwd path, not the tmp_path.  Patch the runner
    # before calling /run to make the test hermetic.
    import publishing_epub_tts
    from web_monolith.routes import voice_leaderboard as lb_mod

    # Save the original renderer constructor to restore after.
    original_runner = publishing_epub_tts.ABTestRunner

    class _PatchedRunner:
        def __init__(self, *args, **kwargs):  # noqa: D401
            self._inner = original_runner(
                renderer=lambda ch, v: tmp_path / f"{ch}-{v}.mp3",
                output_dir=tmp_path / "renders",
                score_fn=lambda p: 4.5 if "voice_a" in p.name else 3.5,
                *args,
                **kwargs,
            )

        def run_test(self, test):
            return self._inner.run_test(test)

        def run_and_persist(self, test, store=None):
            return self._inner.run_and_persist(test, store=store)

    publishing_epub_tts.ABTestRunner = _PatchedRunner  # type: ignore
    try:
        run_resp = client.post(f"/voice-library/ab-tests/{test_id}/run")
    finally:
        publishing_epub_tts.ABTestRunner = original_runner  # type: ignore

    assert run_resp.status_code == 200, f"run failed: {run_resp.text}"
    result_body = run_resp.json()
    assert result_body["test_id"] == test_id
    assert result_body["metric"] == "mos"
    assert result_body["winner"] in {"A", "B", "tie"}
    assert result_body["sample_size"] == 5
    assert result_body["score_a"] > result_body["score_b"]
    assert result_body["score_delta"] > 0
    assert 0.0 <= result_body["p_value"] <= 1.0

    # Re-fetch the result.
    get_resp = client.get(f"/voice-library/ab-tests/{test_id}/result")
    assert get_resp.status_code == 200, f"get result failed: {get_resp.text}"
    fetched = get_resp.json()
    assert fetched["test_id"] == test_id
    assert fetched["winner"] in {"A", "B", "tie"}
    # The replay uses the recorded per-chapter rows → score_a / score_b
    # should match the run response (within rounding).
    assert fetched["score_a"] == pytest.approx(result_body["score_a"], abs=1e-6)
    assert fetched["score_b"] == pytest.approx(result_body["score_b"], abs=1e-6)


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


def _make_app_with_store(store):
    """Build a fresh FastAPI app + test client, wire the patched store
    into the dep so route handlers see it."""
    from fastapi.testclient import TestClient

    from web_monolith.main import create_app
    from web_monolith.routes import voice_leaderboard as lb_mod

    app = create_app()
    # Force the dep to return our store.
    app.dependency_overrides[lb_mod.get_ab_store] = lambda: store
    # Also pin the route's module-level cache so any reference to the
    # bare singleton resolves to our instance.
    lb_mod._AB_STORE_SINGLETON = store  # noqa: SLF001 — test helper
    return app, TestClient(app)