---
type: community
cohesion: 0.09
members: 39
---

# Architecture Decision Records

**Cohesion:** 0.09 - loosely connected
**Members:** 39 nodes

## Members
- [[11-State Machine]] - document - docs/CLAUDE-CODE-ADAPTATION.md
- [[5 Agent Role Spec (V0 Source)]] - document - docs/V0-source-spec.txt
- [[ADR Template 000]] - document - docs/architecture/adr/000-adr-template.md
- [[ADR-001 Three Powers Separation]] - document - README.md
- [[ADR-002 Rules JSON as Only Source of Truth]] - document - README.md
- [[ADR-003 11 State Machine No Skip]] - document - README.md
- [[ADR-004 Proactivity Individual Layer]] - document - README.md
- [[ADR-005 Graphify Advisory Only]] - document - README.md
- [[ADR-006 L3 Async Shadow Mode]] - document - README.md
- [[Archive Wakeup Flow]] - document - agents/skill-evolution-monitor/agent.md
- [[Centralized Message Bus]] - document - docs/V2-production-spec.md
- [[ChangePlan Module]] - document - agents/skill-evolution-analyzer/agent.md
- [[Claude Code Subagent Adaptation Design]] - document - docs/CLAUDE-CODE-ADAPTATION.md
- [[EvolveContext]] - document - agents/skill-evolution-monitor/agent.md
- [[Factory Convention V1.1]] - document - docs/FACTORY-CONVENTION.md
- [[Factory Paths Constants Module]] - document - docs/FACTORY-CONVENTION.md
- [[Fix Plan V1.1.1]] - document - docs/FIX-PLAN-V1.1.1.md
- [[Graphify Data Layer (L1)]] - document - README.md
- [[Graphify Knowledge Graph Builder]] - concept - .claude/skills/graphify/SKILL.md
- [[JudgeResult Schema]] - document - agents/skill-evolution-judge/agent.md
- [[Knowledge Base 4-Layer Structure]] - document - docs/FACTORY-CONVENTION.md
- [[Meta-Skill V1.1 Production Spec]] - document - docs/V2-production-spec.md
- [[Proactivity Individual Behavior Layer (L3)]] - document - README.md
- [[Skill Evolution Analyzer]] - concept - agents/skill-evolution-analyzer/agent.md
- [[Skill Evolution Auditor]] - concept - agents/skill-evolution-auditor/agent.md
- [[Skill Evolution Executor]] - concept - agents/skill-evolution-executor/agent.md
- [[Skill Evolution Judge]] - concept - agents/skill-evolution-judge/agent.md
- [[Skill Evolution Monitor]] - concept - agents/skill-evolution-monitor/agent.md
- [[Skill Evolution Studio (CLAUDE.md)]] - document - CLAUDE.md
- [[Skill Evolution Studio README]] - document - README.md
- [[check_all.py Runner (1515 PASS)]] - document - CLAUDE.md
- [[core_body (Protected Section)]] - document - agents/skill-evolution-executor/agent.md
- [[evolution_log Dual-Track (thoughtfault)]] - document - docs/FACTORY-CONVENTION.md
- [[pain_grade ABC Classification (ADR-014)]] - document - docs/FACTORY-CONVENTION.md
- [[pre_write_hook.py_1]] - document - docs/CLAUDE-CODE-ADAPTATION.md
- [[preflight_plan (Judge Planner)]] - document - docs/FACTORY-CONVENTION.md
- [[rules.json (Single Source of Truth)]] - document - CLAUDE.md
- [[skill_repo Four-Level Directory]] - document - docs/FACTORY-CONVENTION.md
- [[workflow_config Schema]] - document - docs/FACTORY-CONVENTION.md

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Architecture_Decision_Records
SORT file.name ASC
```
