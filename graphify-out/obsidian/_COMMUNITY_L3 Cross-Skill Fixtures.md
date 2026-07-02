---
type: community
cohesion: 0.18
members: 13
---

# L3 Cross-Skill Fixtures

**Cohesion:** 0.18 - loosely connected
**Members:** 13 nodes

## Members
- [[AI-Video-Pipeline Skill]] - document - test-runs/l3-cross-skill-absorb/02-change-plan/change-plan.json
- [[Codex-Storyboard Skill]] - document - test-runs/l1-smoke-test/01-evolve-context/evolve-context.json
- [[L1 Audit Record Fixture]] - concept - test-runs/l1-smoke-test/05-audit-record/audit-record.json
- [[L1 Change Plan Fixture]] - concept - test-runs/l1-smoke-test/02-change-plan/change-plan.json
- [[L1 Evolve Context Fixture]] - concept - test-runs/l1-smoke-test/01-evolve-context/evolve-context.json
- [[L1 Execute Result Fixture]] - concept - test-runs/l1-smoke-test/04-execute-result/execute-result.json
- [[L1 Judge Result Fixture]] - concept - test-runs/l1-smoke-test/03-judge-result/judge-result.json
- [[L3 Admission Gate (4 Sub-Criteria)]] - document - test-runs/l3-cross-skill-absorb/03-judge-result/judge-result.json
- [[L3 Audit Record Fixture]] - concept - test-runs/l3-cross-skill-absorb/05-audit-record/audit-record.json
- [[L3 Change Plan Fixture (Cross-Skill)]] - concept - test-runs/l3-cross-skill-absorb/02-change-plan/change-plan.json
- [[L3 Evolve Context Fixture]] - concept - test-runs/l3-cross-skill-absorb/01-evolve-context/evolve-context.json
- [[L3 Execute Result Fixture (No-Op)]] - concept - test-runs/l3-cross-skill-absorb/04-execute-result/execute-result.json
- [[L3 Judge Result Fixture (Rejected)]] - concept - test-runs/l3-cross-skill-absorb/03-judge-result/judge-result.json

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/L3_Cross-Skill_Fixtures
SORT file.name ASC
```
