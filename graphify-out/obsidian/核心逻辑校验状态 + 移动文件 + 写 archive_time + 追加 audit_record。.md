---
source_file: "scripts/task_archive.py"
type: "rationale"
community: "Evolution Log Integrity"
location: "L20"
tags:
  - graphify/rationale
  - graphify/EXTRACTED
  - community/Evolution_Log_Integrity
---

# 核心逻辑:校验状态 + 移动文件 + 写 archive_time + 追加 audit_record。

## Connections
- [[archive_task()]] - `rationale_for` [EXTRACTED]

#graphify/rationale #graphify/EXTRACTED #community/Evolution_Log_Integrity