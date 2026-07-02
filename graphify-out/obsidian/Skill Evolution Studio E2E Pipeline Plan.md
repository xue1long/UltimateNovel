---
source_file: "plans/skill-evolution-e2e.plan.yaml"
type: "code"
community: "Agent Specs & Runbooks"
tags:
  - graphify/code
  - graphify/EXTRACTED
  - community/Agent_Specs__Runbooks
---

# Skill Evolution Studio E2E Pipeline Plan

## Connections
- [[JudgeResult Schema Contract]] - `depends_on` [EXTRACTED]
- [[Task Message Schema Contract (6 modules)]] - `depends_on` [EXTRACTED]
- [[skill-evolution-analyzer Agent_1]] - `calls` [EXTRACTED]
- [[skill-evolution-auditor Agent_1]] - `calls` [EXTRACTED]
- [[skill-evolution-executor Agent_1]] - `calls` [EXTRACTED]
- [[skill-evolution-judge Agent_1]] - `calls` [EXTRACTED]
- [[skill-evolution-monitor Agent_1]] - `calls` [EXTRACTED]

#graphify/code #graphify/EXTRACTED #community/Agent_Specs__Runbooks