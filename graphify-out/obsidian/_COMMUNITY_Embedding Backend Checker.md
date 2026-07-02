---
type: community
cohesion: 0.29
members: 10
---

# Embedding Backend Checker

**Cohesion:** 0.29 - loosely connected
**Members:** 10 nodes

## Members
- [[Path_5]] - code
- [[_line_of()]] - code - scripts/check_embedding_backend.py
- [[_strip_docstrings()]] - code - scripts/check_embedding_backend.py
- [[check_embedding_backend.py]] - code - scripts/check_embedding_backend.py
- [[check_embedding_backend.py — 静态扫描 Python 源,确保 LLM backend 是 ollamaclaude-cli(数据]] - rationale - scripts/check_embedding_backend.py
- [[check_file_for_forbidden_backend()]] - code - scripts/check_embedding_backend.py
- [[main()_8]] - code - scripts/check_embedding_backend.py
- [[剥离 Python docstring(三引号包裹的字符串),避免示例被误判。      只处理模块级  类级  函数级 docstring,保留其他字符串]] - rationale - scripts/check_embedding_backend.py
- [[检查单个 Python 源文件。      V1.1 修正先剥离 docstring(三引号包裹区域),避免文档示例被误判。]] - rationale - scripts/check_embedding_backend.py
- [[返回 offset 在 text 中的行号(1-based)。]] - rationale - scripts/check_embedding_backend.py

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Embedding_Backend_Checker
SORT file.name ASC
```
