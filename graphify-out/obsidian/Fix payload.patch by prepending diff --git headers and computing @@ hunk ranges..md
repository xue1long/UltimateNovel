---
source_file: "test-runs/l3-retry-v2/02-change-plan/fix_patch.py"
type: "rationale"
community: "Workflow JSON Validator"
location: "L1"
tags:
  - graphify/rationale
  - graphify/EXTRACTED
  - community/Workflow_JSON_Validator
---

# Fix payload.patch by prepending diff --git headers and computing @@ hunk ranges.

## Connections
- [[fix_patch.py]] - `rationale_for` [EXTRACTED]

#graphify/rationale #graphify/EXTRACTED #community/Workflow_JSON_Validator