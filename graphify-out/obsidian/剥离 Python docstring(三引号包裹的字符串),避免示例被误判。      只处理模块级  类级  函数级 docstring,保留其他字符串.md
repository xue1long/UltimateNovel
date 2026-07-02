---
source_file: "scripts/check_embedding_backend.py"
type: "rationale"
community: "Embedding Backend Checker"
location: "L49"
tags:
  - graphify/rationale
  - graphify/EXTRACTED
  - community/Embedding_Backend_Checker
---

# 剥离 Python docstring(三引号包裹的字符串),避免示例被误判。      只处理模块级 / 类级 / 函数级 docstring,保留其他字符串

## Connections
- [[_strip_docstrings()]] - `rationale_for` [EXTRACTED]

#graphify/rationale #graphify/EXTRACTED #community/Embedding_Backend_Checker