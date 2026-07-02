---
type: community
cohesion: 0.39
members: 8
---

# State Machine Legality Checker

**Cohesion:** 0.39 - loosely connected
**Members:** 8 nodes

## Members
- [[Path_9]] - code
- [[_check_handoff_in_agent()]] - code - scripts/check_state_machine_legality.py
- [[_find_states_in_message_bus()]] - code - scripts/check_state_machine_legality.py
- [[check_state_machine_legality.py]] - code - scripts/check_state_machine_legality.py
- [[check_state_machine_legality.py — 校验 MESSAGE-BUS 状态机合法转换（粗粒度）。]] - rationale - scripts/check_state_machine_legality.py
- [[main()_17]] - code - scripts/check_state_machine_legality.py
- [[从 MESSAGE-BUS.md 状态机段落中提取出现过的状态名集合。]] - rationale - scripts/check_state_machine_legality.py
- [[检查 agent.md 中声明的状态名是否合法（粗校验）。]] - rationale - scripts/check_state_machine_legality.py

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/State_Machine_Legality_Checker
SORT file.name ASC
```
