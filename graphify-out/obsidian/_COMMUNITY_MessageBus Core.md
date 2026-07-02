---
type: community
cohesion: 0.13
members: 22
---

# MessageBus Core

**Cohesion:** 0.13 - loosely connected
**Members:** 22 nodes

## Members
- [[.__init__()]] - code - shared/message_bus.py
- [[._load_task()]] - code - shared/message_bus.py
- [[._save_task()]] - code - shared/message_bus.py
- [[.archive_task()]] - code - shared/message_bus.py
- [[.can_start_new_execute()]] - code - shared/message_bus.py
- [[.create_task()]] - code - shared/message_bus.py
- [[.freeze_all()]] - code - shared/message_bus.py
- [[.get_current_concurrent()]] - code - shared/message_bus.py
- [[.get_monthly_cross_learn_count()]] - code - shared/message_bus.py
- [[.get_task()]] - code - shared/message_bus.py
- [[.get_weekly_evolve_count()]] - code - shared/message_bus.py
- [[.is_frozen()]] - code - shared/message_bus.py
- [[.list_running_tasks()]] - code - shared/message_bus.py
- [[.list_running_tasks_by_skill()]] - code - shared/message_bus.py
- [[.update_task_stage()]] - code - shared/message_bus.py
- [[MessageBus]] - code - shared/message_bus.py
- [[中心化消息总线｜多Agent自进化系统核心通信载体     设计原则：无第三方依赖、本地持久化、强状态约束、并发可控]] - rationale - shared/message_bus.py
- [[全局冻结（投产版 chapter 11 未包含,本文件根据 WORKFLOW.md §6 冻结流补充）         - auditor 季度 ROI 止损触]] - rationale - shared/message_bus.py
- [[创建新进化任务，自动校验单Skill串行约束         返回唯一task_id]] - rationale - shared/message_bus.py
- [[更新任务阶段数据与状态，仅允许正向流转         stage 对应消息体模块名（contextchange_planjudge_resultexe]] - rationale - shared/message_bus.py
- [[查询当前全局冻结状态(MESSAGE-BUS.md §6.1 接口表补充字段)]] - rationale - shared/message_bus.py
- [[校验是否可以启动新的执行任务，基于全局限流]] - rationale - shared/message_bus.py

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/MessageBus_Core
SORT file.name ASC
```

## Connections to other communities
- 1 edge to [[_COMMUNITY_Evolution Log Integrity]]

## Top bridge nodes
- [[MessageBus]] - degree 17, connects to 1 community