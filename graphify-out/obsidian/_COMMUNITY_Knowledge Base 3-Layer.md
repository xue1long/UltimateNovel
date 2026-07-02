---
type: community
cohesion: 0.27
members: 10
---

# Knowledge Base 3-Layer

**Cohesion:** 0.27 - loosely connected
**Members:** 10 nodes

## Members
- [[3-Layer Architecture (DataCollaborationBehavior)]] - concept - docs/architecture/adr/005-graphify-as-advisory-only.md
- [[ADR-005 Graphify as Advisory Only]] - concept - docs/architecture/adr/005-graphify-as-advisory-only.md
- [[ADR-012 Knowledge Base Architecture]] - concept - docs/architecture/adr/012-knowledge-base-architecture.md
- [[Embedding Rebuild Runbook]] - concept - docs/runbooks/embedding-rebuild.md
- [[L2 vector_indexskill_id.vec (faisschroma)]] - concept - docs/architecture/adr/012-knowledge-base-architecture.md
- [[L3 graph-cachegraph.json (Graphify)]] - concept - docs/architecture/adr/012-knowledge-base-architecture.md
- [[L4 fulltext_indexinverted.json (Ripgrep Fallback)]] - concept - docs/architecture/adr/012-knowledge-base-architecture.md
- [[LLM Backend Hard Constraint (ollamaclaude-cli Only)]] - concept - docs/architecture/adr/012-knowledge-base-architecture.md
- [[Performance Baseline by Skill Count]] - concept - docs/runbooks/embedding-rebuild.md
- [[embedding_rebuild.py with --backend ollamaclaude-cli]] - concept - docs/runbooks/embedding-rebuild.md

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Knowledge_Base_3-Layer
SORT file.name ASC
```

## Connections to other communities
- 5 edges to [[_COMMUNITY_Factory 7-Role Enum]]
- 4 edges to [[_COMMUNITY_Factory Metadata Schema]]
- 2 edges to [[_COMMUNITY_Three Powers Separation ADR]]
- 2 edges to [[_COMMUNITY_11-State Machine ADR]]
- 1 edge to [[_COMMUNITY_Evolution Log Dual-Track]]

## Top bridge nodes
- [[ADR-012 Knowledge Base Architecture]] - degree 14, connects to 4 communities
- [[ADR-005 Graphify as Advisory Only]] - degree 9, connects to 4 communities