---
type: community
cohesion: 0.21
members: 13
---

# Factory Metadata Schema

**Cohesion:** 0.21 - loosely connected
**Members:** 13 nodes

## Members
- [[ADR-011 Skill Repo Three-Tier Layout_1]] - concept - docs/architecture/adr/011-skill-repo-three-tier-layout.md
- [[ADR-016 auto_archive + Credit Decay]] - concept - docs/architecture/adr/016-auto-archive-credit-decay.md
- [[Dual Lock Mechanism (Global + Skill + seq)]] - concept - docs/architecture/adr/016-auto-archive-credit-decay.md
- [[L1 skill_registryskill_id.json (Structured)]] - concept - docs/architecture/adr/012-knowledge-base-architecture.md
- [[archive_metadata.json 10 Fields]] - concept - docs/architecture/adr/016-auto-archive-credit-decay.md
- [[change_plan.factory_metadata Subfield]] - concept - docs/architecture/adr/010-factory-6-module-reuse.md
- [[factory_paths.py ensure-dirs (13 dirs)]] - concept - docs/runbooks/evolution-factory-onboarding.md
- [[pre_write_hook ALLOWED_WRITE_PREFIXES]] - concept - docs/architecture/adr/011-skill-repo-three-tier-layout.md
- [[rules.json auto_archive Block]] - concept - docs/architecture/adr/016-auto-archive-credit-decay.md
- [[skill_repo_deprecatedskill_iddate_NN]] - concept - docs/architecture/adr/016-auto-archive-credit-decay.md
- [[skill_repofusedmerged_skill_idtask_id (Append-only)]] - concept - docs/architecture/adr/011-skill-repo-three-tier-layout.md
- [[skill_repoiterationsskill_idtask_id (Append-only)]] - concept - docs/architecture/adr/011-skill-repo-three-tier-layout.md
- [[skill_reporaw (Baseline Read-only)]] - concept - docs/architecture/adr/011-skill-repo-three-tier-layout.md

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Factory_Metadata_Schema
SORT file.name ASC
```

## Connections to other communities
- 5 edges to [[_COMMUNITY_Factory 7-Role Enum]]
- 4 edges to [[_COMMUNITY_Knowledge Base 3-Layer]]
- 3 edges to [[_COMMUNITY_Evolution Log Dual-Track]]
- 1 edge to [[_COMMUNITY_11-State Machine ADR]]

## Top bridge nodes
- [[ADR-011 Skill Repo Three-Tier Layout_1]] - degree 11, connects to 3 communities
- [[ADR-016 auto_archive + Credit Decay]] - degree 8, connects to 2 communities
- [[factory_paths.py ensure-dirs (13 dirs)]] - degree 4, connects to 1 community
- [[change_plan.factory_metadata Subfield]] - degree 3, connects to 1 community
- [[L1 skill_registryskill_id.json (Structured)]] - degree 2, connects to 1 community