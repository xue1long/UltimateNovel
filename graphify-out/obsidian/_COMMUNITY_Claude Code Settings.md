---
type: community
cohesion: 0.17
members: 12
---

# Claude Code Settings

**Cohesion:** 0.17 - loosely connected
**Members:** 12 nodes

## Members
- [[Claude Code Permissions and Hooks]] - document - .claude/settings.json
- [[Core Body Protection Check]] - document - test-runs/pipelines-bug-fix/fix-summary.json
- [[Local Settings Permissions (codex-storyboard)]] - document - .claude/settings.local.json
- [[Patch Rewriter Tool (B-1B-2B-3)]] - document - test-runs/pipelines-bug-fix/fix-summary.json
- [[Pipelines.js Bug Fix Summary]] - concept - test-runs/pipelines-bug-fix/fix-summary.json
- [[PreToolUse Pre-Write Hook]] - document - .claude/settings.json
- [[Rules Config (rules.json v1.1.0)]] - document - .claude/rules.json
- [[Write-Err()]] - code - push-to-github.ps1
- [[Write-Ok()]] - code - push-to-github.ps1
- [[Write-Step()]] - code - push-to-github.ps1
- [[Write-Warn()]] - code - push-to-github.ps1
- [[push-to-github.ps1]] - code - push-to-github.ps1

## Live Query (requires Dataview plugin)

```dataview
TABLE source_file, type FROM #community/Claude_Code_Settings
SORT file.name ASC
```
