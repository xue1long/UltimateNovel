# Runbook · l3-commit-gate-slow.md

> **Applies to**: `SloL3CommitGateFastBurn` (P0), `SloL3CommitGateSlowBurn` (P1), `L3CommitTooSlow` (V1.9 baseline).
> **SLO source**: `observatory/slos.py::SLO_CATALOG.L3_COMMIT_GATE` (target 99% / ≤ 500 ms / 30 d).

---

## 1. Trigger condition

This runbook activates when **any** of the following fires:

- `SloL3CommitGateFastBurn` (P0 page) — p99 L3 commit latency > 500 ms over 14.4× for 1 h.
- `SloL3CommitGateSlowBurn` (P1 ticket) — same at 6× over 6 h.
- `L3CommitTooSlow` (V1.9 baseline) — p95 > 5 s for 10 m (this is a much looser catch; it's the legacy threshold; SLO rules are stricter).

The L3 commit gate is the hot path for every chapter commit — sustained
slowness here cascades into the publishing pipeline and the audit
emitter.

---

## 2. Diagnostic commands

### 2.1 Confirm the symptom

```promql
# p99 commit duration over the last 5m
histogram_quantile(0.99,
  sum by (le) (rate(l3_commit_duration_seconds_bucket[5m])))

# By outcome — separates success vs failure paths
histogram_quantile(0.99,
  sum by (outcome, le) (rate(l3_commit_duration_seconds_bucket[5m])))
```

### 2.2 Identify the stage bottleneck

The commit gate has three internal stages — `validate → persist_gate_state → commit`. The state-machine exposes per-stage metrics via:

```promql
sum(rate(workflow_commit_stage_duration_seconds_count[5m])) by (stage)
histogram_quantile(0.99, sum by (stage, le) (rate(workflow_commit_stage_duration_seconds_bucket[5m])))
```

If `persist_gate_state` is dominant, the problem is on the L2 (disk) side. If
`validate` dominates, the QualityGate (L5) has slowed.

### 2.3 L2 disk / atomic_write

```promql
# L2 persistence histogram — if this aligns with the L3 climb, disk is the bottleneck.
histogram_quantile(0.99, sum by (operation, le) (rate(l2_persistence_duration_seconds_bucket[5m])))
```

```bash
# state.json contention
ls -la .novel-fusion/state.json
# Count open file handles
lsof .novel-fusion/state.json 2>/dev/null | wc -l
```

### 2.4 Quality-gate (L5) latency cross-check

```promql
sum(rate(quality_gate_verdicts_total[5m]))
histogram_quantile(0.95, sum by (dimension, le) (rate(quality_gate_evaluation_duration_seconds_bucket[5m])))
```

If L5 is also slow (typically `dimension="narrative-progress"`), the
QualityGate evaluator is the bottleneck — escalate to the
quality-gate package owners.

---

## 3. Common root causes (rank-ordered)

1. **`state.json` lock contention.** The L3 commit gate takes a per-project write lock on the state file. Simultaneous commits to the same project serialise. Symptom: `workflow_commit_stage_duration_seconds{stage="persist_gate_state"}` p99 > 200 ms.
2. **L2 disk pressure.** `l2_persistence_duration_seconds{operation="write"}` p99 > 100 ms.
3. **QualityGate evaluator regression.** A rule-linter iteration that doubled the regex set pushes the `validate` stage from ~30 ms to > 500 ms.
4. **Workflow state-machine complexity.** A novel with deeply nested nodes (> 10 levels) increases stage validation linearly. Symptom: per-project climb.
5. **`core_body_audit_violations_total` lock** — the pre-write hook synchronously checks for `core_body` (V0 invariant); high-volume audit writes slow the commit gate's audit emitter.
6. **V1.7 audit emitter SQLite WAL contention.** AuditStore serialises on `BEGIN IMMEDIATE`; a burst of chapter commits queues all commits behind the audit writer.

---

## 4. Step-by-step remediation

### 4.1 Fast path (P0 page)

1. Run §2.1 first; confirm the L3 climb.
2. Run §2.2 to identify the dominant stage.
3. **If `persist_gate_state` is dominant (§3.1, §3.2)**:
   - Look at `l2_persistence_duration_seconds` p99.
   - If disk is saturated: move `.novel-fusion/state.json` to a dedicated volume (e.g. tmpfs-backed or NVMe SSD-backed) and reduce fsync frequency.
   - If lock contention: enable per-project staging; commit writers serialize per-project not globally.
4. **If `validate` is dominant (§3.3)**: temporarily bump the `rule-linter` regex-set timeout (configurable via `rules.json`); file a follow-up to profile the regex hot-path.
5. **If `commit` itself is dominant (§3.4, §3.5)**: the L3 adapter may have a recursive lock — restart with `WORKFLOW_DEBUG_LOCKS=1`.
6. **If still degraded after 15 minutes**: escalate per §5.

### 4.2 Slow path (P1 ticket)

Repeat §2 every 15 m. The slow-burn rule exhausts ~50% of the 30d
budget in 6 h; track budget consumption in the SLO Overview dashboard.

### 4.3 Audit emitter contention (§3.6)

1. Confirm SQLite WAL is on:

   ```bash
   sqlite3 ~/.novel-fusion/audit.db 'PRAGMA journal_mode=WAL'
   ```

2. If WAL is off, see `R-WEB-V21-001` mitigation. If WAL is on but `PRAGMA busy_timeout` is short, bump to 5 s.

---

## 5. Escalation path

| Tier | When to escalate | Owner |
|---|---|---|
| L1 | Initial P0 | On-call |
| L2 | After 15 m | Workflow-engine lead |
| L3 | After 30 m | Platform engineering manager |
| L4 | After 2 h | Engineering director |

---

## 6. Related references

- ADR-0022 §6 (workflow state machine).
- ADR-0026 §3.1 (L3 commit metrics).
- ADR-0017 §4 (L2 atomic_write protocol).
- `/dashboards/slo-overview.json` panel 4.
- `/dashboards/novel-fusion-overview.json` panel "L3 commit duration p95".
