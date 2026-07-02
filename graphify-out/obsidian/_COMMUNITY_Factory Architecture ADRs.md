---
type: community
cohesion: 0.11
members: 25
---

# Factory Architecture ADRs

**Cohesion:** 0.11 - loosely connected
**Members:** 25 nodes

## Members
- [[ADR-009 evolution factory mounting]] - document - docs/architecture/adr/009-evolution-factory-mounting.md
- [[ADR-010 factory 6 module reuse]] - document - docs/architecture/adr/010-factory-6-module-reuse.md
- [[ADR-011 skill repo three-tier layout]] - document - docs/architecture/adr/011-skill-repo-three-tier-layout.md
- [[ADR-015 Judge Planner Stage]] - document - docs/architecture/adr/ADR-015
- [[Evolution Factory Onboarding Runbook]] - document - docs/runbooks/evolution-factory-onboarding.md
- [[Factory Convention FACTORY-CONVENTION]] - document - docs/FACTORY-CONVENTION.md
- [[Fusion Task Lifecycle Runbook]] - document - docs/runbooks/fusion-task-lifecycle.md
- [[Fusion e2e smoke test V1.1]] - code - test-runs/v11-factory-smoke/fusion/run.py
- [[JudgeResult Schema v1.0.0]] - document - shared/JudgeResult.schema.md
- [[Knowledge Bootstrap e2e smoke test V1.1]] - code - test-runs/v11-factory-smoke/knowledge_bootstrap/run.py
- [[Message Bus Interface MESSAGE-BUS]] - document - shared/MESSAGE-BUS.md
- [[Refine Task Lifecycle Runbook]] - document - docs/runbooks/refine-task-lifecycle.md
- [[Refine e2e smoke test V1.1]] - code - test-runs/v11-factory-smoke/refine/run.py
- [[Task Message Schema TASK-MESSAGE-SCHEMA]] - document - shared/TASK-MESSAGE-SCHEMA.md
- [[Workflow Builder Lifecycle Runbook]] - document - docs/runbooks/workflow-builder-lifecycle.md
- [[Workflow e2e smoke test V1.1]] - code - test-runs/v11-factory-smoke/workflow/run.py
- [[skill-evolution-analyzer Agent]] - concept - .claude/agents/skill-evolution-analyzer.md
- [[skill-evolution-auditor Agent]] - concept - .claude/agents/skill-evolution-auditor.md
- [[skill-evolution-executor Agent]] - concept - .claude/agents/skill-evolution-executor.md
- [[skill-evolution-fusion Agent]] - concept - .claude/agents/skill-evolution-fusion.md
- [[skill-evolution-judge Agent]] - concept - .claude/agents/skill-evolution-judge.md
- [[skill-evolution-monitor Agent]] - concept - .claude/agents/skill-evolution-monitor.md
- [[skill-evolution-orchestrator Agent]] - concept - .claude/agents/skill-evolution-orchestrator.md
- [[skill-evolution-refine Agent]] - concept - .claude/agents/skill-evolution-refine.md
- [[skill-evolution-workflow Agent]] - concept - .claude/agents/skill-evolution-workflow.md

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Factory_Architecture_ADRs
SORT file.name ASC
```

## Connections to other communities
- 1 edge to [[_COMMUNITY_L3 Retry Test Artifacts]]

## Top bridge nodes
- [[JudgeResult Schema v1.0.0]] - degree 2, connects to 1 community