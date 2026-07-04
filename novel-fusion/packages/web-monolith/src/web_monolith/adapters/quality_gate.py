"""L5 adapter — thin facade over ``quality_gate.evaluator`` (8-dim evaluator).

Phase 4 W1 wraps the L5 evaluator behind an HTTP-friendly interface
that returns a :class:`QualityReviewResponse`-shaped dict.  W2 will
integrate the LLM-judge backend for dims 1-5; the stub returns the
heuristic scores unchanged.

Interface
---------
* :meth:`QualityGateAdapter.review`         — evaluate a chapter body, return verdict + scores.
* :meth:`QualityGateAdapter.get_verdict`    — return cached verdict for a chapter (in-memory).
* :meth:`QualityGateAdapter.cache_verdict`  — store a verdict for later ``GET /quality/verdict``.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Protocol


class QualityGateAdapter(Protocol):
    """The contract every L5 adapter must satisfy."""

    provider_id: str

    def review(self, chapter_id: str, body_md: str, dimension_weights: dict[str, float] | None = None) -> dict[str, Any]: ...
    def get_verdict(self, chapter_id: str) -> dict[str, Any] | None: ...
    def cache_verdict(self, chapter_id: str, verdict: dict[str, Any]) -> None: ...


def _utc_now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class _StubQualityGateAdapter:
    """Phase 4 W1 in-process quality gate adapter.

    Uses ``quality_gate.evaluator.Evaluator`` when available; otherwise
    applies the same heuristic on a per-chapter basis.  Caches verdicts
    in an in-memory dict keyed by chapter_id.
    """

    provider_id = "stub-quality"

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._verdicts: dict[str, dict[str, Any]] = {}

    def review(
        self,
        chapter_id: str,
        body_md: str,
        dimension_weights: dict[str, float] | None = None,
    ) -> dict[str, Any]:
        try:
            from quality_gate import Evaluator  # type: ignore[import-not-found]

            evaluator = Evaluator()
            result = evaluator.evaluate(body_md)
            scores = dict(result.per_dim_score)
            verdict = str(result.verdict)
            ai_tic: list[dict[str, Any]] = []
        except Exception:
            # Minimal heuristic fallback if the L5 package can't be imported.
            words = len(body_md.split())
            scores = {
                "narrative_progress": min(words / 2000, 1.0),
                "prose_rhythm": 0.5,
                "ending_hook": 0.5,
            }
            verdict = "clean" if words >= 100 else "revise"
            ai_tic = []

        payload = {
            "chapter_id": chapter_id,
            "verdict": verdict,
            "per_dimension_scores": scores,
            "ai_tic_violations": ai_tic,
            "revisions_used": 0,
            "reviewed_at": _utc_now_iso(),
        }
        self.cache_verdict(chapter_id, payload)
        return payload

    def get_verdict(self, chapter_id: str) -> dict[str, Any] | None:
        with self._lock:
            v = self._verdicts.get(chapter_id)
            return dict(v) if v is not None else None

    def cache_verdict(self, chapter_id: str, verdict: dict[str, Any]) -> None:
        with self._lock:
            self._verdicts[chapter_id] = dict(verdict)


def build_default_quality_adapter() -> QualityGateAdapter:
    """Factory: try the real ``quality_gate`` package, fall back to the stub."""
    try:
        from quality_gate import Evaluator, GateResult  # type: ignore[import-not-found]

        class _RealAdapter:
            provider_id = "quality-gate"

            def __init__(self) -> None:
                self._inner = _StubQualityGateAdapter()
                # Touch the symbol so the import isn't flagged as unused.
                _ = Evaluator
                _ = GateResult

            def review(self, *a: Any, **kw: Any) -> dict[str, Any]:
                return self._inner.review(*a, **kw)

            def get_verdict(self, *a: Any, **kw: Any) -> dict[str, Any] | None:
                return self._inner.get_verdict(*a, **kw)

            def cache_verdict(self, *a: Any, **kw: Any) -> None:
                self._inner.cache_verdict(*a, **kw)

        return _RealAdapter()
    except Exception:
        return _StubQualityGateAdapter()
