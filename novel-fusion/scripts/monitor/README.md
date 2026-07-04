# novel-fusion · Monitor Baseline Setup

Phase 1-3 introduces 4 telemetry 埋点 to the novel-fusion stack. This
subdir owns the **data-collection layer** that seeds a 7-day rolling
baseline, records per-milestone snapshots, summarises the last 24 h, and
exposes a `pain_grade` signal for ADR-0003 §11 trigger condition #2.

The monitor script:

- is **read-only on project source** (it never touches `core_body`,
  `shared/`, `rules.json`, or any `packages/*` source),
- is **not imported by Phase 1-3 tests** (it lives in its own dir,
  `novel-fusion/scripts/monitor/`, and is invoked on demand),
- reuses the existing `scripts/observability/telemetry.py` collectors
  — no metric logic is duplicated.

## The 4 埋点

| Metric | Source | What it measures | Unit |
|---|---|---|---|
| `patch_apply_latency_ms` | `telemetry.py:patch_apply_latency_ms` | Wall-clock time of `apply_patch.py` (perf regression signal) | ms |
| `check_all_pass_rate` | `telemetry.py:check_all_pass_rate` | Parent-repo `check_all.py` `通过: X / Y` rate (manifest regression signal) | fraction |
| `manifest_schema_violation_count` | `telemetry.py:manifest_schema_violation_count` | Number of `[schema_valid]/[license_compatible]/...` error lines from `check_fusion_manifest.py` (lineage drift signal) | count |
| `ai_tic_match_rate` | `telemetry.py:ai_tic_match_rate` | Fraction of mechanical AI-tic triggers that hit the sample chapter (rule baseline deviation signal) | fraction |

## Files

```
novel-fusion/scripts/monitor/
├── README.md            ← you are here
├── baseline_setup.py    ← seed / record / daily_report / pain_grade
└── (no tests — fixtures only at ../__fixtures__/monitor/)
```

## One-time seed

The baseline lives at
`.workspaces/skill-evolution/monitor/novel-fusion-baseline-<ISO_WEEK>.jsonl`
where `<ISO_WEEK>` is the ISO week of today (e.g. `2026-W27` for
2026-07-03). On 2026-07-03 the file path is
`.workspaces/skill-evolution/monitor/novel-fusion-baseline-2026-W27.jsonl`.

```bash
# from repo root
cd "/c/Users/hp/OneDrive/240 - 项目/skill-evolution-studio"
python novel-fusion/scripts/monitor/baseline_setup.py seed --repo-root .
# -> writes 1 row per metric (4 rows total) with role=baseline_seed
```

`seed` is **idempotent**: re-running without `--force` returns
`{"status": "already_seeded", ...}` and does not append. With
`--force`, the previous file is rotated to `*.prev.jsonl` and a fresh
baseline is written.

To inspect the seed without mutating state:

```bash
python novel-fusion/scripts/monitor/baseline_setup.py status --repo-root .
```

## Recording per-milestone snapshots

After each Phase 1-3 milestone (P1W1 / P1W2 / P1W3 / ...), record the
4 metrics into the current week's JSONL. This appends rows with
`role` absent from `metadata` (only the seed rows carry
`role=baseline_seed`).

```bash
REPO="/c/Users/hp/OneDrive/240 - 项目/skill-evolution-studio"

# Programmatic: re-collect everything via telemetry.py and persist
python - <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, str(Path("novel-fusion/scripts/monitor").resolve()))
from baseline_setup import record
from telemetry import collect_all_metrics
repo = Path(".").resolve()
snap = collect_all_metrics(repo)
for name in ("patch_apply_latency_ms", "check_all_pass_rate",
             "manifest_schema_violation_count", "ai_tic_match_rate"):
    payload = snap.get(name, {})
    print(record(repo, name, payload.get("value"), {"phase": "P1W3", "raw": payload}))
PY

# CLI one-liner (per metric)
python novel-fusion/scripts/monitor/baseline_setup.py record \
    --repo-root . --metric patch_apply_latency_ms --value 12.3 --phase P1W3
```

The appended row shape:

```json
{
  "timestamp": "2026-07-03T22:00:00.123456Z",
  "metric": "patch_apply_latency_ms",
  "value": 12.3,
  "metadata": {"phase": "P1W3"}
}
```

## `daily_report()` — last 24 h

```bash
python novel-fusion/scripts/monitor/baseline_setup.py report --repo-root .
```

Sample output (after a 3-milestone run on 2026-07-03):

```json
{
  "generated_at": "2026-07-03T22:10:00.000Z",
  "lookback_hours": 24,
  "row_count": 12,
  "patch_apply_latency_ms": {
    "p50_ms": 12.4,
    "p95_ms": 14.1,
    "p99_ms": 14.7,
    "samples": 3
  },
  "check_all_pass_rate": {
    "average_pass_rate": 1.0,
    "samples": 3
  },
  "manifest_schema_violation_count": {
    "total_violations": 0,
    "samples": 3
  },
  "ai_tic_match_rate": {
    "average_hit_rate": 0.75,
    "samples": 3
  }
}
```

The function lives in `baseline_setup.py` and can also be imported
directly:

```python
from baseline_setup import daily_report
print(daily_report(Path(".").resolve()))
```

## `pain_grade()` — A/B/C deviation signal

```bash
python novel-fusion/scripts/monitor/baseline_setup.py grade --repo-root .
```

Returns the most-severe deviation of the **most recent** non-seed value
of each metric vs. its baseline seed value:

- **A (critical)** — any metric deviates > 50 % from baseline
- **B (warning)** — any metric deviates > 20 % from baseline
- **C (nominal)** — otherwise

Sample output:

```json
{
  "grade": "C",
  "thresholds": {"A": 0.5, "B": 0.2},
  "deltas": {
    "patch_apply_latency_ms": 0.0613,
    "check_all_pass_rate": 0.0,
    "manifest_schema_violation_count": 0.0,
    "ai_tic_match_rate": 0.0
  },
  "baseline": {
    "patch_apply_latency_ms": 12.3,
    "check_all_pass_rate": 1.0,
    "manifest_schema_violation_count": 0.0,
    "ai_tic_match_rate": 0.75
  },
  "current": {
    "patch_apply_latency_ms": 13.1,
    "check_all_pass_rate": 1.0,
    "manifest_schema_violation_count": 0.0,
    "ai_tic_match_rate": 0.75
  },
  "generated_at": "2026-07-03T22:11:00.000Z"
}
```

## 7-day trigger

ADR-0003 §11 trigger condition #2 requires 7 days of monitor baseline
with no P0/P1 risk signals before Phase 4-5 may begin. The 7-day
window is **forward-looking**: the seed run on 2026-07-03 establishes
W27 as day 0; day 7 lands at end of W28. The trigger fires when the
last **7 consecutive daily-report grades** are all `C`.

> Rule of thumb: a `B` or `A` grade in any of the 7 consecutive daily
> snapshots resets the clock. Only 7 consecutive `C` grades unlock
> Phase 4-5.

A simple shell loop to enforce the trigger after the seed lands:

```bash
REPO="/c/Users/hp/OneDrive/240 - 项目/skill-evolution-studio"
GRADES=$(for d in $(seq 0 6); do
  python "$REPO/novel-fusion/scripts/monitor/baseline_setup.py" grade \
    --repo-root "$REPO" | python -c "import json,sys; print(json.load(sys.stdin)['grade'])"
done)
echo "$GRADES" | grep -v -q '^C$' && echo "Phase 4-5 BLOCKED" || echo "Phase 4-5 UNLOCKED"
```

## Output format (matches parent-repo `evolution_log/*.jsonl`)

The monitor JSONL is a **sibling stream** to
`.workspaces/skill-evolution/evolution_log/<date>.jsonl` and uses the
same line-delimited JSON convention:

| Stream | Path | What it records |
|---|---|---|
| `evolution_log/<date>.thought.jsonl` | ADR-013 thought stream | A-grade cross-skill insights (out of scope here) |
| `evolution_log/<date>.fault.jsonl` | ADR-013 fault stream | B-grade per-skill faults (out of scope here) |
| `monitor/novel-fusion-baseline-<ISO_WEEK>.jsonl` | **this module** | 4-埋点 metric samples + pain-grade deltas |

The monitor stream does **not** write to `evolution_log/`; that is the
judge/analyzer's job once `pain_grade` is reported.

## Hard rules

- Do NOT call `record()` on `core_body` paths; the module does not
  write to project sources.
- Do NOT mutate `rules.json` from this script; thresholds
  (`PAIN_GRADE_A_DELTA`, `PAIN_GRADE_B_DELTA`) are hard-coded
  constants in `baseline_setup.py` to keep this layer zero-dep on
  `bus.py`. If/when rules.json drives these, change the constants to
  read from `bus.get("pain_grade.metric_deviation_A_pct", 0.50)`.
- Do NOT import this module from any test under `packages/*/tests/`.
  Phase 1-3 tests must remain 297/297 PASS without this dir on `sys.path`.
