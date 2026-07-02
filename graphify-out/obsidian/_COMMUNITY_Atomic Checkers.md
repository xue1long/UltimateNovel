---
type: community
cohesion: 0.26
members: 13
---

# Atomic Checkers

**Cohesion:** 0.26 - loosely connected
**Members:** 13 nodes

## Members
- [[Embedding Stub (32-dim SHA-256 Derived Vector)]] - code - scripts/embedding_rebuild.py
- [[Evolution Log JSONL Field Integrity Checker]] - code - scripts/check_evolution_log.py
- [[Factory Path Constants Single Source]] - code - scripts/factory_paths.py
- [[Factory Paths JSON Configuration Checker]] - code - scripts/check_factory_paths.py
- [[Fusion Task Metadata Checker]] - code - scripts/check_fusion_metadata.py
- [[Knowledge Base 4-Layer Consistency Checker]] - code - scripts/check_knowledge_base.py
- [[LLM Backend Data Egress Constraint Checker]] - code - scripts/check_embedding_backend.py
- [[Legacy Evolution Log V1.1 Migration Tool]] - code - scripts/migrate_evolution_log_v11.py
- [[Refine Task Factory Metadata Checker]] - code - scripts/check_refine_metadata.py
- [[Skill Registry Stub Search]] - code - scripts/knowledge_search.py
- [[Skill Registry Stub Writer]] - code - scripts/knowledge_register.py
- [[Skill Repo 3-Tier Layout Checker]] - code - scripts/check_skill_repo_layout.py
- [[Workflow Config JSON Validator]] - code - scripts/check_workflow_json.py

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Atomic_Checkers
SORT file.name ASC
```
