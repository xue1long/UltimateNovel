---
type: community
cohesion: 0.10
members: 32
---

# Message Bus CLI

**Cohesion:** 0.10 - loosely connected
**Members:** 32 nodes

## Members
- [[Path_2]] - code
- [[bus.py]] - code - scripts/bus.py
- [[bus.py - 顶层入口 + 查询接口(list  get  by-skill  配额统计  并发限流)。]] - rationale - scripts/bus.py
- [[check_fusion_metadata.py]] - code - scripts/check_fusion_metadata.py
- [[check_fusion_metadata.py — 校验 Fusion 任务的 source_skills + manifest_path。  V1.1 新增]] - rationale - scripts/check_fusion_metadata.py
- [[check_refine_metadata.py]] - code - scripts/check_refine_metadata.py
- [[check_refine_metadata.py — 校验 Refine 任务的 change_plan.factory_metadata 完整性。  V1.1]] - rationale - scripts/check_refine_metadata.py
- [[cmd_by_skill()]] - code - scripts/bus.py
- [[cmd_can_execute()]] - code - scripts/bus.py
- [[cmd_concurrent()]] - code - scripts/bus.py
- [[cmd_get()]] - code - scripts/bus.py
- [[cmd_list()]] - code - scripts/bus.py
- [[cmd_monthly_cross_skill_count()]] - code - scripts/bus.py
- [[cmd_weekly_count()]] - code - scripts/bus.py
- [[exit 0 if 并发  max_concurrent, exit 2 if 不行。]] - rationale - scripts/bus.py
- [[get_current_concurrent()]] - code - scripts/bus.py
- [[get_monthly_cross_learn_count()]] - code - scripts/bus.py
- [[get_weekly_evolve_count()]] - code - scripts/bus.py
- [[load_all_tasks()]] - code - scripts/bus.py
- [[main()_2]] - code - scripts/bus.py
- [[main()_11]] - code - scripts/check_fusion_metadata.py
- [[main()_14]] - code - scripts/check_refine_metadata.py
- [[validate_factory_metadata()]] - code - scripts/check_refine_metadata.py
- [[validate_fusion()]] - code - scripts/check_fusion_metadata.py
- [[当前 executing + observing 任务数。]] - rationale - scripts/bus.py
- [[当前 executing + observing 数。]] - rationale - scripts/bus.py
- [[扫描 tasks 目录(可选包含 archive)加载所有任务。]] - rationale - scripts/bus.py
- [[本周(自然周)内 finished + rollback 任务数。]] - rationale - scripts/bus.py
- [[本月(自然月)内 is_cross_learn=true 且 finished 任务数。]] - rationale - scripts/bus.py
- [[校验 Refine factory_metadata 必填字段。]] - rationale - scripts/check_refine_metadata.py
- [[统计本周 finished + rollback。]] - rationale - scripts/bus.py
- [[统计本月 is_cross_learn=true 且 finished。]] - rationale - scripts/bus.py

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Message_Bus_CLI
SORT file.name ASC
```

## Connections to other communities
- 2 edges to [[_COMMUNITY_Evolution Log Integrity]]
- 1 edge to [[_COMMUNITY_Factory Paths Checker]]

## Top bridge nodes
- [[bus.py]] - degree 17, connects to 1 community
- [[check_fusion_metadata.py]] - degree 5, connects to 1 community