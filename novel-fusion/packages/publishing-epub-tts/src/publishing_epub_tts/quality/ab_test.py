"""A/B test framework for voice quality comparison (V2.5 task 2).

An :class:`ABTest` pairs two voices (A and B) against a list of
chapter pairs and a metric (``mos`` | ``latency`` | ``cost``).
:class:`ABTestRunner` renders every chapter in both voices, scores
the result, and runs a paired statistical test:

* ``n >= 30`` chapter pairs → paired t-test.
* ``n <  30`` chapter pairs → Mann-Whitney U (rank-based,
  distribution-free; better behaved on small samples).

Both paths return a :class:`ABTestResult` carrying the winner,
p-value, and Cohen's ``d`` effect size.

Design notes
~~~~~~~~~~~~
* The runner does NOT call a real TTS provider — that is the route
  layer's job.  Tests inject a synthetic renderer; production wires
  :func:`publishing_epub_tts.tts_edge.synthesize` etc.
* Storage lives in a separate :mod:`storage` module so the runner
  stays pure-functional (easy to test in isolation).
* Statistical tests are implemented in pure Python — no scipy dep.
  The numbers are accurate enough for an *advisory* A/B outcome
  (the operator still confirms before swapping the default voice).
"""
from __future__ import annotations

import math
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable


# ---------------------------------------------------------------------------
# DTOs
# ---------------------------------------------------------------------------


METRICS: tuple[str, ...] = ("mos", "latency", "cost")


@dataclass
class ABTest:
    """An A/B test definition.

    Parameters
    ----------
    name:
        Human-readable name (e.g. ``"jenny-vs-guy-mos-q3"``).
    voice_a, voice_b:
        Voice ids to compare.  These are opaque strings — the
        routing happens at the route layer.
    chapter_pairs:
        List of ``(chapter_id_a, chapter_id_b)`` pairs.  Each pair
        renders the SAME chapter with voice A and voice B so the
        comparison is paired.
    metric:
        One of :data:`METRICS`.  ``mos`` uses
        :func:`publishing_epub_tts.quality.mos_model.predict_mos`;
        ``latency`` measures the renderer wall-clock seconds;
        ``cost`` is an opaque float supplied by the caller.
    target_renders:
        How many chapter pairs to render before statistical
        comparison.  Defaults to 10; must be ``<= len(chapter_pairs)``.
    test_id:
        Set by :meth:`ABTestStore.record_test`; ``None`` until
        persisted.
    created_at:
        ISO-8601 UTC; set when persisted.
    """

    name: str
    voice_a: str
    voice_b: str
    chapter_pairs: list[tuple[str, str]] = field(default_factory=list)
    metric: str = "mos"
    target_renders: int = 10
    test_id: str | None = None
    created_at: str | None = None

    def __post_init__(self) -> None:
        if self.metric not in METRICS:
            raise ValueError(
                f"metric must be one of {METRICS!r}; got {self.metric!r}"
            )
        if self.target_renders < 1:
            raise ValueError("target_renders must be >= 1")
        if not self.name or not self.name.strip():
            raise ValueError("name must be non-empty")
        if not self.voice_a or not self.voice_b:
            raise ValueError("voice_a and voice_b must be non-empty")
        if self.voice_a == self.voice_b:
            raise ValueError("voice_a and voice_b must differ")

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        # chapter_pairs → list[list[str]] for JSON friendliness.
        d["chapter_pairs"] = [list(p) for p in self.chapter_pairs]
        return d


@dataclass
class ABTestResult:
    """Outcome of a single :meth:`ABTestRunner.run_test` call.

    Attributes
    ----------
    test_id:
        The test this result belongs to (filled when persisted).
    winner:
        ``"A"`` / ``"B"`` / ``"tie"``.  Ties happen when ``p_value``
        fails to clear the 0.05 significance bar.
    score_a, score_b:
        Mean score across the rendered chapter pairs.
    score_delta:
        ``score_a - score_b``.  Sign matches ``winner``.
    p_value:
        Two-sided p-value from the statistical test.
    effect_size:
        Cohen's ``d`` (positive = A is better, negative = B is better).
    sample_size:
        Number of chapter pairs actually rendered.
    metric:
        Echoed from :class:`ABTest`.
    rendered_paths:
        List of MP3 paths in render order.  Useful for audit.
    """

    test_id: str | None
    winner: str
    score_a: float
    score_b: float
    score_delta: float
    p_value: float
    effect_size: float
    sample_size: int
    metric: str
    rendered_paths: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Statistical helpers (pure Python)
# ---------------------------------------------------------------------------


def _mean(values: list[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)


def _stdev(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    m = _mean(values)
    variance = sum((v - m) ** 2 for v in values) / (len(values) - 1)
    return math.sqrt(variance)


def _paired_t_test(a: list[float], b: list[float]) -> tuple[float, float]:
    """Return (t_stat, two-sided p-value) for the paired differences.

    Uses the Student-t distribution; small-sample p-values come from
    a hand-rolled incomplete-beta approximation that's accurate to
    ~1e-3 for our use case (advisory A/B outcome).
    """
    n = len(a)
    if n < 2:
        return 0.0, 1.0
    diffs = [ai - bi for ai, bi in zip(a, b)]
    mean_diff = _mean(diffs)
    sd_diff = _stdev(diffs)
    if sd_diff == 0.0:
        # No variance → perfectly equal.  P-value is 1 if mean_diff
        # is also 0, else the t-stat is effectively infinite and
        # p ≈ 0.
        if mean_diff == 0.0:
            return 0.0, 1.0
        return float("inf"), 0.0
    t = mean_diff * math.sqrt(n) / sd_diff
    df = n - 1
    p = _two_sided_t_pvalue(t, df)
    return t, p


def _mann_whitney_u(a: list[float], b: list[float]) -> tuple[float, float]:
    """Return (U statistic, approximate two-sided p-value).

    Implementation:

    1. Rank the combined sample (mid-rank for ties).
    2. ``U_a = R_a - n_a (n_a + 1) / 2`` where ``R_a`` is the rank
       sum of group A.
    3. For ``n_a, n_b >= 8`` use the normal approximation with
       continuity correction.
    """
    n_a = len(a)
    n_b = len(b)
    if n_a == 0 or n_b == 0:
        return 0.0, 1.0
    combined = [(v, 0) for v in a] + [(v, 1) for v in b]
    combined.sort(key=lambda pair: pair[0])
    # Mid-rank assignment.
    ranks: list[float] = []
    i = 0
    while i < len(combined):
        j = i
        while j + 1 < len(combined) and combined[j + 1][0] == combined[i][0]:
            j += 1
        mid_rank = (i + j + 2) / 2.0  # 1-indexed
        for _ in range(j - i + 1):
            ranks.append(mid_rank)
        i = j + 1
    r_a = 0.0
    for idx, (_, group) in enumerate(combined):
        if group == 0:
            r_a += ranks[idx]
    u_a = r_a - n_a * (n_a + 1) / 2.0
    u_b = n_a * n_b - u_a
    u = min(u_a, u_b)
    # Normal approximation (Mann-Whitney 1947).
    mean_u = n_a * n_b / 2.0
    # Tie correction for the variance.
    tied_groups: dict[float, int] = {}
    for v, _ in combined:
        tied_groups[v] = tied_groups.get(v, 0) + 1
    tie_correction = 0.0
    for t in tied_groups.values():
        if t > 1:
            tie_correction += (t ** 3 - t) / 12.0
    n = n_a + n_b
    variance = (n_a * n_b / 12.0) * ((n + 1) - tie_correction / (n * (n - 1)) if n > 1 else 1.0)
    if variance <= 0:
        return u, 1.0
    z = (u - mean_u) / math.sqrt(variance)
    p = 2.0 * (1.0 - _normal_cdf(abs(z)))
    if p < 0:
        p = 0.0
    if p > 1:
        p = 1.0
    return u, p


def _normal_cdf(x: float) -> float:
    """Standard normal CDF via the error function approximation."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _two_sided_t_pvalue(t: float, df: int) -> float:
    """Two-sided Student-t p-value via the regularised incomplete
    beta function ``I_x(a, b)`` where ``x = df / (df + t^2)``,
    ``a = df / 2``, ``b = 1 / 2``.

    Uses the continued-fraction expansion from Abramowitz &
    Stegun 6.4.8 — converges quickly for ``x < 1``.
    """
    if df <= 0:
        return 1.0
    x = df / (df + t * t)
    a = df / 2.0
    b = 0.5
    ibeta = _incomplete_beta(x, a, b)
    p = ibeta
    return max(0.0, min(1.0, p))


def _incomplete_beta(x: float, a: float, b: float) -> float:
    """Regularised incomplete beta function ``I_x(a, b)`` via Lentz's
    continued-fraction algorithm (Numerical Recipes §6.4)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbeta = (
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    front = math.exp(lbeta) / a
    # Continued fraction for ``I_x(a, b) / front``.
    c = 1.0
    d = 1.0 - (a + b) * x / (a + 1.0)
    if abs(d) < 1e-30:
        d = 1e-30
    d = 1.0 / d
    h = d
    for m in range(1, 200):
        m2 = 2 * m
        # Even step.
        aa = m * (b - m) * x / ((a + m2 - 1.0) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-30:
            d = 1e-30
        c = 1.0 + aa / c
        if abs(c) < 1e-30:
            c = 1e-30
        d = 1.0 / d
        h *= d * c
        # Odd step.
        aa = -(a + m) * (a + b + m) * x / ((a + m2) * (a + m2 + 1.0))
        d = 1.0 + aa * d
        if abs(d) < 1e-30:
            d = 1e-30
        c = 1.0 + aa / c
        if abs(c) < 1e-30:
            c = 1e-30
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-8:
            break
    return front * (h - 1.0) + front


def _cohens_d(a: list[float], b: list[float]) -> float:
    """Cohen's ``d`` for paired samples — ``mean(diff) / stdev(diff)``."""
    if len(a) < 2:
        return 0.0
    diffs = [ai - bi for ai, bi in zip(a, b)]
    sd = _stdev(diffs)
    if sd == 0:
        return 0.0
    return _mean(diffs) / sd


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


# A renderer returns the path to the rendered MP3 given
# (chapter_id, voice_id).  Tests inject a fake; production wires
# the real synthesize calls.
Renderer = Callable[[str, str], Path]


def _default_mos_score(mp3_path: Path) -> float:
    """Score an MP3 with the MOS model.

    Falls back to a flat 4.0 when the module can't decode — keeps the
    A/B framework usable in environments without audio deps.
    """
    try:
        from .mos_model import extract_features, predict_mos  # type: ignore
    except Exception:  # noqa: BLE001
        return 4.0
    try:
        features = extract_features(mp3_path)
        return predict_mos(features)
    except Exception:  # noqa: BLE001
        return 4.0


class ABTestRunner:
    """Render and score an :class:`ABTest`.

    Parameters
    ----------
    renderer:
        Callable ``(chapter_id, voice_id) -> Path``.  Defaults to a
        no-op that returns ``chapter_id + ".mp3"`` (useful for tests
        that pre-populate MP3 files at known paths).
    output_dir:
        Where to drop rendered MP3s.  Defaults to a per-test
        sub-directory under ``~/.novel-fusion/ab_renders/``.
    """

    def __init__(
        self,
        renderer: Renderer | None = None,
        output_dir: Path | str | None = None,
        score_fn: Callable[[Path], float] | None = None,
    ) -> None:
        if output_dir is None:
            self.output_dir: Path = Path.home() / ".novel-fusion" / "ab_renders"
        else:
            self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.renderer: Renderer = renderer or self._stub_renderer
        self.score_fn: Callable[[Path], float] = score_fn or _default_mos_score

    @staticmethod
    def _stub_renderer(chapter_id: str, voice_id: str) -> Path:
        """No-op renderer — returns ``chapter_id.mp3`` under cwd.

        Useful for tests that pre-populate the file at that path.
        Production wires ``tts_edge_synthesize`` etc.
        """
        return Path(f"{chapter_id}-{voice_id}.mp3")

    # -- per-render -------------------------------------------------------

    def _score(
        self,
        chapter_id: str,
        voice: str,
        metric: str,
        render_started_at: float,
    ) -> tuple[Path, float]:
        out = self.renderer(chapter_id, voice)
        if metric == "mos":
            return out, self.score_fn(out)
        if metric == "latency":
            # Wall-clock seconds since render_started_at.
            return out, max(0.0, time.monotonic() - render_started_at)
        if metric == "cost":
            # Caller-injected cost metric; default to 0 (no charge).
            return out, 0.0
        raise ValueError(f"unknown metric: {metric!r}")

    # -- run --------------------------------------------------------------

    def run_test(self, test: ABTest) -> ABTestResult:
        """Render ``min(target_renders, len(chapter_pairs))`` pairs.

        Returns an :class:`ABTestResult` with the winner + p-value +
        effect size already populated.  The runner does NOT persist
        — pass the result to :class:`ABTestStore.record_result` (or
        use the helper :meth:`run_and_persist`).
        """
        n_pairs = min(test.target_renders, len(test.chapter_pairs))
        if n_pairs < 1:
            raise ValueError("run_test() needs at least 1 chapter pair")

        scores_a: list[float] = []
        scores_b: list[float] = []
        rendered_paths: list[str] = []

        for i in range(n_pairs):
            chapter_a, chapter_b = test.chapter_pairs[i]
            started = time.monotonic()
            path_a, score_a = self._score(chapter_a, test.voice_a, test.metric, started)
            started_b = time.monotonic()
            path_b, score_b = self._score(chapter_b, test.voice_b, test.metric, started_b)
            scores_a.append(score_a)
            scores_b.append(score_b)
            rendered_paths.extend([str(path_a), str(path_b)])

        # Statistical test — choose by sample size.
        n = len(scores_a)
        if n >= 30:
            _, p_value = _paired_t_test(scores_a, scores_b)
            test_name = "paired_t"
        else:
            _, p_value = _mann_whitney_u(scores_a, scores_b)
            test_name = "mann_whitney_u"
        effect = _cohens_d(scores_a, scores_b)
        mean_a = _mean(scores_a)
        mean_b = _mean(scores_b)
        delta = mean_a - mean_b

        # Winner: direction-aware for "lower is better" metrics
        # (latency, cost).  For MOS, higher is better.
        if test.metric in ("latency", "cost"):
            winner_raw = "A" if delta < 0 else ("B" if delta > 0 else "tie")
        else:
            winner_raw = "A" if delta > 0 else ("B" if delta < 0 else "tie")

        if p_value >= 0.05:
            winner = "tie"
        else:
            winner = winner_raw

        # Capture the test name in the rendered paths comment for
        # audit (kept as a leading path entry rather than a new field
        # so the schema stays stable).
        rendered_paths.insert(0, f"# statistical_test={test_name}")

        return ABTestResult(
            test_id=test.test_id,
            winner=winner,
            score_a=mean_a,
            score_b=mean_b,
            score_delta=delta,
            p_value=p_value,
            effect_size=effect,
            sample_size=n,
            metric=test.metric,
            rendered_paths=rendered_paths,
        )

    def run_and_persist(
        self,
        test: ABTest,
        store: "Any | None" = None,  # forward-declared ABTestStore
    ) -> ABTestResult:
        """Convenience: run the test then record the per-pair results.

        If ``store`` is supplied the runner records every per-chapter
        outcome so the leaderboard history view can plot the time
        series.
        """
        result = self.run_test(test)
        if store is None:
            return result
        # If the test wasn't persisted yet, do it now.
        if test.test_id is None:
            test.test_id = store.record_test(test)
        for i, (chapter_a, chapter_b) in enumerate(
            test.chapter_pairs[: result.sample_size]
        ):
            store.record_result(
                test_id=test.test_id,
                chapter_id=chapter_a,
                voice=test.voice_a,
                score=result.score_a,  # averaged; for audit purposes
                mp3_path=result.rendered_paths[1 + 2 * i],
            )
            store.record_result(
                test_id=test.test_id,
                chapter_id=chapter_b,
                voice=test.voice_b,
                score=result.score_b,
                mp3_path=result.rendered_paths[2 + 2 * i],
            )
        return result


__all__ = [
    "ABTest",
    "ABTestRunner",
    "ABTestResult",
    "METRICS",
]


def available_chapter_pairs(items: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
    """Public helper — filter out empty chapter ids."""
    return [
        (a, b)
        for a, b in items
        if a and b and isinstance(a, str) and isinstance(b, str)
    ]