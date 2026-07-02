---
type: community
cohesion: 0.43
members: 8
---

# Check-All Runner

**Cohesion:** 0.43 - moderately connected
**Members:** 8 nodes

## Members
- [[Path_4]] - code
- [[_import_checker()]] - code - scripts/check_all.py
- [[_resolve_schema_fixture()]] - code - scripts/check_all.py
- [[_run_one()]] - code - scripts/check_all.py
- [[check_all.py]] - code - scripts/check_all.py
- [[check_all.py — 串跑 runner：依次执行 7 个 checker 并汇总结果。]] - rationale - scripts/check_all.py
- [[main()_4]] - code - scripts/check_all.py
- [[为 schema checker 解析 fixture 绝对路径；找不到则返回 None（让子 checker 自己决定）。]] - rationale - scripts/check_all.py

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Check-All_Runner
SORT file.name ASC
```
