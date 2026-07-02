---
type: community
cohesion: 0.38
members: 7
---

# Quota & Concurrency Limits

**Cohesion:** 0.38 - loosely connected
**Members:** 7 nodes

## Members
- [[Path_10]] - code
- [[_is_dag()]] - code - scripts/check_workflow_json.py
- [[check_workflow_json.py]] - code - scripts/check_workflow_json.py
- [[check_workflow_json.py — 校验 workflow_config 下 JSON 文件合法性。  V1.1 新增(详见 ADR-009 §]] - rationale - scripts/check_workflow_json.py
- [[main()_18]] - code - scripts/check_workflow_json.py
- [[validate_workflow()]] - code - scripts/check_workflow_json.py
- [[简单 DFS 检测环。返回 (is_dag, reason)。]] - rationale - scripts/check_workflow_json.py

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Quota__Concurrency_Limits
SORT file.name ASC
```

## Connections to other communities
- 1 edge to [[_COMMUNITY_Factory Paths Checker]]

## Top bridge nodes
- [[check_workflow_json.py]] - degree 5, connects to 1 community