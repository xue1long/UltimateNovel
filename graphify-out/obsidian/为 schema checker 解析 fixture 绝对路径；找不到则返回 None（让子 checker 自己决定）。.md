---
source_file: "scripts/check_all.py"
type: "rationale"
community: "Check-All Runner"
location: "L59"
tags:
  - graphify/rationale
  - graphify/EXTRACTED
  - community/Check-All_Runner
---

# 为 schema checker 解析 fixture 绝对路径；找不到则返回 None（让子 checker 自己决定）。

## Connections
- [[_resolve_schema_fixture()]] - `rationale_for` [EXTRACTED]

#graphify/rationale #graphify/EXTRACTED #community/Check-All_Runner