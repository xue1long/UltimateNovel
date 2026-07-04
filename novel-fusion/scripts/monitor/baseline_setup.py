"""Monitor baseline data collection for novel-fusion (7-day rolling window).

Seeds and maintains a JSONL baseline log covering the 4 telemetry 埋点
defined in `scripts/observability/telemetry.py`:

    1. patch_apply_latency_ms        — performance regression signal
    2. check_all_pass_rate           — manifest validation regression signal
    3. manifest_schema_violation_count — lineage drift signal
    4. ai_tic_match_rate             — AI-tic rule baseline deviation signal

Per ADR-0003 §11 trigger condition #2, Phase 4-5 needs a 7-day monitor
baseline with no P0/P1 risk signals. This module:

    * On first run, seeds a JSONL file at
      `<repo_root>/.workspaces/skill-evolution/monitor/novel-fusion-baseline-<ISO_WEEK>.jsonl`
      using the current snapshot of the 4 埋点 as the baseline reference.
    * Provides `record(metric, value, metadata)` to append a new row.
    * Provides `daily_report()` summarising the last 24 hours.
    * Provides `pain_grade()` (per ADR-014 metric-deviation extension):
        A (critical) if any metric is > 50% off baseline
        B (warning)  if any metric is > 20% off baseline
        C (nominal)  otherwise
    * Provides `baseline_status()` to inspect the current baseline without
      mutating state (used by smoke checks).

This module is the data-collection layer only; it never mutates core_body,
shared/, or any project source. It does not import pytest, conftest, or any
test framework, and therefore cannot block Phase 1-3 test runs.

Usage:
    from pathlib import Path
    from baseline_setup import seed, record, daily_report, pain_grade
    repo = Path(".").resolve()
    seed(repo)                          # one-time
    record(repo, "patch_apply_latency_ms", 12.3, {"phase": "P1W3"})
    print(daily_report(repo))
    print(pain_grade(repo))
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from typing import Any

# Reuse the existing telemetry collectors — do not duplicate.
_REPO = Path(__file__).resolve().parents[3]  # novel-fusion/scripts/monitor -> repo root
_TELEMETRY_DIR = _REPO / "novel-fusion" / "scripts" / "observability"
if str(_TELEMETRY_DIR) not in sys.path:
    sys.path.insert(0, str(_TELEMETRY_DIR))

try:  # pragma: no cover — telemetry is a sibling script module
    from telemetry import collect_all_metrics  # type: ignore
except Exception:  # noqa: BLE001
    collect_all_metrics = None  # type: ignore[assignment]

MONITOR_DIR_REL = Path(".workspaces") / "skill-evolution" / "monitor"
BASELINE_PREFIX = "novel-fusion-baseline"
METRIC_NAMES = (
    "patch_apply_latency_ms",
    "check_all_pass_rate",
    "manifest_schema_violation_count",
    "ai_tic_match_rate",
)

# Pain-grade thresholds (metric-deviation view; orthogonal to ADR-014 cross-skill
# view which gates A-level writes to *.thought.jsonl). The 7-day consecutive
# C-grade trigger for ADR-0003 §11 #2 uses this same shape.
PAIN_GRADE_A_DELTA = 0.50  # >50% off baseline => A
PAIN_GRADE_B_DELTA = 0.20  # >20% off baseline => B


# ---------------------------------------------------------------------------
# path helpers
# ---------------------------------------------------------------------------

def baseline_path(repo_root: Path, week_tag: str | None = None) -> Path:
    """Return the absolute JSONL path for a given ISO week tag.

    Defaults to the ISO week of *today* (UTC). The file lives under
    `.workspaces/skill-evolution/monitor/` per ADR-011 (skill_repo siblings)
    and ADR-013 (evolution_log naming convention).
    """
    tag = week_tag or iso_week_tag(datetime.now(timezone.utc))
    return (repo_root / MONITOR_DIR_REL / f"{BASELINE_PREFIX}-{tag}.jsonl").resolve()


def iso_week_tag(dt: datetime) -> str:
    """Return ISO-week tag like ``2026-W27`` for *dt* (UTC)."""
    iso_year, iso_week, _ = dt.isocalendar()
    return f"{iso_year}-W{iso_week:02d}"


def ensure_monitor_dir(repo_root: Path) -> Path:
    """Create the monitor directory if missing. Returns absolute path."""
    target = (repo_root / MONITOR_DIR_REL).resolve()
    target.mkdir(parents=True, exist_ok=True)
    return target


# ---------------------------------------------------------------------------
# core I/O
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _read_rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            # Skip corrupted lines so a single bad write cannot brick the log.
            continue
    return rows


def _append_row(path: Path, row: dict[str, Any]) -> None:
    ensure_monitor_dir(path.parent)
    with path.open("a", encoding="utf-8", newline="\n") as fp:
        fp.write(json.dumps(row, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------------------
# baseline seed
# ---------------------------------------------------------------------------

def _collect_baseline_snapshot(repo_root: Path) -> dict[str, dict[str, Any]]:
    """Collect the 4 埋点 once and return a flat dict {metric: payload}."""
    if collect_all_metrics is not None:
        snapshot = collect_all_metrics(repo_root)
    else:
        # Defensive fallback — never fail seed if telemetry import path moves.
        snapshot = {
            "collected_at": _now_iso(),
            "patch_apply_latency_ms": {"value": None, "error": "telemetry_unavailable"},
            "check_all_pass_rate": {"value": None, "error": "telemetry_unavailable"},
            "manifest_schema_violation_count": {"value": None, "error": "telemetry_unavailable"},
            "ai_tic_match_rate": {"value": None, "error": "telemetry_unavailable"},
        }
    return {name: snapshot.get(name, {"value": None}) for name in METRIC_NAMES}


def seed(repo_root: Path, *, force: bool = False) -> dict[str, Any]:
    """Seed the baseline JSONL with one row per 埋点.

    Idempotent: re-running without ``force=True`` returns the existing
    baseline without appending duplicates. With ``force=True`` the existing
    file is rotated to ``*.prev.jsonl`` before re-seeding.
    """
    repo_root = repo_root.resolve()
    path = baseline_path(repo_root)
    ensure_monitor_dir(path.parent)

    existing = _read_rows(path)
    if existing and not force:
        return {
            "status": "already_seeded",
            "path": str(path),
            "row_count": len(existing),
            "week_tag": path.stem.replace(BASELINE_PREFIX + "-", ""),
        }

    if force and path.exists():
        backup = path.with_suffix(".prev.jsonl")
        path.replace(backup)

    snapshot = _collect_baseline_snapshot(repo_root)
    seed_rows: list[dict[str, Any]] = []
    for metric, payload in snapshot.items():
        seed_rows.append(
            {
                "timestamp": _now_iso(),
                "metric": metric,
                "value": payload.get("value"),
                "metadata": {
                    "role": "baseline_seed",
                    "phase": "phase-0-design",
                    "raw": payload,
                },
            }
        )
    for row in seed_rows:
        _append_row(path, row)

    return {
        "status": "seeded",
        "path": str(path),
        "row_count": len(seed_rows),
        "week_tag": path.stem.replace(BASELINE_PREFIX + "-", ""),
        "values": {row["metric"]: row["value"] for row in seed_rows},
    }


# ---------------------------------------------------------------------------
# record
# ---------------------------------------------------------------------------

def record(
    repo_root: Path,
    metric_name: str,
    value: Any,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Append a single row to the current week's baseline JSONL.

    *metric_name* should be one of ``METRIC_NAMES``; unknown names are
    accepted (forward-compat) but a warning is included in ``metadata``.
    """
    if metric_name not in METRIC_NAMES:
        warn = {"warning": f"unknown_metric:{metric_name}"}
        merged_meta = {**(metadata or {}), **warn}
    else:
        merged_meta = dict(metadata or {})

    path = baseline_path(repo_root)
    ensure_monitor_dir(path.parent)
    row = {
        "timestamp": _now_iso(),
        "metric": metric_name,
        "value": value,
        "metadata": merged_meta,
    }
    _append_row(path, row)
    return {"status": "appended", "path": str(path), "row": row}


# ---------------------------------------------------------------------------
# daily_report
# ---------------------------------------------------------------------------

def _percentile(values: list[float], pct: float) -> float:
    """Return the pct-th percentile (0..100) using linear interpolation."""
    if not values:
        return 0.0
    if len(values) == 1:
        return float(values[0])
    sorted_vals = sorted(values)
    rank = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = int(rank)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = rank - lo
    return sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac


def daily_report(repo_root: Path, *, lookback_hours: int = 24) -> dict[str, Any]:
    """Summarise the last ``lookback_hours`` of metric rows.

    Returns P50/P95/P99 for latency, pass-rate for check_all, total
    violation count, and hit rate for ai_tic. Numeric values use the
    "value" field from each row; non-numeric (e.g. "15/15") are parsed
    into their fractional form.
    """
    repo_root = repo_root.resolve()
    path = baseline_path(repo_root)
    rows = _read_rows(path)

    cutoff = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
    recent: list[dict[str, Any]] = []
    for row in rows:
        ts_raw = row.get("timestamp", "")
        try:
            ts = datetime.strptime(ts_raw, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if ts >= cutoff:
            recent.append(row)

    by_metric: dict[str, list[float]] = {m: [] for m in METRIC_NAMES}
    for row in recent:
        metric = row.get("metric")
        if metric not in by_metric:
            continue
        v = row.get("value")
        num = _coerce_numeric(metric, v)
        if num is not None:
            by_metric[metric].append(num)

    latency = by_metric["patch_apply_latency_ms"]
    pass_rates = by_metric["check_all_pass_rate"]
    violations = by_metric["manifest_schema_violation_count"]
    tic_rates = by_metric["ai_tic_match_rate"]

    report = {
        "generated_at": _now_iso(),
        "lookback_hours": lookback_hours,
        "row_count": len(recent),
        "patch_apply_latency_ms": {
            "p50_ms": _percentile(latency, 50),
            "p95_ms": _percentile(latency, 95),
            "p99_ms": _percentile(latency, 99),
            "samples": len(latency),
        },
        "check_all_pass_rate": {
            "average_pass_rate": round(sum(pass_rates) / len(pass_rates), 4) if pass_rates else 0.0,
            "samples": len(pass_rates),
        },
        "manifest_schema_violation_count": {
            "total_violations": int(sum(violations)),
            "samples": len(violations),
        },
        "ai_tic_match_rate": {
            "average_hit_rate": round(sum(tic_rates) / len(tic_rates), 4) if tic_rates else 0.0,
            "samples": len(tic_rates),
        },
    }
    return report


def _coerce_numeric(metric: str, value: Any) -> float | None:
    """Turn a row value into a float suitable for stats aggregation."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        if metric == "check_all_pass_rate" and "/" in value:
            try:
                num, den = value.split("/", 1)
                num_f, den_f = float(num), float(den)
                return num_f / den_f if den_f else 0.0
            except ValueError:
                return None
        try:
            return float(value)
        except ValueError:
            return None
    return None


# ---------------------------------------------------------------------------
# pain_grade
# ---------------------------------------------------------------------------

def _baseline_values(repo_root: Path) -> dict[str, float | None]:
    """Return the seeded baseline value per metric (or None)."""
    path = baseline_path(repo_root)
    seeds: dict[str, float | None] = {}
    for row in _read_rows(path):
        if row.get("metadata", {}).get("role") == "baseline_seed":
            seeds[row["metric"]] = _coerce_numeric(row["metric"], row.get("value"))
    return seeds


def _current_values(repo_root: Path) -> dict[str, float | None]:
    """Return the most recent non-baseline value per metric."""
    path = baseline_path(repo_root)
    current: dict[str, float | None] = {}
    for row in _read_rows(path):
        if row.get("metadata", {}).get("role") == "baseline_seed":
            continue
        metric = row.get("metric")
        if metric in METRIC_NAMES:
            current[metric] = _coerce_numeric(metric, row.get("value"))
    return current


def pain_grade(repo_root: Path) -> dict[str, Any]:
    """Return pain grade {A|B|C} for the 4-埋点 baseline view.

    Logic (5 lines):
        1. Compute delta = |current - baseline| / max(|baseline|, eps) per metric.
        2. If any delta > 0.50  -> grade = "A" (critical).
        3. Else if any delta > 0.20 -> grade = "B" (warning).
        4. Else grade = "C" (nominal).
        5. Return grade + per-metric deltas so caller can inspect.
    """
    repo_root = repo_root.resolve()
    baseline = _baseline_values(repo_root)
    current = _current_values(repo_root)
    eps = 1e-9

    deltas: dict[str, float | None] = {}
    for metric in METRIC_NAMES:
        b = baseline.get(metric)
        c = current.get(metric)
        if b is None or c is None:
            deltas[metric] = None
            continue
        denom = max(abs(b), eps)
        deltas[metric] = round(abs(c - b) / denom, 4)

    finite_deltas = [d for d in deltas.values() if d is not None]
    if any(d > PAIN_GRADE_A_DELTA for d in finite_deltas):
        grade = "A"
    elif any(d > PAIN_GRADE_B_DELTA for d in finite_deltas):
        grade = "B"
    else:
        grade = "C"

    return {
        "grade": grade,
        "thresholds": {"A": PAIN_GRADE_A_DELTA, "B": PAIN_GRADE_B_DELTA},
        "deltas": deltas,
        "baseline": baseline,
        "current": current,
        "generated_at": _now_iso(),
    }


# ---------------------------------------------------------------------------
# inspect-only status (used by smoke checks)
# ---------------------------------------------------------------------------

def baseline_status(repo_root: Path) -> dict[str, Any]:
    """Return the current baseline file path, row count, and seed values.

    Does not mutate state. Safe to call from any read-only smoke check.
    """
    repo_root = repo_root.resolve()
    path = baseline_path(repo_root)
    rows = _read_rows(path)
    seed_rows = [r for r in rows if r.get("metadata", {}).get("role") == "baseline_seed"]
    return {
        "path": str(path),
        "exists": path.exists(),
        "row_count": len(rows),
        "seed_row_count": len(seed_rows),
        "seed_values": {r["metric"]: r.get("value") for r in seed_rows},
        "week_tag": path.stem.replace(BASELINE_PREFIX + "-", ""),
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _cli(argv: list[str]) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="novel-fusion monitor baseline setup (4 telemetry 埋点).",
    )
    parser.add_argument("--repo-root", default=".", help="Path to repo root (default: cwd).")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_seed = sub.add_parser("seed", help="Seed the baseline JSONL (idempotent).")
    p_seed.add_argument("--force", action="store_true", help="Rotate existing and re-seed.")

    p_rec = sub.add_parser("record", help="Append a single metric row.")
    p_rec.add_argument("--metric", required=True, choices=list(METRIC_NAMES))
    p_rec.add_argument("--value", required=True)
    p_rec.add_argument("--phase", default="phase-1", help="Phase tag for metadata.")

    p_rep = sub.add_parser("report", help="Print the 24h daily report.")
    p_rep.add_argument("--lookback-hours", type=int, default=24)

    sub.add_parser("grade", help="Print current pain_grade.")
    sub.add_parser("status", help="Print baseline_status (read-only).")

    # If the first positional arg is a known subcommand but --repo-root
    # appears after it, hoist --repo-root to the front so argparse sees it
    # as a global flag.
    if argv and argv[0] in {"seed", "record", "report", "grade", "status"}:
        if "--repo-root" in argv[1:]:
            idx = argv.index("--repo-root")
            value = argv[idx + 1] if idx + 1 < len(argv) else "."
            argv = ["--repo-root", value] + [a for i, a in enumerate(argv) if i != idx and i != idx + 1]
        else:
            argv = ["--repo-root", "."] + list(argv)

    args = parser.parse_args(argv)
    repo = Path(args.repo_root).resolve()

    if args.cmd == "seed":
        print(json.dumps(seed(repo, force=args.force), indent=2, ensure_ascii=False))
    elif args.cmd == "record":
        # value may be numeric or "x/y"
        try:
            value: Any = float(args.value)
        except ValueError:
            value = args.value
        print(json.dumps(record(repo, args.metric, value, {"phase": args.phase}), indent=2, ensure_ascii=False))
    elif args.cmd == "report":
        print(json.dumps(daily_report(repo, lookback_hours=args.lookback_hours), indent=2, ensure_ascii=False))
    elif args.cmd == "grade":
        print(json.dumps(pain_grade(repo), indent=2, ensure_ascii=False))
    elif args.cmd == "status":
        print(json.dumps(baseline_status(repo), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli(sys.argv[1:]))
