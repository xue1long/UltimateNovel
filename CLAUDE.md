# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

---

## Project · Skill Evolution Studio

Multi-agent Skill self-evolution system. Two deployment modes share the same contracts:

- **Mavis 模式** (V0–V5.1 baseline): 5 agents under `agents/<name>/agent.md`
- **Claude Code 模式** (V1.1+): 9 subagents under `.claude/agents/<name>.md` (5 baseline + `orchestrator` + `refine` + `fusion` + `workflow`)

Both modes read the same 7 shared contracts in [`shared/`](shared/) (MESSAGE-BUS · TASK-MESSAGE-SCHEMA · JudgeResult.schema · RULE-FILE-CONVENTION · WORKFLOW · ACCEPTANCE-CRITERIA · GRAPHIFY-CONVENTION) and the same single source of truth: [`.claude/rules.json`](.claude/rules.json).

**Status**: V1.1.1 just landed (15/15 check_all PASS). See [`docs/FIX-PLAN-V1.1.1.md`](docs/FIX-PLAN-V1.1.1.md) for the diff.

---

## Setup · graphify watch (mandatory at session start)

**Before any work in this repo**, start the graphify watcher in the background so the knowledge graph stays in sync with code edits:

```bash
# Background watcher — auto-rebuilds graph on code changes (no LLM cost)
# Only restarts if no existing watcher is detected
PY=C:/Python312/python.exe
cd "/c/Users/hp/OneDrive/240 - 项目/skill-evolution-studio"
ps -W 2>/dev/null | grep -q "graphify.*watch" || \
  $PY -m graphify watch . --debounce 3
```

Use `run_in_background=true` so the watcher doesn't block the session. Skip the start if the user is doing one-off /read-only work (e.g. just answering a question); start it when the user is editing code, docs, or running `/graphify`.

To manually refresh (when watcher missed something):
```bash
$PY -m graphify update .        # code only (no LLM, ~1s)
$PY -m graphify --update .      # docs/images (needs LLM)
```

Output lives in [`graphify-out/`](graphify-out/): `graph.html` (browser), `obsidian/` (Obsidian vault), `GRAPH_REPORT.md` (audit report), `graph.json` (queryable).

---

## Hard environment rules

The repo is **not a git working tree** (no upstream branch, `.git/` is empty). Rollback uses [`.workspaces/skill-evolution/proactivity/v10_snapshots/`](.workspaces/skill-evolution/proactivity/v10_snapshots/), not `git checkout`.

Every Python invocation needs two prefixes:

```bash
# 1. encoding (Windows defaults to GBK, kills Unicode in checker output)
PYTHONIOENCODING=utf-8 python scripts/check_all.py --root .

# 2. workdir (the scripts use relative anchors; `cd scripts` breaks EVERY checker)
cd "/c/Users/hp/OneDrive/240 - 项目/skill-evolution-studio"
PYTHONIOENCODING=utf-8 python scripts/check_conventions.py
```

In the VS Code IDE: the Write tool triggers a preview dialog you have to click "Accept" on. For multi-line file writes, prefer Bash heredoc (`cat > path << 'EOF' ... EOF`) — it bypasses the preview.

---

## Daily commands

| Goal | Command |
|---|---|
| Run all 15 atomic checkers | `PYTHONIOENCODING=utf-8 python scripts/check_all.py --root .` |
| Run one checker | e.g. `python scripts/check_rules_json.py --root .` |
| Run one checker with fixtures (no project root needed) | `python scripts/check_judge_result.py --path scripts/__fixtures__/judge_result.fixture.json` |
| Create task | `python scripts/task_create.py --skill-id foo --context @ctx.json` |
| Move task stage | `python scripts/task_update.py --task-id evolve-XXX --stage judge_result --data @j.json` |
| Archive finished task | `python scripts/task_archive.py --task-id evolve-XXX` |
| Knowledge base register | `python scripts/knowledge_register.py --skill-id foo --dependencies pypdf>=3.0 --risk-level tool` |
| Rebuild knowledge indexes | `python scripts/embedding_rebuild.py --skill-id foo --backend ollama`<br>`python scripts/rebuild_graph.py`<br>`python scripts/rebuild_fulltext_index.py` |
| Auto-archive old skill | `python scripts/auto_archive_runner.py --skill-id foo --dry-run` |

Expected outcome of the runner: `通过: 15 / 15`. Any FAIL → grep the [checker name] in [`docs/FIX-PLAN-V1.1.1.md`](docs/FIX-PLAN-V1.1.1.md) §5 to see which item regressed.

---

## Architecture at a glance

```
         .claude/rules.json   ← 唯一规则源(JSON)
                  ↓
   ┌─────────────────────────────────────┐
   │  scripts/{bus,state_machine,        │  ← center
   │  factory_paths}.py                 │     only
   └──────────────┬──────────────────────┘
                  ↓
   ┌─────────────────────────────────────┐
   │  .claude/agents/*.md (9 subagents)  │
   │  / agents/*/agent.md (5 Mavis)     │
   └──────────────┬──────────────────────┘
                  ↓
   .workspaces/skill-evolution/{tasks,drafts,knowledge,skill_repo,...}
```

**Three layers, zero overlap**:

- **L1 数据层** (Graphify) — static code knowledge graph; only Analyzer/Judge/Auditor use it; NEVER authoritative. See [`shared/GRAPHIFY-CONVENTION.md`](shared/GRAPHIFY-CONVENTION.md).
- **L2 协作层** — 3-powers split + 11-state machine + central message bus + single-rule-source. Drives who-calls-who.
- **L3 个体行为层** (Proactivity) — DO/SUGGEST/ASK/NEVER per agent patch.

V1.1 factory extension (4 new subagents: refine / fusion / workflow / orchestrator) is an additive layer on top of the V0 baseline — [`docs/architecture/adr/009-evolution-factory-mounting.md`](docs/architecture/adr/009-evolution-factory-mounting.md) is the contract.

**Three-power doctrine** (read [`docs/architecture/adr/001-three-powers-separation.md`](docs/architecture/adr/001-three-powers-separation.md) if a change seems to cross these lines):

- **决策权** (Judge only)
- **执行权** (Executor only)
- **监督权** (Auditor only)

If a change requires any two of these from one subagent, **stop and re-design**.

---

## Adding or changing a checker

Each atomic checker is a single file in [`scripts/`](scripts/) with a `main() -> int`. To add one:

1. Write the checker as `scripts/check_<scope>.py` with CLI `--root` (default `"."`) returning `0` on PASS, non-zero on FAIL.
2. Add `"check_<scope>"` to both `CHECKER_MODULES` and `ROOT_AWARE_CHECKERS` in [`scripts/check_all.py`](scripts/check_all.py).
3. Add fixtures to [`scripts/__fixtures__/`](scripts/__fixtures__/) for the schema checkers (the runner auto-injects them).
4. Run `python scripts/check_all.py --root .` from project root — expect 16/16 PASS or know which regressed.

---

## Conventions the code enforces

- **Rules live only in JSON**: never hard-code a threshold in Python — read `.claude/rules.json` via `bus.py` constants.
- **Single subagent per edit boundary**: do not let one subagent write to `change_plan` *and* `judge_result` of the same task — that crosses the 3-power line.
- **`core_body` is sacred**: [`scripts/pre_write_hook.py`](scripts/pre_write_hook.py) blocks writes containing `core_body` to any path. Adding new protected terms means editing `FORBIDDEN_PATTERNS`.
- **Graphify backend restriction**: only `ollama` or `claude-cli` are allowed (`.claude/rules.json:graphify.forbidden_backends`). Never `openai` / `gemini` / `claude` etc.
- **Workspace is the only scratch space**: write task drafts, knowledge artifacts, and skill_repo versions under `.workspaces/skill-evolution/`. Use [`scripts/factory_paths.py`](scripts/factory_paths.py) constants for paths.

---

## Where to read more

- **Why a rule exists**: [`docs/architecture/adr/000-adr-template.md`](docs/architecture/adr/000-adr-template.md) → pick the lowest-numbered ADR touching your area.
- **Runbook for an incident**: [`docs/runbooks/`](docs/runbooks/) has 10 scripts (circuit-breaker, evolution factory onboarding, fusion/refine task lifecycle, embedding rebuild, etc.).
- **Contract schema**: [`shared/JudgeResult.schema.md`](shared/JudgeResult.schema.md), [`shared/TASK-MESSAGE-SCHEMA.md`](shared/TASK-MESSAGE-SCHEMA.md).
- **Onboarding for deployment**: [`README.md`](README.md) §"快速上手" 5 步 (run after every rules.json change).
