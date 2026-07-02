---
type: community
cohesion: 0.09
members: 24
---

# L1 Smoke Test Reports

**Cohesion:** 0.09 - loosely connected
**Members:** 24 nodes

## Members
- [[L1 Smoke Pain Grade Observation]] - document - test-runs/l1-smoke-test/03-judge-result/judge-report.md
- [[L1 Smoke Test Audit Stage]] - concept - test-runs/l1-smoke-test/05-audit-record/auditor-report.md
- [[L1 Smoke Test Auditor Report]] - concept - test-runs/l1-smoke-test/05-audit-record/auditor-report.md
- [[L1 Smoke Test Cleanup Report]] - concept - test-runs/l1-smoke-test/cleanup-report.md
- [[L1 Smoke Test Execute Stage]] - concept - test-runs/l1-smoke-test/04-execute-result/executor-report.md
- [[L1 Smoke Test Executor Report]] - concept - test-runs/l1-smoke-test/04-execute-result/executor-report.md
- [[L1 Smoke Test Judge Report]] - concept - test-runs/l1-smoke-test/03-judge-result/judge-report.md
- [[L1 Smoke Test Judge Stage]] - concept - test-runs/l1-smoke-test/03-judge-result/judge-report.md
- [[L3 Cross-Skill Absorb Auditor Report]] - concept - test-runs/l3-cross-skill-absorb/05-audit-record/auditor-report.md
- [[L3 Cross-Skill Absorb Change Plan Manifest]] - concept - test-runs/l3-cross-skill-absorb/02-change-plan/manifest.md
- [[L3 Cross-Skill Absorb Change-Plan Stage]] - concept - test-runs/l3-cross-skill-absorb/02-change-plan/manifest.md
- [[L3 Cross-Skill Absorb Evolve-Context Stage]] - concept - test-runs/l3-cross-skill-absorb/01-evolve-context/monitor-report.md
- [[L3 Cross-Skill Absorb Executor Report]] - concept - test-runs/l3-cross-skill-absorb/04-execute-result/executor-report.md
- [[L3 Cross-Skill Absorb Judge Report]] - concept - test-runs/l3-cross-skill-absorb/03-judge-result/judge-report.md
- [[L3 Cross-Skill Absorb Monitor Report]] - concept - test-runs/l3-cross-skill-absorb/01-evolve-context/monitor-report.md
- [[L3 Cross-Skill Absorb Pain Grade Observation]] - document - test-runs/l3-cross-skill-absorb/03-judge-result/judge-report.md
- [[L3 Cross-Skill Absorb Test Summary]] - concept - test-runs/l3-cross-skill-absorb/00-TEST-SUMMARY.md
- [[L3 Retry V2 Auditor Report]] - concept - test-runs/l3-retry-v2/05-audit-record/auditor-report.md
- [[L3 Retry V2 Change Plan Manifest]] - concept - test-runs/l3-retry-v2/02-change-plan/manifest.md
- [[L3 Retry V2 Change-Plan Stage]] - concept - test-runs/l3-retry-v2/02-change-plan/manifest.md
- [[L3 Retry V2 Executor Report]] - concept - test-runs/l3-retry-v2/04-execute-result/executor-report.md
- [[L3 Retry V2 Judge Report]] - concept - test-runs/l3-retry-v2/03-judge-result/judge-report.md
- [[L3 Retry V2 Pain Grade Observation]] - document - test-runs/l3-retry-v2/03-judge-result/judge-report.md
- [[Pipelines Bug Fix Report]] - concept - test-runs/pipelines-bug-fix/fix-report.md

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/L1_Smoke_Test_Reports
SORT file.name ASC
```
