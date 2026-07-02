---
source_file: "scripts/factory_paths.py"
type: "rationale"
community: "Factory Paths Checker"
location: "L113"
tags:
  - graphify/rationale
  - graphify/EXTRACTED
  - community/Factory_Paths_Checker
---

# 创建所有 Factory 目录(含 gitignored 的 V1.1 新增目录)。      幂等:已存在的目录不会抛异常。     部署脚本与 smo

## Connections
- [[ensure_factory_dirs()]] - `rationale_for` [EXTRACTED]

#graphify/rationale #graphify/EXTRACTED #community/Factory_Paths_Checker