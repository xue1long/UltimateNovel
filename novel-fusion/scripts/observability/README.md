# Observability · Monitor Telemetry

Phase 1 W1 — Task A4 of the novel-fusion factory mount.

## 1. Purpose

Wire the 4 monitor telemetry metrics agreed in the V1.2 decision vote so the
monitor subagent can report on factory health. Required for the Phase 1 W4
checkpoint.

| Metric | Source | SLO target |
|---|---|---|
| `patch_apply_latency_ms` | `docs/rules-json-patch/apply_patch.py` | p99 < 5000 ms |
| `check_all_pass_rate` | parent repo `scripts/check_all.py` | 20 / 20 baseline |
| `manifest_schema_violation_count` | `novel-fusion/scripts/check_fusion_manifest.py` | == 0 |
| `ai_tic_match_rate` | `tests/fixtures/sample_chapter.md` against `docs/ai-tic-unified-rule-table.md` | > 0.50 |

## 2. Usage

```bash
cd "/c/Users/HP/OneDrive/240 - 项目/skill-evolution-studio"
PYTHONIOENCODING=utf-8 python novel-fusion/scripts/observability/telemetry.py .
```

Returns a JSON object on stdout with the 4 metrics + a `collected_at`
timestamp. Each metric is a dict — `{"value": <X>, ...}` on success or
`{"value": null, "error": "..."}` when the upstream file/script is missing.

Programmatic call:

```python
from pathlib import Path
from novel_fusion.scripts.observability.telemetry import collect_all_metrics
print(collect_all_metrics(Path(".")))
```

## 3. SLO baselines (draft)

- **patch_apply_latency_ms**: p99 < 5000 ms. The probe runs a no-arg subprocess
  of `apply_patch.py`; if the script returns 0/1 quickly, the metric is the
  wall-clock time observed.
- **check_all_pass_rate**: 20 / 20 at the parent-repo level. The metric
  stringifies to `"20/20"` and exposes a `rate` field.
- **manifest_schema_violation_count**: 0 (string `"0"`). Exit codes 3/4/5/6
  carry the offending rule (`R1`/`R3`/`R5`/`R8`).
- **ai_tic_match_rate**: > 0.50. Phase 1 W1 only probes 4 mechanical rules;
  see §4.

## 4. Future work · Phase 2 W6

`ai_tic_match_rate` is currently a stub — it counts regex matches for 4
triggers in the sample chapter. Phase 2 W6 will replace this with a real
matcher that drives all 59 rules (26 HARD, 31 SOFT, 2 INFO) and uses the
LLM judge for the SOFT subset. The stub keeps the contract stable so callers
do not have to change when the real matcher lands.
