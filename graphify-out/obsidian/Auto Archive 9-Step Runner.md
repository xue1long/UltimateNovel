---
source_file: "scripts/auto_archive_runner.py"
type: "code"
community: "Auto Archive Subsystem"
tags:
  - graphify/code
  - graphify/EXTRACTED
  - community/Auto_Archive_Subsystem
---

# Auto Archive 9-Step Runner

## Connections
- [[11-State Task Machine Spec]] - `references` [INFERRED]
- [[Archive Metadata Schema (10 fields)]] - `implements` [EXTRACTED]
- [[Auto Archive Dual-Lock Mechanism]] - `implements` [EXTRACTED]
- [[Auto-Archive Credit Decay Policy]] - `depends_on` [EXTRACTED]
- [[acquire_global_lock()]] - `contains` [EXTRACTED]
- [[acquire_skill_lock()]] - `contains` [EXTRACTED]
- [[archive_one_skill()]] - `contains` [EXTRACTED]
- [[auto_archive_runner.py — auto_archive CronCreate 触发器  完整 9 步状态机见 docsarchitec]] - `rationale_for` [EXTRACTED]
- [[datetime]] - `imports_from` [EXTRACTED]
- [[factory_paths.py]] - `imports_from` [EXTRACTED]
- [[main()_1]] - `contains` [EXTRACTED]
- [[release_global_lock()]] - `contains` [EXTRACTED]
- [[release_skill_lock()]] - `contains` [EXTRACTED]

#graphify/code #graphify/EXTRACTED #community/Auto_Archive_Subsystem