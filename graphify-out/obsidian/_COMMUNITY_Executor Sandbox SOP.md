---
type: community
cohesion: 1.00
members: 2
---

# Executor Sandbox SOP

**Cohesion:** 1.00 - tightly connected
**Members:** 2 nodes

## Members
- [[Circuit Breaker Threshold]] - document - .claude/rules.json
- [[Stop-Loss  Rollback Thresholds]] - document - .claude/rules.json

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Executor_Sandbox_SOP
SORT file.name ASC
```
