---
source_file: "docs/architecture/adr/011-skill-repo-three-tier-layout.md"
type: "concept"
community: "Factory Metadata Schema"
tags:
  - graphify/concept
  - graphify/EXTRACTED
  - community/Factory_Metadata_Schema
---

# skill_repo/iterations/<skill_id>/<task_id>/ (Append-only)

## Connections
- [[ADR-011 Skill Repo Three-Tier Layout_1]] - `governs` [EXTRACTED]
- [[L1 skill_registryskill_id.json (Structured)]] - `depends_on` [EXTRACTED]
- [[change_plan.factory_metadata Subfield]] - `depends_on` [EXTRACTED]
- [[factory_paths.py ensure-dirs (13 dirs)]] - `implements` [EXTRACTED]

#graphify/concept #graphify/EXTRACTED #community/Factory_Metadata_Schema