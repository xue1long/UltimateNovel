---
type: community
cohesion: 0.18
members: 31
---

# Agent Specs & Runbooks

**Cohesion:** 0.18 - loosely connected
**Members:** 31 nodes

## Members
- [[Acceptance Criteria V2 Go-Live Gate]] - concept - shared/ACCEPTANCE-CRITERIA.md
- [[Deploy Business Skills Script]] - code - scripts/deploy-business-skills.md
- [[Evolution Log (thought.jsonl  fault.jsonl)]] - concept - shared/contracts
- [[Executor Fallback Patch Rewriter Contract]] - concept - shared/executor.fallback_patch_rewriter.md
- [[Executor Sandbox SOP Contract]] - concept - shared/executor.sandbox_sop.md
- [[Fusion Task Lifecycle Runbook_1]] - concept - docs/runbooks/fusion-task-lifecycle.md
- [[Graphify Integration Convention]] - concept - shared/GRAPHIFY-CONVENTION.md
- [[Judge Planner Stage Runbook (preflight_plan)]] - concept - docs/runbooks/judge-planner-stage.md
- [[JudgeResult Schema Contract]] - concept - shared/JudgeResult.schema.md
- [[Knowledge Base Bootstrap Runbook]] - concept - docs/runbooks/knowledge-bootstrap.md
- [[L4 Manual Review Runbook]] - concept - docs/runbooks/l4-manual-review.md
- [[Message Bus Centralized Contract]] - concept - shared/MESSAGE-BUS.md
- [[Pain Grade ABC Triage Runbook]] - concept - docs/runbooks/pain-grade-triage.md
- [[Quarterly Stop Loss Runbook]] - concept - docs/runbooks/quarterly-stop-loss.md
- [[Refine Task Lifecycle Runbook_1]] - concept - docs/runbooks/refine-task-lifecycle.md
- [[Rule File Convention (rules.json)]] - concept - shared/RULE-FILE-CONVENTION.md
- [[Skill Auto-Archive Operational Runbook]] - concept - docs/runbooks/skill-auto-archive.md
- [[Skill Evolution Studio E2E Pipeline Plan]] - code - plans/skill-evolution-e2e.plan.yaml
- [[Task Message Schema Contract (6 modules)]] - concept - shared/TASK-MESSAGE-SCHEMA.md
- [[Test and Evaluate Failure Runbook (§8 acceptance_verify)]] - concept - docs/runbooks/test-and-evaluate-failure.md
- [[Workflow 5-Agent Orchestration Contract]] - concept - shared/WORKFLOW.md
- [[Workflow Builder Lifecycle Runbook_1]] - concept - docs/runbooks/workflow-builder-lifecycle.md
- [[skill-evolution-analyzer Agent_1]] - concept - shared/contracts
- [[skill-evolution-auditor Agent_1]] - concept - shared/contracts
- [[skill-evolution-executor Agent_1]] - concept - shared/contracts
- [[skill-evolution-fusion Agent_1]] - concept - shared/contracts
- [[skill-evolution-judge Agent_1]] - concept - shared/contracts
- [[skill-evolution-monitor Agent_1]] - concept - shared/contracts
- [[skill-evolution-refine Agent_1]] - concept - shared/contracts
- [[skill-evolution-workflow Agent_1]] - concept - shared/contracts
- [[skill_registry L1 Knowledge Base]] - concept - shared/contracts

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Agent_Specs__Runbooks
SORT file.name ASC
```
