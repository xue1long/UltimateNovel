---
type: community
cohesion: 0.18
members: 18
---

# rules.json Cost & L3 Config

**Cohesion:** 0.18 - loosely connected
**Members:** 18 nodes

## Members
- [[Append payload AFTER anchor (only used for agent.md PM blocks).]] - rationale - phase_b1_insert.py
- [[Bus Query CLI (listgetby-skillquota)]] - code - scripts/bus.py
- [[Cost Budget and Tracking]] - document - .claude/rules.json
- [[L3 Canary Config]] - document - .claude/rules.json
- [[L3 Cross-Skill Admission Gate]] - document - .claude/rules.json
- [[Path]] - code
- [[Prepend payload BEFORE anchor (used for MESSAGE-BUS §6.5).]] - rationale - phase_b1_insert.py
- [[Quota Counters (WeeklyMonthly)]] - code - scripts/bus.py
- [[WeeklyMonthly Quotas]] - document - .claude/rules.json
- [[bus.permission_check API]] - document - phase_b1_insert.py
- [[check_matrix()]] - code - phase_b1_insert.py
- [[insert_after_unique()]] - code - phase_b1_insert.py
- [[insert_before_unique()]] - code - phase_b1_insert.py
- [[main()]] - code - phase_b1_insert.py
- [[phase_b1_insert.py]] - code - phase_b1_insert.py
- [[read_text()]] - code - phase_b1_insert.py
- [[report_bytes()]] - code - phase_b1_insert.py
- [[write_text()]] - code - phase_b1_insert.py

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/rulesjson_Cost__L3_Config
SORT file.name ASC
```

## Connections to other communities
- 1 edge to [[_COMMUNITY_Shared Contracts & Fixtures]]
- 1 edge to [[_COMMUNITY_State Machine + Task Update]]

## Top bridge nodes
- [[phase_b1_insert.py]] - degree 9, connects to 1 community
- [[Bus Query CLI (listgetby-skillquota)]] - degree 3, connects to 1 community