---
type: community
cohesion: 0.21
members: 12
---

# Factory 7-Role Enum

**Cohesion:** 0.21 - loosely connected
**Members:** 12 nodes

## Members
- [[ADR-009 Evolution Factory Mounting_1]] - concept - docs/architecture/adr/009-evolution-factory-mounting.md
- [[ADR-010 Factory 6-Module Reuse]] - concept - docs/architecture/adr/010-factory-6-module-reuse.md
- [[ADR-015 judge_agent Planner Stage]] - concept - docs/architecture/adr/015-judge-planner-mode.md
- [[Factory 7 Roles (MasterRefineFusionWorkflowTest-EvaluateWarehouseMonitor-Feedback)]] - concept - docs/architecture/adr/009-evolution-factory-mounting.md
- [[Factory Onboarding Rollback Path]] - concept - docs/runbooks/evolution-factory-onboarding.md
- [[JudgeResult.preflight_plan Optional Field]] - concept - docs/architecture/adr/015-judge-planner-mode.md
- [[MODULE_OWNER frozenset (Multi-owner)]] - concept - docs/architecture/adr/010-factory-6-module-reuse.md
- [[PreflightPlan Schema (stepsgatesrollback)]] - concept - docs/architecture/adr/015-judge-planner-mode.md
- [[V1.1 Factory Onboarding Runbook]] - concept - docs/runbooks/evolution-factory-onboarding.md
- [[VALID_OPERATORS Extension (refinefusionworkflow_builder_agent)]] - concept - docs/architecture/adr/010-factory-6-module-reuse.md
- [[factory_kind enum (painrefinefusionworkflowfeedback)]] - concept - docs/architecture/adr/009-evolution-factory-mounting.md
- [[judge_result.evaluation_report Subfield]] - concept - docs/architecture/adr/010-factory-6-module-reuse.md

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Factory_7-Role_Enum
SORT file.name ASC
```

## Connections to other communities
- 5 edges to [[_COMMUNITY_11-State Machine ADR]]
- 5 edges to [[_COMMUNITY_Knowledge Base 3-Layer]]
- 5 edges to [[_COMMUNITY_Factory Metadata Schema]]
- 3 edges to [[_COMMUNITY_Three Powers Separation ADR]]
- 3 edges to [[_COMMUNITY_Evolution Log Dual-Track]]

## Top bridge nodes
- [[ADR-009 Evolution Factory Mounting_1]] - degree 13, connects to 5 communities
- [[ADR-010 Factory 6-Module Reuse]] - degree 11, connects to 3 communities
- [[ADR-015 judge_agent Planner Stage]] - degree 9, connects to 3 communities
- [[V1.1 Factory Onboarding Runbook]] - degree 6, connects to 2 communities