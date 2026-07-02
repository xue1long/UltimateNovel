---
type: community
cohesion: 1.17
members: 4
---

# Rule File Convention

**Cohesion:** 1.17 - tightly connected
**Members:** 4 nodes

## Members
- [[Claude Code Subagent Deployment Script (Bash)]] - code - scripts/deploy-claude-code.sh
- [[Claude Code Subagent Deployment Script (PS)]] - code - scripts/deploy-claude-code.ps1
- [[JudgeResult JSON Schema Validator]] - code - scripts/check_judge_result.py
- [[Rules JSON Schema Validator]] - code - scripts/check_rules_json.py

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Rule_File_Convention
SORT file.name ASC
```
