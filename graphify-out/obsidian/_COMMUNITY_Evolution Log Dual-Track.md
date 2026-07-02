---
type: community
cohesion: 0.23
members: 13
---

# Evolution Log Dual-Track

**Cohesion:** 0.23 - loosely connected
**Members:** 13 nodes

## Members
- [[date.fault.jsonl (FailuresRegressionsBreakers)]] - concept - docs/architecture/adr/013-evolution-log-dual-track.md
- [[date.thought.jsonl (PlanningReasoningAnnotations)]] - concept - docs/architecture/adr/013-evolution-log-dual-track.md
- [[ADR-013 evolution_log Dual Track]] - concept - docs/architecture/adr/013-evolution-log-dual-track.md
- [[ADR-014 pain_grade Grading]] - concept - docs/architecture/adr/014-pain-grade-grading.md
- [[Legacy Grace Period (2026-07-01 to 2026-08-01)]] - concept - docs/architecture/adr/013-evolution-log-dual-track.md
- [[Write Semantics (faultthought) Event Mapping]] - concept - docs/runbooks/evolution-log-rotation.md
- [[evolution_log Rotation Runbook]] - concept - docs/runbooks/evolution-log-rotation.md
- [[feedback_severity Field (Subjective User Severity)]] - concept - docs/architecture/adr/014-pain-grade-grading.md
- [[get_evolution_log_path_for_track Helper]] - concept - docs/architecture/adr/013-evolution-log-dual-track.md
- [[migrate_evolution_log_v11.py_1]] - concept - docs/runbooks/evolution-log-rotation.md
- [[pain_grade A (Cross-skill Root Cause)]] - concept - docs/architecture/adr/014-pain-grade-grading.md
- [[pain_grade B (Single Skill)]] - concept - docs/architecture/adr/014-pain-grade-grading.md
- [[pain_grade C (Transient Noise, No Log)]] - concept - docs/architecture/adr/014-pain-grade-grading.md

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Evolution_Log_Dual-Track
SORT file.name ASC
```

## Connections to other communities
- 3 edges to [[_COMMUNITY_Factory 7-Role Enum]]
- 3 edges to [[_COMMUNITY_Factory Metadata Schema]]
- 1 edge to [[_COMMUNITY_11-State Machine ADR]]
- 1 edge to [[_COMMUNITY_Knowledge Base 3-Layer]]

## Top bridge nodes
- [[ADR-013 evolution_log Dual Track]] - degree 11, connects to 3 communities
- [[ADR-014 pain_grade Grading]] - degree 9, connects to 3 communities