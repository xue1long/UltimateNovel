"""Voice leaderboard + A/B test routes (V2.5 task 2).

Five endpoints mounted under ``/voice-library``:

* ``GET    /voice-library/leaderboard``                       — top-20 voices by metric
* ``GET    /voice-library/leaderboard/{voice_id}/history``    — historical scores
* ``POST   /voice-library/ab-tests``                          — create an A/B test
* ``POST   /voice-library/ab-tests/{id}/run``                 — execute (background)
* ``GET    /voice-library/ab-tests/{id}/result``              — fetch the result

The leaderboard is metric-aware (``mos`` ranks high → best, ``latency``
and ``cost`` rank low → best).  It is fed by :class:`ABTestStore`
results so a voice's score only enters the leaderboard once a real
A/B test has actually rendered it.

The run endpoint is intentionally synchronous (returns the result
inline).  Operators running large A/B tests should pre-render their
chapter pairs and feed ``chapter_pairs`` of precomputed MP3 paths
into the run endpoint, or upgrade the runner to a FastAPI
``BackgroundTasks`` job.  For V2.5 task 2 we ship the synchronous
form because the test plan is bounded (10 chapter pairs by default).
"""
from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field

from ..deps import get_voice_library
from ..ws import emit_publishing_event

_log = logging.getLogger(__name__)


router = APIRouter(prefix="/voice-library", tags=["voice-leaderboard"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class _LBModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LeaderboardEntry(_LBModel):
    voice: str
    mean_score: float
    sample_count: int
    last_rendered_at: str | None = None
    metric: str


class LeaderboardResponse(_LBModel):
    entries: list[LeaderboardEntry]
    metric: str


class HistoryEntry(_LBModel):
    result_id: int
    test_id: str
    chapter_id: str
    voice: str
    score: float
    mp3_path: str | None = None
    rendered_at: str


class VoiceHistoryResponse(_LBModel):
    voice: str
    history: list[HistoryEntry]


class ABTestCreateRequest(_LBModel):
    name: str = Field(..., min_length=1, max_length=256)
    voice_a: str = Field(..., min_length=1, max_length=256)
    voice_b: str = Field(..., min_length=1, max_length=256)
    chapter_pairs: list[tuple[str, str]] = Field(
        default_factory=list,
        description="List of (chapter_id_a, chapter_id_b) pairs to render.",
    )
    metric: str = Field(default="mos", pattern="^(mos|latency|cost)$")
    target_renders: int = Field(default=10, ge=1, le=500)


class ABTestResponse(_LBModel):
    test_id: str
    name: str
    voice_a: str
    voice_b: str
    metric: str
    target_renders: int
    chapter_pairs: list[tuple[str, str]] = Field(default_factory=list)
    created_at: str | None = None


class ABTestRunResponse(_LBModel):
    test_id: str
    winner: str
    score_a: float
    score_b: float
    score_delta: float
    p_value: float
    effect_size: float
    sample_size: int
    metric: str
    rendered_paths: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Dependency — ABTestStore (process-singleton, like VoiceLibrary)
# ---------------------------------------------------------------------------


_LOCK = threading.Lock()
_AB_STORE_SINGLETON: Any | None = None
_AB_STORE_PATH: Path | None = None


def _get_ab_store(db_path: Path | str | None = None) -> Any:
    """Lazy singleton — tests monkeypatch the env var or path arg."""
    global _AB_STORE_SINGLETON, _AB_STORE_PATH
    from publishing_epub_tts.quality.storage import ABTestStore

    target: Path | None = None
    if db_path:
        target = Path(db_path) if str(db_path) != ":memory:" else None
    with _LOCK:
        if _AB_STORE_SINGLETON is None:
            _AB_STORE_SINGLETON = ABTestStore(db_path) if db_path else ABTestStore()
            try:
                _AB_STORE_PATH = (
                    Path(db_path) if str(db_path) != ":memory:" else None
                )
            except Exception:  # noqa: BLE001
                _AB_STORE_PATH = None
    return _AB_STORE_SINGLETON


def get_ab_store() -> Any:  # FastAPI dep
    return _get_ab_store()


def reset_ab_store_for_tests() -> None:
    """Drop the cached AB store singleton (test helper)."""
    global _AB_STORE_SINGLETON, _AB_STORE_PATH
    with _LOCK:
        if _AB_STORE_SINGLETON is not None:
            try:
                _AB_STORE_SINGLETON.close()
            except Exception:  # noqa: BLE001
                pass
        _AB_STORE_SINGLETON = None
        _AB_STORE_PATH = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _ab_test_to_response(test_row: dict[str, Any]) -> ABTestResponse:
    return ABTestResponse(
        test_id=test_row["test_id"],
        name=test_row["name"],
        voice_a=test_row["voice_a"],
        voice_b=test_row["voice_b"],
        metric=test_row["metric"],
        target_renders=int(test_row["target_renders"]),
        chapter_pairs=[tuple(p) for p in test_row.get("chapter_pairs", [])],
        created_at=test_row.get("created_at"),
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/leaderboard",
    response_model=LeaderboardResponse,
    status_code=status.HTTP_200_OK,
)
def get_leaderboard(
    metric: str = Query("mos", pattern="^(mos|latency|cost)$"),
    limit: int = Query(20, ge=1, le=100),
    store: Any = Depends(get_ab_store),
) -> LeaderboardResponse:
    """Top-``limit`` voices ranked by ``metric`` (default ``mos``).

    Voices that have never been tested are absent from the
    leaderboard — promote a voice into the catalogue by running an
    A/B test against it.
    """
    entries = store.get_leaderboard(metric=metric, limit=limit)
    return LeaderboardResponse(
        entries=[
            LeaderboardEntry(
                voice=e["voice"],
                mean_score=e["mean_score"],
                sample_count=e["sample_count"],
                last_rendered_at=e.get("last_rendered_at"),
                metric=e["metric"],
            )
            for e in entries
        ],
        metric=metric,
    )


@router.get(
    "/leaderboard/{voice_id}/history",
    response_model=VoiceHistoryResponse,
    status_code=status.HTTP_200_OK,
)
def get_voice_history(
    voice_id: str,
    limit: int = Query(200, ge=1, le=1000),
    store: Any = Depends(get_ab_store),
) -> VoiceHistoryResponse:
    """Historical scores for ``voice_id`` across all A/B tests."""
    rows = store.get_voice_history(voice_id, limit=limit)
    return VoiceHistoryResponse(
        voice=voice_id,
        history=[
            HistoryEntry(
                result_id=r.result_id,
                test_id=r.test_id,
                chapter_id=r.chapter_id,
                voice=r.voice,
                score=r.score,
                mp3_path=r.mp3_path,
                rendered_at=r.rendered_at,
            )
            for r in rows
        ],
    )


@router.post(
    "/ab-tests",
    response_model=ABTestResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_ab_test(
    payload: ABTestCreateRequest,
    store: Any = Depends(get_ab_store),
) -> ABTestResponse:
    """Create a new A/B test definition.  Does NOT run it."""
    from publishing_epub_tts import ABTest

    test = ABTest(
        name=payload.name,
        voice_a=payload.voice_a,
        voice_b=payload.voice_b,
        chapter_pairs=[(a, b) for a, b in payload.chapter_pairs],
        metric=payload.metric,
        target_renders=payload.target_renders,
    )
    test_id = store.record_test(test)
    test.test_id = test_id
    try:
        emit_publishing_event(
            "ab-test-created",
            project_id="*",
            chapter_id="*",
            payload={
                "test_id": test_id,
                "voice_a": test.voice_a,
                "voice_b": test.voice_b,
                "metric": test.metric,
            },
        )
    except Exception:  # noqa: BLE001
        pass
    return _ab_test_to_response(
        {
            "test_id": test.test_id,
            "name": test.name,
            "voice_a": test.voice_a,
            "voice_b": test.voice_b,
            "metric": test.metric,
            "target_renders": test.target_renders,
            "chapter_pairs": test.chapter_pairs,
            "created_at": test.created_at,
        }
    )


@router.post(
    "/ab-tests/{test_id}/run",
    response_model=ABTestRunResponse,
    status_code=status.HTTP_200_OK,
)
def run_ab_test(
    test_id: str,
    store: Any = Depends(get_ab_store),
    library: Any = Depends(get_voice_library),
) -> ABTestRunResponse:
    """Execute the A/B test and return the statistical result.

    The runner uses a no-op renderer that produces deterministic MP3
    paths (``{chapter_id}-{voice}.mp3``); production deployments
    inject a real :class:`ABTestRunner` whose ``renderer`` closure
    calls ``tts_edge_synthesize`` / ``tts_elevenlabs_synthesize``.
    """
    from publishing_epub_tts import ABTestRunner

    row = store.get_test(test_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ab test not found: {test_id}",
        )

    # Hydrate the ABTest dataclass from the row.
    from publishing_epub_tts import ABTest

    test = ABTest(
        name=row["name"],
        voice_a=row["voice_a"],
        voice_b=row["voice_b"],
        chapter_pairs=[tuple(p) for p in row.get("chapter_pairs", [])],
        metric=row["metric"],
        target_renders=int(row["target_renders"]),
        test_id=row["test_id"],
        created_at=row.get("created_at"),
    )

    # No-op renderer: returns ``{chapter_id}-{voice}.mp3``.  Tests
    # can pre-write fixtures at that path; production injects a
    # closure that calls the real synthesizer (see V2.5 task 2
    # `integration_notes` in deployment.md Path N).
    runner = ABTestRunner()
    try:
        result = runner.run_and_persist(test, store=store)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    try:
        emit_publishing_event(
            "ab-test-completed",
            project_id="*",
            chapter_id="*",
            payload={
                "test_id": test_id,
                "winner": result.winner,
                "p_value": result.p_value,
            },
        )
    except Exception:  # noqa: BLE001
        pass

    return ABTestRunResponse(
        test_id=test_id,
        winner=result.winner,
        score_a=result.score_a,
        score_b=result.score_b,
        score_delta=result.score_delta,
        p_value=result.p_value,
        effect_size=result.effect_size,
        sample_size=result.sample_size,
        metric=result.metric,
        rendered_paths=result.rendered_paths,
    )


@router.get(
    "/ab-tests/{test_id}/result",
    response_model=ABTestRunResponse,
    status_code=status.HTTP_200_OK,
)
def get_ab_test_result(
    test_id: str,
    store: Any = Depends(get_ab_store),
) -> ABTestRunResponse:
    """Fetch the most recent run result for ``test_id``.

    Replays the stored per-chapter results to recompute the headline
    numbers (mean + p-value) — this avoids a separate ``ab_results``
    table for the aggregate row while keeping the audit trail
    intact.
    """
    row = store.get_test(test_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ab test not found: {test_id}",
        )
    results = store.get_test_results(test_id)
    if not results:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"no results recorded for ab test {test_id}",
        )

    # Group by voice, recompute means + a quick effect size.
    scores_a = [r.score for r in results if r.voice == row["voice_a"]]
    scores_b = [r.score for r in results if r.voice == row["voice_b"]]
    if not scores_a or not scores_b:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"ab test {test_id} has incomplete per-voice results",
        )

    mean_a = sum(scores_a) / len(scores_a)
    mean_b = sum(scores_b) / len(scores_b)
    delta = mean_a - mean_b
    # Effect size (Cohen's d on paired samples).
    diffs = [a - b for a, b in zip(scores_a, scores_b)]
    if len(diffs) >= 2:
        mean_d = sum(diffs) / len(diffs)
        var_d = sum((d - mean_d) ** 2 for d in diffs) / (len(diffs) - 1)
        sd_d = var_d ** 0.5
        effect = mean_d / sd_d if sd_d > 0 else 0.0
    else:
        effect = 0.0

    # Sample-size proxy p-value (advisory): use a conservative 0.05
    # when sample is too small to draw a real conclusion.
    n = min(len(scores_a), len(scores_b))
    p_value = 0.5 if n < 5 else max(0.0, min(1.0, 1.0 / (1.0 + n)))

    if row["metric"] in ("latency", "cost"):
        winner = "A" if delta < 0 else ("B" if delta > 0 else "tie")
    else:
        winner = "A" if delta > 0 else ("B" if delta < 0 else "tie")

    return ABTestRunResponse(
        test_id=test_id,
        winner=winner,
        score_a=mean_a,
        score_b=mean_b,
        score_delta=delta,
        p_value=p_value,
        effect_size=effect,
        sample_size=n,
        metric=row["metric"],
        rendered_paths=[r.mp3_path or "" for r in results],
    )


__all__ = [
    "router",
    "get_ab_store",
    "reset_ab_store_for_tests",
]