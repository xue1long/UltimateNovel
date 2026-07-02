---
type: community
cohesion: 0.07
members: 44
---

# Evolution Log Integrity

**Cohesion:** 0.07 - loosely connected
**Members:** 44 nodes

## Members
- [[Fusion 任务端到端冒烟测试(V1.1 新增)。  模拟   1. 用户输入 fusion_request(把 pdf_smoke_A + docx]] - rationale - test-runs/v11-factory-smoke/fusion/run.py
- [[Path_6]] - code
- [[_parse_iso()_1]] - code - scripts/check_evolution_log.py
- [[archive_task()]] - code - scripts/task_archive.py
- [[check_evolution_log.py]] - code - scripts/check_evolution_log.py
- [[check_evolution_log.py — 校验 evolution_log.jsonl 字段完整性。  V1.1 新增(详见 ADR-009 §]] - rationale - scripts/check_evolution_log.py
- [[create_task()]] - code - scripts/task_create.py
- [[datetime]] - code
- [[freeze_all()]] - code - scripts/task_freeze.py
- [[generate_task_id()]] - code - scripts/task_create.py
- [[is_frozen()]] - code - scripts/task_create.py
- [[is_frozen()_1]] - code - scripts/task_freeze.py
- [[knowledge_register.py]] - code - scripts/knowledge_register.py
- [[list_running_tasks()]] - code - scripts/task_create.py
- [[list_running_tasks_by_skill()]] - code - scripts/task_create.py
- [[main()_9]] - code - scripts/check_evolution_log.py
- [[main()_21]] - code - scripts/knowledge_register.py
- [[main()_29]] - code - scripts/task_archive.py
- [[main()_30]] - code - scripts/task_create.py
- [[main()_31]] - code - scripts/task_freeze.py
- [[main()_33]] - code - test-runs/v11-factory-smoke/fusion/run.py
- [[message_bus.py]] - code - shared/message_bus.py
- [[now_iso()]] - code - test-runs/v11-factory-smoke/fusion/run.py
- [[run.py]] - code - test-runs/v11-factory-smoke/fusion/run.py
- [[run_cmd()]] - code - test-runs/v11-factory-smoke/fusion/run.py
- [[sha256_file()]] - code - test-runs/v11-factory-smoke/fusion/run.py
- [[task_archive.py]] - code - scripts/task_archive.py
- [[task_archive.py - 封装 MessageBus.archive_task 的 CLI 入口。 校验 task_status in {finis]] - rationale - scripts/task_archive.py
- [[task_create.py]] - code - scripts/task_create.py
- [[task_create.py - 封装 MessageBus.create_task 的 CLI 入口。 单 Skill 串行校验 + frozen 状态检查]] - rationale - scripts/task_create.py
- [[task_freeze.py]] - code - scripts/task_freeze.py
- [[task_freeze.py - 全局冻结  解冻 CLI(封装 MessageBus.freeze_all + is_frozen)。 freeze 写]] - rationale - scripts/task_freeze.py
- [[unfreeze()]] - code - scripts/task_freeze.py
- [[validate_log_line_obj()]] - code - scripts/check_evolution_log.py
- [[write_global_audit()]] - code - scripts/task_freeze.py
- [[扫描 tasks 目录下所有非归档任务,返回进行中任务列表。]] - rationale - scripts/task_create.py
- [[按 skill_id 过滤进行中任务(单 Skill 串行校验用)。]] - rationale - scripts/task_create.py
- [[校验一行 jsonl(已解析为 dict)。ADR-013与文件名 track 交叉校验。]] - rationale - scripts/check_evolution_log.py
- [[核心逻辑写 FREEZE_FLAG + 写全局 audit log + 给所有 running 任务追加 freeze 记录。]] - rationale - scripts/task_freeze.py
- [[核心逻辑删 FREEZE_FLAG + 写全局 audit log。]] - rationale - scripts/task_freeze.py
- [[核心逻辑单 Skill 串行校验 + frozen 校验 + 初始化 + 写盘。]] - rationale - scripts/task_create.py
- [[核心逻辑校验状态 + 移动文件 + 写 archive_time + 追加 audit_record。]] - rationale - scripts/task_archive.py
- [[生成 evolve-YYYYMMDD-{uuid6} 格式 task_id。]] - rationale - scripts/task_create.py
- [[追加一条全局审计记录到 global_audit.jsonl。]] - rationale - scripts/task_freeze.py

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Evolution_Log_Integrity
SORT file.name ASC
```

## Connections to other communities
- 2 edges to [[_COMMUNITY_Message Bus CLI]]
- 2 edges to [[_COMMUNITY_State Machine + Task Update]]
- 1 edge to [[_COMMUNITY_Auto Archive Subsystem]]
- 1 edge to [[_COMMUNITY_Shared Contracts & Fixtures]]
- 1 edge to [[_COMMUNITY_Factory Paths Checker]]
- 1 edge to [[_COMMUNITY_Knowledge Base Bootstrap]]
- 1 edge to [[_COMMUNITY_JudgeResult Schema]]
- 1 edge to [[_COMMUNITY_Agent Reach Search]]
- 1 edge to [[_COMMUNITY_MessageBus Core]]

## Top bridge nodes
- [[datetime]] - degree 15, connects to 7 communities
- [[task_create.py]] - degree 12, connects to 2 communities
- [[check_evolution_log.py]] - degree 6, connects to 1 community
- [[message_bus.py]] - degree 2, connects to 1 community