---
type: community
cohesion: 0.17
members: 17
---

# 11-State Machine ADR

**Cohesion:** 0.17 - loosely connected
**Members:** 17 nodes

## Members
- [[11 States (INITMONITOREDANALYZEDJUDGEDEXECUTINGL3_CANARYAUDITEDDONEFROZENREJECTED)]] - concept - docs/architecture/adr/003-11-state-machine-no-skip.md
- [[9 Required Blocks in rules.json]] - concept - docs/architecture/adr/002-rules-json-as-only-source-of-truth.md
- [[ADR-002 rules.json as Only Source of Truth]] - concept - docs/architecture/adr/002-rules-json-as-only-source-of-truth.md
- [[ADR-003 11 State Machine (No Skip)]] - concept - docs/architecture/adr/003-11-state-machine-no-skip.md
- [[ADR-006 Async L3 Shadow Mode]] - concept - docs/architecture/adr/006-async-l3-shadow-mode.md
- [[ADR-007 force_trigger Scope]] - concept - docs/architecture/adr/007-force-trigger-scope.md
- [[ADR-008 Static Markdown L3 Admission]] - concept - docs/architecture/adr/008-static-md-l3-admission.md
- [[Circuit Breaker Triggered Runbook]] - concept - docs/runbooks/circuit-breaker-triggered.md
- [[FROZEN State via circuit_breaker]] - concept - docs/runbooks/circuit-breaker-triggered.md
- [[L3_CANARY Subtask (Async, Independent task_id)]] - concept - docs/architecture/adr/006-async-l3-shadow-mode.md
- [[Path A Wrap as Callable Skill]] - concept - docs/architecture/adr/008-static-md-l3-admission.md
- [[Path B manual_evidence with MANUAL_EVIDENCE Tag]] - concept - docs/architecture/adr/008-static-md-l3-admission.md
- [[Path C Downgrade to L4 core_logic_fix]] - concept - docs/architecture/adr/008-static-md-l3-admission.md
- [[Runbooks Index]] - concept - docs/runbooks/README.md
- [[Scenes A-F (RulesSkillExecutorJudgeMonitorInfra)]] - concept - docs/runbooks/circuit-breaker-triggered.md
- [[Seven Check Gates (pain_triggerskill_permissionglobal_quotalevel_judgmentl1_param_deltal3_admissioncircuit_breaker)]] - concept - docs/architecture/adr/007-force-trigger-scope.md
- [[l3_admission 4 Fields (success_ratesample_sizestability_hourssimilarity)]] - concept - docs/architecture/adr/007-force-trigger-scope.md

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/11-State_Machine_ADR
SORT file.name ASC
```

## Connections to other communities
- 5 edges to [[_COMMUNITY_Three Powers Separation ADR]]
- 5 edges to [[_COMMUNITY_Factory 7-Role Enum]]
- 2 edges to [[_COMMUNITY_Knowledge Base 3-Layer]]
- 1 edge to [[_COMMUNITY_Evolution Log Dual-Track]]
- 1 edge to [[_COMMUNITY_Factory Metadata Schema]]

## Top bridge nodes
- [[ADR-002 rules.json as Only Source of Truth]] - degree 12, connects to 4 communities
- [[ADR-003 11 State Machine (No Skip)]] - degree 7, connects to 2 communities
- [[ADR-007 force_trigger Scope]] - degree 7, connects to 1 community
- [[ADR-008 Static Markdown L3 Admission]] - degree 7, connects to 1 community
- [[Circuit Breaker Triggered Runbook]] - degree 6, connects to 1 community