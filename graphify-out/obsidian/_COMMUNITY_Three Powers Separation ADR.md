---
type: community
cohesion: 0.31
members: 9
---

# Three Powers Separation ADR

**Cohesion:** 0.31 - loosely connected
**Members:** 9 nodes

## Members
- [[ADR-001 Three Powers Separation_1]] - concept - docs/architecture/adr/001-three-powers-separation.md
- [[ADR-004 Proactivity as Individual Layer]] - concept - docs/architecture/adr/004-proactivity-as-individual-layer.md
- [[Analyzer Agent]] - concept - docs/architecture/adr/001-three-powers-separation.md
- [[Auditor Agent (Supervision Power)]] - concept - docs/architecture/adr/001-three-powers-separation.md
- [[DOSUGGESTASKNEVER Behavior Levels]] - concept - docs/architecture/adr/004-proactivity-as-individual-layer.md
- [[Executor Agent (Execution Power)]] - concept - docs/architecture/adr/001-three-powers-separation.md
- [[Judge Agent (Decision Power)]] - concept - docs/architecture/adr/001-three-powers-separation.md
- [[Monitor Agent]] - concept - docs/architecture/adr/001-three-powers-separation.md
- [[Permission Matrix DOSUGGESTASKNEVER]] - concept - docs/architecture/adr/001-three-powers-separation.md

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Three_Powers_Separation_ADR
SORT file.name ASC
```

## Connections to other communities
- 5 edges to [[_COMMUNITY_11-State Machine ADR]]
- 3 edges to [[_COMMUNITY_Factory 7-Role Enum]]
- 2 edges to [[_COMMUNITY_Knowledge Base 3-Layer]]

## Top bridge nodes
- [[ADR-001 Three Powers Separation_1]] - degree 15, connects to 3 communities
- [[Judge Agent (Decision Power)]] - degree 4, connects to 1 community
- [[ADR-004 Proactivity as Individual Layer]] - degree 3, connects to 1 community