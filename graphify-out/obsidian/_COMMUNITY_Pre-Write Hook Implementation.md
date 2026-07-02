---
type: community
cohesion: 0.31
members: 9
---

# Pre-Write Hook Implementation

**Cohesion:** 0.31 - loosely connected
**Members:** 9 nodes

## Members
- [[check_allowed_prefix()]] - code - scripts/pre_write_hook.py
- [[check_forbidden()]] - code - scripts/pre_write_hook.py
- [[check_task_file_direct_write()]] - code - scripts/pre_write_hook.py
- [[main()_25]] - code - scripts/pre_write_hook.py
- [[pre_write_hook.py]] - code - scripts/pre_write_hook.py
- [[pre_write_hook.py - Claude Code PreToolUse 钩子硬拦截 4 条规则。  从 stdin 读 JSON{too]] - rationale - scripts/pre_write_hook.py
- [[规则 1检查绝对禁区。命中返回原因;未命中返回 None。]] - rationale - scripts/pre_write_hook.py
- [[规则 2写任务文件必须走 task_update.py 增量合并。     禁止直接 WriteEdit .workspacesskill-evolut]] - rationale - scripts/pre_write_hook.py
- [[规则 3白名单前缀检查。返回 True=放行, False=超出白名单。     注意白名单外的 executor 例外(可写 Skill 正式文件)由规]] - rationale - scripts/pre_write_hook.py

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Pre-Write_Hook_Implementation
SORT file.name ASC
```
