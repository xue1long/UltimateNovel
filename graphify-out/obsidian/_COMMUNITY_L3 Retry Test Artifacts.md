---
type: community
cohesion: 0.21
members: 12
---

# L3 Retry Test Artifacts

**Cohesion:** 0.21 - loosely connected
**Members:** 12 nodes

## Members
- [[ADR-008 manual_evidence path B]] - document - docs/architecture/adr/ADR-008
- [[ApplyResult R3b sandbox patch apply]] - concept - test-runs/r3b-apply-sandbox/apply-result.json
- [[AuditRecord L3 retry timeline + quota impact + knowledge base update]] - concept - test-runs/l3-retry-v2/05-audit-record/audit-record.json
- [[ChangePlan L3 retry ai-video-pipeline absorption]] - concept - test-runs/l3-retry-v2/02-change-plan/change-plan.json
- [[ChangePlan R3b L4 refactor core_logic_fix]] - concept - test-runs/r3b-l4-refactor/01-change-plan/change-plan.json
- [[EvolveContext L3 retry monitor evolve 001]] - concept - test-runs/l3-retry-v2/01-evolve-context/evolve-context.json
- [[ExecuteResult L3 retry applied commit 4c73580]] - concept - test-runs/l3-retry-v2/04-execute-result/execute-result.json
- [[Fix Patch Python script for payload.patch rewriter]] - code - test-runs/l3-retry-v2/02-change-plan/fix_patch.py
- [[FixSummary pipelines.js duplicate export bug 75]] - concept - test-runs/pipelines-bug-fix/fix-summary.json
- [[JudgeResult L3 retry approved via MANUAL_EVIDENCE]] - concept - test-runs/l3-retry-v2/03-judge-result/judge-result.json
- [[ai-video-pipeline Skill_1]] - document - ai-video-pipeline/SKILL.md
- [[codex-storyboard Skill_1]] - document - plugins/codex-storyboard

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/L3_Retry_Test_Artifacts
SORT file.name ASC
```

## Connections to other communities
- 1 edge to [[_COMMUNITY_Factory Architecture ADRs]]

## Top bridge nodes
- [[ChangePlan L3 retry ai-video-pipeline absorption]] - degree 6, connects to 1 community