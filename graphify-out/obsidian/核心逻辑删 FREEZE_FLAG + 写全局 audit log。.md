---
source_file: "scripts/task_freeze.py"
type: "rationale"
community: "Evolution Log Integrity"
location: "L80"
tags:
  - graphify/rationale
  - graphify/EXTRACTED
  - community/Evolution_Log_Integrity
---

# 核心逻辑:删 FREEZE_FLAG + 写全局 audit log。

## Connections
- [[unfreeze()]] - `rationale_for` [EXTRACTED]

#graphify/rationale #graphify/EXTRACTED #community/Evolution_Log_Integrity