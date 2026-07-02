---
type: community
cohesion: 0.08
members: 36
---

# Shared Contracts & Fixtures

**Cohesion:** 0.08 - loosely connected
**Members:** 36 nodes

## Members
- [[5-Agent Consistency Checker]] - code - scripts/check_agents_consistency.py
- [[Audit Record Fixture Sample]] - concept - scripts/__fixtures__/audit_record.fixture.json
- [[Audit Record Schema Checker]] - code - scripts/check_audit_record.py
- [[Bad ISO Timestamp Fixture]] - concept - scripts/__fixtures__/judge_result.bad_iso.json
- [[Bad Semver Fixture]] - concept - scripts/__fixtures__/judge_result.bad_semver.json
- [[Change Plan Fixture Sample]] - concept - scripts/__fixtures__/change_plan.fixture.json
- [[Change Plan Schema Checker]] - code - scripts/check_change_plan.py
- [[Check-All Runner (15 checkers)]] - code - scripts/check_all.py
- [[Judge Result Fixture Sample]] - concept - scripts/__fixtures__/judge_result.fixture.json
- [[Judge Result Fixture with Planner]] - concept - scripts/__fixtures__/judge_result_with_planner.fixture.json
- [[Path_3]] - code
- [[Permission Matrix 5x5xN Spec]] - document - phase_b1_insert.py
- [[Project Conventions Checker]] - code - scripts/check_conventions.py
- [[Shared 8-Contract Manifest]] - document - scripts/check_conventions.py
- [[Valid Operator Set]] - document - .claude/state_machine.json
- [[_check_agent()]] - code - scripts/check_agents_consistency.py
- [[_check_gitignore()]] - code - scripts/check_conventions.py
- [[_check_readme()]] - code - scripts/check_conventions.py
- [[_check_rules_json_local()]] - code - scripts/check_conventions.py
- [[_check_shared()]] - code - scripts/check_conventions.py
- [[_load()]] - code - scripts/check_audit_record.py
- [[_load_input()]] - code - scripts/check_change_plan.py
- [[_parse_frontmatter()]] - code - scripts/check_agents_consistency.py
- [[_parse_iso()]] - code - scripts/check_audit_record.py
- [[check_agents_consistency.py — 校验 5 个 agent.md 的一致性结构。]] - rationale - scripts/check_agents_consistency.py
- [[check_audit_record.py — 校验 audit_record 字段（基于 TASK-MESSAGE-SCHEMA.md §6）。]] - rationale - scripts/check_audit_record.py
- [[check_change_plan.py — 校验 analyzer 输出的 change_plan 文件（基于 TASK-MESSAGE-SCHEMA]] - rationale - scripts/check_change_plan.py
- [[check_conventions.py — 校验项目级约定（README  shared  .gitignore  rules.json 副本）。]] - rationale - scripts/check_conventions.py
- [[main()_3]] - code - scripts/check_agents_consistency.py
- [[main()_5]] - code - scripts/check_audit_record.py
- [[main()_6]] - code - scripts/check_change_plan.py
- [[main()_7]] - code - scripts/check_conventions.py
- [[validate()]] - code - scripts/check_audit_record.py
- [[validate()_1]] - code - scripts/check_change_plan.py
- [[极简 YAML 解析：仅取 `key value` 形式（足够 agent frontmatter 用）。]] - rationale - scripts/check_agents_consistency.py
- [[读取 JSON 数据；返回 (parsed, source_label)。]] - rationale - scripts/check_change_plan.py

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Shared_Contracts__Fixtures
SORT file.name ASC
```

## Connections to other communities
- 1 edge to [[_COMMUNITY_rules.json Cost & L3 Config]]
- 1 edge to [[_COMMUNITY_Evolution Log Integrity]]
- 1 edge to [[_COMMUNITY_Pre-Write Hook Rules]]

## Top bridge nodes
- [[Audit Record Schema Checker]] - degree 9, connects to 1 community
- [[Valid Operator Set]] - degree 4, connects to 1 community
- [[Permission Matrix 5x5xN Spec]] - degree 2, connects to 1 community