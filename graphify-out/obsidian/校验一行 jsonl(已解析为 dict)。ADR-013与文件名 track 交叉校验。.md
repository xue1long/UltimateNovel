---
source_file: "scripts/check_evolution_log.py"
type: "rationale"
community: "Evolution Log Integrity"
location: "L37"
tags:
  - graphify/rationale
  - graphify/EXTRACTED
  - community/Evolution_Log_Integrity
---

# 校验一行 jsonl(已解析为 dict)。ADR-013:与文件名 track 交叉校验。

## Connections
- [[validate_log_line_obj()]] - `rationale_for` [EXTRACTED]

#graphify/rationale #graphify/EXTRACTED #community/Evolution_Log_Integrity