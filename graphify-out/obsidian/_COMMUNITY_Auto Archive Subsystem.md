---
type: community
cohesion: 0.14
members: 21
---

# Auto Archive Subsystem

**Cohesion:** 0.14 - loosely connected
**Members:** 21 nodes

## Members
- [[Archive Metadata Schema (10 fields)]] - document - scripts/auto_archive_runner.py
- [[Archive Wakeup Policy]] - document - .claude/rules.json
- [[Auto Archive 9-Step Runner]] - code - scripts/auto_archive_runner.py
- [[Auto Archive Dual-Lock Mechanism]] - code - scripts/auto_archive_runner.py
- [[Auto-Archive Credit Decay Policy]] - document - .claude/rules.json
- [[Pain Detection Thresholds]] - document - .claude/rules.json
- [[Pain Grade Classification Config]] - document - .claude/rules.json
- [[Path_1]] - code
- [[acquire_global_lock()]] - code - scripts/auto_archive_runner.py
- [[acquire_skill_lock()]] - code - scripts/auto_archive_runner.py
- [[archive_one_skill()]] - code - scripts/auto_archive_runner.py
- [[auto_archive_runner.py — auto_archive CronCreate 触发器  完整 9 步状态机见 docsarchitec]] - rationale - scripts/auto_archive_runner.py
- [[get_deprecated_path()]] - code - scripts/factory_paths.py
- [[get_skill_lock_path()]] - code - scripts/factory_paths.py
- [[main()_1]] - code - scripts/auto_archive_runner.py
- [[release_global_lock()]] - code - scripts/auto_archive_runner.py
- [[release_skill_lock()]] - code - scripts/auto_archive_runner.py
- [[归档单个 Skill。返回 'OK ...' 或 'SKIP ...' 或 'ERROR ...'。]] - rationale - scripts/auto_archive_runner.py
- [[生成 _deprecatedid.lock 文件路径(Skill 级锁)。]] - rationale - scripts/factory_paths.py
- [[生成 _deprecatediddate_seq 路径。      seq=None 时扫目录算下个可用号(从 01 起,2 位零补)]] - rationale - scripts/factory_paths.py
- [[获取全局 PID 锁。返回 True = 已获取,False = 锁存在。]] - rationale - scripts/auto_archive_runner.py

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Auto_Archive_Subsystem
SORT file.name ASC
```

## Connections to other communities
- 3 edges to [[_COMMUNITY_Factory Paths Checker]]
- 1 edge to [[_COMMUNITY_State Machine + Task Update]]
- 1 edge to [[_COMMUNITY_Evolution Log Integrity]]

## Top bridge nodes
- [[Auto Archive 9-Step Runner]] - degree 13, connects to 3 communities
- [[get_skill_lock_path()]] - degree 4, connects to 1 community
- [[get_deprecated_path()]] - degree 3, connects to 1 community