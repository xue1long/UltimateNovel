---
type: community
cohesion: 0.50
members: 4
---

# Workflow JSON Validator

**Cohesion:** 0.50 - moderately connected
**Members:** 4 nodes

## Members
- [[Count + and - lines in the hunk body starting AFTER `--- ` and `+++ `.]] - rationale - test-runs/l3-retry-v2/02-change-plan/fix_patch.py
- [[Fix payload.patch by prepending diff --git headers and computing @@ hunk ranges.]] - rationale - test-runs/l3-retry-v2/02-change-plan/fix_patch.py
- [[count_lines_in_hunk()]] - code - test-runs/l3-retry-v2/02-change-plan/fix_patch.py
- [[fix_patch.py]] - code - test-runs/l3-retry-v2/02-change-plan/fix_patch.py

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Workflow_JSON_Validator
SORT file.name ASC
```
