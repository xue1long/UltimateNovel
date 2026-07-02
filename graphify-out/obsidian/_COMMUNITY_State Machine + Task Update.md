---
type: community
cohesion: 0.21
members: 14
---

# State Machine + Task Update

**Cohesion:** 0.21 - loosely connected
**Members:** 14 nodes

## Members
- [[11-State Task Machine Spec]] - document - .claude/state_machine.json
- [[Concurrency Limiter (can-execute)]] - code - scripts/bus.py
- [[assert_module_ownership()]] - code - scripts/task_update.py
- [[assert_valid_operator()]] - code - scripts/task_update.py
- [[assert_valid_transition()_1]] - code - scripts/task_update.py
- [[load_task()]] - code - scripts/task_update.py
- [[main()_32]] - code - scripts/task_update.py
- [[save_task()]] - code - scripts/task_update.py
- [[task_update.py]] - code - scripts/task_update.py
- [[task_update.py - 封装 MessageBus.update_task_stage 的 CLI 入口(核心)。  强制 6 步流程   1]] - rationale - scripts/task_update.py
- [[update_task_stage()]] - code - scripts/task_update.py
- [[加载任务详情;不存在则抛 FileNotFoundError。]] - rationale - scripts/task_update.py
- [[持久化任务到 tasks{task_id}.json。]] - rationale - scripts/task_update.py
- [[步骤 2模块所有权校验。     规则operator == MODULE_OWNERstage 或 operator == human 才放行。]] - rationale - scripts/task_update.py

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/State_Machine__Task_Update
SORT file.name ASC
```

## Connections to other communities
- 2 edges to [[_COMMUNITY_Evolution Log Integrity]]
- 1 edge to [[_COMMUNITY_Auto Archive Subsystem]]
- 1 edge to [[_COMMUNITY_rules.json Cost & L3 Config]]

## Top bridge nodes
- [[task_update.py]] - degree 11, connects to 1 community
- [[11-State Task Machine Spec]] - degree 3, connects to 1 community
- [[Concurrency Limiter (can-execute)]] - degree 2, connects to 1 community