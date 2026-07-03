# Skill Evolution Studio — Claude Plugin Distribution

> V1.1.2 — 1-click install via Claude Code marketplace

## Quick Start

```bash
# Add this marketplace
/plugin marketplace add <owner>/skill-evolution-studio

# Install the plugin
/plugin install skill-evolution-studio@skill-evolution-marketplace

# Verify install
python scripts/check_all.py --root .
python test-runs/borrowed-discipline-evals/run.py
```

Expected:
- check_all → `通过: 20 / 20`
- borrowed-discipline evals → `通过: 19 / 19`

## What's Bundled

### 11 Subagents

| Role | Purpose | Borrowed Discipline |
|---|---|---|
| `skill-evolution-monitor` | 观测 + pain trigger | – |
| `skill-evolution-analyzer` | 4-class root cause | **Systematic Debugging 4 phases** |
| `skill-evolution-judge` | 7-fold risk audit | – |
| `skill-evolution-executor` | L1/L2/L3/L4 apply | **TDD RED-GREEN** + **Iron Law** |
| `skill-evolution-auditor` | core_body hash + ROI guard | **Gate Function 5 段** |
| `skill-evolution-orchestrator` | FIFO + health | **Brainstorming HARD-GATE** |
| `skill-evolution-refine` | param/rule 微调 | – |
| `skill-evolution-fusion` | multi-skill merge | – |
| `skill-evolution-trainer` | SkillOpt train | – |
| `skill-evolution-workflow` | multi-skill compose | – |
| `skill-evolution-skillsmith` (V1.1.2) | TDD-style skill author | **Writing Skills** |
| `skill-evolution-clarifier` (V1.1.2) | Pre-intake spec | **Brainstorming** |

### 20 Atomic Checkers

7 (V1.0) + 8 (V1.1) + 1 (V1.1.1) + 4 (V1.1.2 借鉴)

### 19 Borrowed-Discipline Evals

自我验证 superpowers 借鉴纪律是否被悄悄稀释。

### Hard Gates (4 layers)

1. `pre_write_hook.py` — write-time hedge-word + path protection
2. `check_completion_evidence` (C1) — Iron Law evidence 3-tuple
3. `check_analyzer_phases` (C2) — Systematic Debugging 4-phase
4. `check_red_phase` (C3) — TDD RED pre-flight
5. `check_borrow_attribution` (C4) — source must be tagged

## Borrowed From

| Source | License | Disciplines |
|---|---|---|
| [obra/superpowers](https://github.com/obra/superpowers) | MIT | 5 disciplines (see `borrow_map.json`) |

All borrowed content is tagged `[source: obra/superpowers@<skill>]` and discoverable via `check_borrow_attribution.py`.
