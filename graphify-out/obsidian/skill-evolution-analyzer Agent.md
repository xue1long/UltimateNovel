---
source_file: ".claude/agents/skill-evolution-analyzer.md"
type: "concept"
community: "Factory Architecture ADRs"
tags:
  - graphify/concept
  - graphify/EXTRACTED
  - community/Factory_Architecture_ADRs
---

# skill-evolution-analyzer Agent

## Connections
- [[Message Bus Interface MESSAGE-BUS]] - `references` [EXTRACTED]
- [[Task Message Schema TASK-MESSAGE-SCHEMA]] - `references` [EXTRACTED]
- [[skill-evolution-auditor Agent]] - `conceptually_related_to` [EXTRACTED]
- [[skill-evolution-judge Agent]] - `depends_on` [EXTRACTED]
- [[skill-evolution-monitor Agent]] - `depends_on` [EXTRACTED]

#graphify/concept #graphify/EXTRACTED #community/Factory_Architecture_ADRs