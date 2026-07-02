---
source_file: "scripts/task_freeze.py"
type: "rationale"
community: "Evolution Log Integrity"
location: "L34"
tags:
  - graphify/rationale
  - graphify/EXTRACTED
  - community/Evolution_Log_Integrity
---

# 核心逻辑:写 FREEZE_FLAG + 写全局 audit log + 给所有 running 任务追加 freeze 记录。

## Connections
- [[freeze_all()]] - `rationale_for` [EXTRACTED]

#graphify/rationale #graphify/EXTRACTED #community/Evolution_Log_Integrity