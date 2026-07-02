---
type: community
cohesion: 0.27
members: 14
---

# Pre-Write Hook Rules

**Cohesion:** 0.27 - loosely connected
**Members:** 14 nodes

## Members
- [[Canonical States (11)]] - code - scripts/state_machine.py
- [[Concurrent Execution Limit]] - code - shared/message_bus.py
- [[E2E Smoke Test Runner]] - code - test-runs/claude-code-adaptation/run_e2e.py
- [[Forbidden Patterns Registry]] - code - scripts/pre_write_hook.py
- [[MessageBus Core Class]] - code - shared/message_bus.py
- [[MessageBus Status Flow]] - code - shared/message_bus.py
- [[Module Ownership Map]] - document - .claude/state_machine.json
- [[Pre-Write Hook (4 Rules)]] - code - scripts/pre_write_hook.py
- [[State Machine Validator (11 States)]] - code - scripts/state_machine.py
- [[State Transition Allowed Flow]] - document - .claude/state_machine.json
- [[Task Archive CLI]] - code - scripts/task_archive.py
- [[Task Create CLI]] - code - scripts/task_create.py
- [[Task Freeze CLI]] - code - scripts/task_freeze.py
- [[Task Update CLI (6-Step)]] - code - scripts/task_update.py

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Pre-Write_Hook_Rules
SORT file.name ASC
```

## Connections to other communities
- 1 edge to [[_COMMUNITY_Shared Contracts & Fixtures]]

## Top bridge nodes
- [[Module Ownership Map]] - degree 3, connects to 1 community