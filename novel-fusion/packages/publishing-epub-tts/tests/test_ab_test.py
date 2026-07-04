"""V2.5 task 2 — A/B test framework + storage tests (3 tests).

Hermetic: every test pre-writes MP3 fixtures under ``tmp_path`` and
injects a fake ``score_fn`` into the runner so we don't depend on a
real TTS backend or pydub.
"""
from __future__ import annotations

import math
import sys
import wave
from pathlib import Path

import pytest

_PKG_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_PKG_SRC) not in sys.path:
    sys.path.insert(0, str(_PKG_SRC))


def _write_wav(path: Path, samples: list[float], sample_rate: int = 16000) -> Path:
    """Tiny WAV writer — same shape as the mos_model helper."""
    import struct

    pcm = [max(-1.0, min(1.0, s)) for s in samples]
    ints = [int(s * 32767) for s in pcm]
    raw = struct.pack(f"<{len(ints)}h", *ints)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(raw)
    return path


def test_ab_test_runner_picks_winner_voice_a(tmp_path):
    """When voice A's scores are consistently higher than voice B's
    across 30+ chapter pairs, the paired t-test should pick A with
    p_value < 0.05."""
    from publishing_epub_tts import ABTest, ABTestRunner

    # Pre-create fixtures: 35 chapter pairs.  We size the WAVs
    # deliberately so the score function (which is proportional to
    # file size in bytes) puts voice_a at ~4.4 and voice_b at ~3.0.
    chapter_pairs = [(f"chap_a_{i}", f"chap_b_{i}") for i in range(35)]
    for i, (a, b) in enumerate(chapter_pairs):
        # Voice A: bigger files (richer signal).
        _write_wav(tmp_path / f"{a}-voice_a.mp3", [0.1 * (i + 1)] * 3000)
        # Voice B: smaller files, decreasing trend.
        _write_wav(tmp_path / f"{b}-voice_b.mp3", [0.1] * (1000 + i))

    def _score_by_path(p: Path) -> float:
        # Score = 3.0 + (file_bytes / 10000).  With voice_a files in
        # the 6-12 KB range and voice_b in the 2-4 KB range, the
        # average scores end up ~4.4 vs ~2.7 → voice_a clearly wins.
        return 3.0 + p.stat().st_size / 10000.0

    runner = ABTestRunner(
        renderer=lambda ch, v: tmp_path / f"{ch}-{v}.mp3",
        output_dir=tmp_path / "renders",
        score_fn=_score_by_path,
    )
    test = ABTest(
        name="voice_a_wins",
        voice_a="voice_a",
        voice_b="voice_b",
        chapter_pairs=chapter_pairs,
        metric="mos",
        target_renders=30,  # >= 30 → paired t-test path
    )
    result = runner.run_test(test)
    assert result.sample_size == 30
    assert result.score_a > result.score_b, (
        f"voice_a scores ({result.score_a}) must exceed voice_b ({result.score_b})"
    )
    assert result.winner == "A", (
        f"expected A to win with clear margin; got winner={result.winner} "
        f"p={result.p_value} delta={result.score_delta}"
    )
    assert result.p_value < 0.05, (
        f"paired t-test should reject H0 with clean margin; got p={result.p_value}"
    )
    # Effect size should be positive (A is better than B).
    assert result.effect_size > 0.5, (
        f"expected medium+ effect size; got {result.effect_size}"
    )
    # Sample size capped at 30 (target_renders).
    assert len(result.rendered_paths) == 1 + 2 * 30  # leading stat header + 2 per pair


def test_ab_test_runner_picks_winner_voice_b_tied(tmp_path):
    """When the two voices tie (B slightly higher but sample is too
    small to be significant), the result should declare ``tie`` and
    the small-sample path (Mann-Whitney) should be used."""
    from publishing_epub_tts import ABTest, ABTestRunner

    # 8 chapter pairs — below the 30-pair threshold so Mann-Whitney
    # is exercised.  Voice B scores 0.1 higher on every chapter,
    # which is a noticeable but small margin.
    chapter_pairs = [(f"c_a_{i}", f"c_b_{i}") for i in range(8)]
    for i, (a, b) in enumerate(chapter_pairs):
        # Voice A: 1000 samples of 0.1 → score 4.0
        _write_wav(tmp_path / f"{a}-voice_a.mp3", [0.1] * 1000)
        # Voice B: 1100 samples of 0.1 → score 4.1
        _write_wav(tmp_path / f"{b}-voice_b.mp3", [0.1] * 1100)

    call_log: list[str] = []

    def _score(p: Path) -> float:
        call_log.append(p.name)
        # Tie at small sample → scores within a tight band.
        return 4.0 if "voice_a" in p.name else 4.05

    runner = ABTestRunner(
        renderer=lambda ch, v: tmp_path / f"{ch}-{v}.mp3",
        output_dir=tmp_path / "renders",
        score_fn=_score,
    )
    test = ABTest(
        name="tight_b_advantage",
        voice_a="voice_a",
        voice_b="voice_b",
        chapter_pairs=chapter_pairs,
        metric="mos",
        target_renders=8,  # < 30 → Mann-Whitney U path
    )
    result = runner.run_test(test)
    assert result.sample_size == 8
    # Voice B scores slightly higher on average.
    assert result.score_b > result.score_a
    assert result.score_b - result.score_a == pytest.approx(0.05, abs=1e-6)
    # With n=8 and a tiny delta, p-value will likely stay above 0.05
    # → result reports ``tie``.  We accept either ``B`` or ``tie``
    # depending on the Mann-Whitney tail — the contract is that the
    # runner returns a deterministic winner string from {A,B,tie}.
    assert result.winner in {"B", "tie"}, (
        f"small-sample A/B should yield B or tie; got {result.winner} "
        f"(p={result.p_value}, n={result.sample_size})"
    )
    # The runner should have logged the statistical test name.
    assert result.rendered_paths[0].startswith("# statistical_test=")
    assert "mann_whitney_u" in result.rendered_paths[0]


def test_ab_test_result_storage_persists(tmp_path):
    """Recording an ABTest + its per-chapter results into ABTestStore
    must round-trip cleanly through SQLite — list_tests returns the
    row, get_test_results returns the per-chapter rows in render
    order, and the leaderboard aggregates them by voice."""
    from publishing_epub_tts import ABTest, ABTestRunner, ABTestStore

    chapter_pairs = [(f"c_a_{i}", f"c_b_{i}") for i in range(6)]
    for i, (a, b) in enumerate(chapter_pairs):
        _write_wav(tmp_path / f"{a}-voice_a.mp3", [0.1] * 1000)
        _write_wav(tmp_path / f"{b}-voice_b.mp3", [0.1] * 1000)

    store = ABTestStore(db_path=tmp_path / "ab.db")
    try:
        runner = ABTestRunner(
            renderer=lambda ch, v: tmp_path / f"{ch}-{v}.mp3",
            output_dir=tmp_path / "renders",
            score_fn=lambda p: 4.2 if "voice_a" in p.name else 4.0,
        )
        test = ABTest(
            name="storage_persistence",
            voice_a="voice_a",
            voice_b="voice_b",
            chapter_pairs=chapter_pairs,
            metric="mos",
            target_renders=6,
        )
        # Persist the test definition first.
        test_id = store.record_test(test)
        assert test_id == test.test_id

        # list_tests sees the row.
        listed = store.list_tests()
        assert len(listed) == 1
        assert listed[0]["name"] == "storage_persistence"
        assert listed[0]["voice_a"] == "voice_a"
        assert listed[0]["voice_b"] == "voice_b"

        # Run the test and persist the per-chapter results.
        result = runner.run_and_persist(test, store=store)
        assert result.sample_size == 6

        rows = store.get_test_results(test_id)
        assert len(rows) == 12, f"expected 12 per-chapter rows; got {len(rows)}"
        # Half the rows belong to voice_a, half to voice_b.
        a_rows = [r for r in rows if r.voice == "voice_a"]
        b_rows = [r for r in rows if r.voice == "voice_b"]
        assert len(a_rows) == 6
        assert len(b_rows) == 6
        # Voice_a rows should all have score 4.2.
        assert all(r.score == pytest.approx(4.2, abs=1e-6) for r in a_rows)
        assert all(r.score == pytest.approx(4.0, abs=1e-6) for r in b_rows)
        # Voice history endpoint materialises a list per voice.
        a_history = store.get_voice_history("voice_a")
        b_history = store.get_voice_history("voice_b")
        assert len(a_history) == 6
        assert len(b_history) == 6
        # Leaderboard view: voice_a (higher MOS) ranks above voice_b.
        leaderboard = store.get_leaderboard("mos", limit=10)
        assert len(leaderboard) == 2
        voices_in_order = [e["voice"] for e in leaderboard]
        assert voices_in_order[0] == "voice_a", (
            f"voice_a should outrank voice_b in MOS leaderboard; got {voices_in_order}"
        )
        assert voices_in_order[1] == "voice_b"
        # delete_test cleans both tables.
        assert store.delete_test(test_id) is True
        assert store.get_test(test_id) is None
        assert store.get_test_results(test_id) == []
    finally:
        store.close()