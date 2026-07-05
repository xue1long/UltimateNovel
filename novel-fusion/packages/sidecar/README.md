# novel-fusion-sidecar (Phase 3)

Bridges the **parent orchestrator's** task format (`.workspaces/skill-evolution/tasks/evolve-*.json`,
6 modules per `shared/TASK-MESSAGE-SCHEMA.md`) into novel-fusion's
**11-state workflow-engine** (`packages/workflow-engine/`).

## What this package owns

1. **`NovelFusionAdapter`** — single dispatch façade between the parent
   orchestrator's task format and the workflow-engine's
   `WorkflowState` enum + `transition()` function.
2. **`NovelFusionTask` / `NovelFusionResult`** — typed adapters over
   `TASK-MESSAGE-SCHEMA` 6 modules so callers don't reach into raw
   task dicts.
3. **9 contract surfaces** — one per parent subagent — proving the
   adapter can hand off a novel-fusion artifact (chapter draft,
   commit payload, revision history) to each parent subagent's
   public API surface.

## Mapping (parent bus state ↔ workflow state)

| novel-fusion subagent doc | workflow-engine `WorkflowState` | meaning |
|---|---|---|
| `init` | `DRAFT` | initial entry |
| `setting` | `OUTLINE` | world + bible |
| `outline` | `BIBLE` | outline + bible locked |
| `chapter_plan` | `PLANTED` | chapter plan seeded |
| `draft` | `DRAFTED` | draft generated |
| `self_review` | `REVISED` | self-review passed |
| `critic_review` | `QUALITY_GATED` | critic passed |
| `revise` | `REDO` (bounded loop) | revise loop |
| `commit` | `COMMITTED` | chapter committed |
| `memory_sync` | `ARCHIVED` | memory synced + archived |
| `finalize` | (terminal — `ARCHIVED` or `FAILED`) | all done |

> The subagent doc's `init` and `setting` are workspace-warmup steps that
> fold into the workflow engine's `DRAFT` and `OUTLINE` states before
> any chapter work begins.

## Public API

```python
from sidecar import NovelFusionAdapter, NovelFusionTask

adapter = NovelFusionAdapter(
    orchestrator_bus=bus,          # any object with get_task / list_tasks
    workflow_engine=workflow_pkg,  # the workflow_pkg module
)
result = adapter.dispatch(task)
```

`result` is a `NovelFusionResult` carrying:

- `current_state` (`WorkflowState`)
- `transition_path` (`list[WorkflowState]`)
- `chapter_commit` (`ChapterCommit | None`)
- `audit_events` (`list[dict]`)

## Tests

```bash
pytest novel-fusion/packages/sidecar/ -v
```

- `tests/test_adapter.py` — 5 adapter tests (3 micro + e2e + bus integration)
- `tests/test_contracts.py` — 9 contract tests, one per parent subagent

## Hard rules

- No `core_body` writes anywhere — `pre_write_hook.py` blocks it.
- All numeric thresholds read from `.claude/rules.json` `evolution_factory.novel_fusion.*`.
- Sidecar does **not** mutate `tasks/evolve-*.json` directly — it returns a
  result that the orchestrator's `task_update.py` will then write back.