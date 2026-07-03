# novel-fusion

> 8-layer AI novel-writing framework · fusing 22 source projects · FRAMEWORK v0.1.0

## 1. What is novel-fusion?

`novel-fusion` is the design framework for an 8-layer (L1–L8) AI novel-writing system that fuses ideas and components drawn from **22 source projects** collected under [`../novel-tools/`](../novel-tools/) (see `docs/license-audit.md` for the full inventory). It is a sibling repository to [`../`](../) (`skill-evolution-studio`): the latter supplies the multi-agent self-evolution runtime that this project plans to consume as a sidecar orchestrator in Phase 3. This commit ships **only the framework skeleton, design docs, and stub packages** — no business logic, no production-ready inference code, no runnable end-to-end pipeline yet.

## 2. Status: FRAMEWORK v0.1.0

**Phase 0 — Design (this commit).** Complete: 8-layer architecture spec, Fusion Manifest JSON Schema v1.0.0, unified rule table (59 rules: 26 HARD / 31 SOFT / 2 INFO), license audit, sequence diagrams, rules.json patch draft, and three empty package skeletons.

**Phase 1 — Implementation.** **Pending V1.2 decision-circle vote** in the parent repo's decision-handoff. Phase 1 will not start until that vote lands. See `docs/novel-fusion-design.md` §6 for the 5-phase roadmap.

**What this means today**: you can read the design, run `scripts/check_fusion_manifest.py` against fixture manifests, and inspect empty package skeletons. You **cannot** generate a novel, train a model, or start a workflow. Don't try.

## 3. Architecture

Full spec: [`docs/novel-fusion-design.md`](docs/novel-fusion-design.md). The 8 layers:

| Layer | Name                | Responsibility                                       | Status     |
| ----- | ------------------- | ---------------------------------------------------- | ---------- |
| L1    | Data Layer          | Corpora, vector store, knowledge graph               | stub       |
| L2    | Model Layer         | LLM adapter, model routing, prompt templates         | stub       |
| L3    | Memory Layer        | Long-/short-term memory, retrieval, summarization    | stub       |
| L4    | Workflow Layer      | Task graph, state machine, branch/loop/exec          | stub       |
| L5    | Agent Layer         | Multi-agent collaboration, role-based tool use      | design     |
| L6    | Editor Layer        | Human-facing UI, draft review, revision UI (Node)    | placeholder |
| L7    | Evaluation Layer    | Quality metrics, judge agents, regression suite      | design     |
| L8    | Operations Layer    | Observability, rollback, rate limiting, audit        | design     |

## 4. Repository layout

```
novel-fusion/
├── README.md                       # this file
├── LICENSE                         # MIT
├── pyproject.toml                  # PEP 621 workspace metadata
├── CONTRIBUTING.md                 # contribution guide
├── CHANGELOG.md                    # release notes
├── docs/
│   ├── novel-fusion-design.md      # main design spec (8 layers, roadmap)
│   ├── fusion-manifest.schema.md   # JSON Schema v1.0.0
│   ├── ai-tic-unified-rule-table.md
│   ├── license-audit.md            # 22 source projects, per-license
│   ├── diagrams/
│   │   └── sequence-diagrams.md    # 5 Mermaid sequences
│   ├── adr/                        # Architecture Decision Records
│   └── rules-json-patch/           # patch for skill-evolution-studio
├── packages/
│   ├── llm-adapter/                # L2 stub
│   ├── memory/                     # L3 stub
│   └── workflow-engine/            # L4 stub
└── scripts/
    └── check_fusion_manifest.py    # 10-rule validator
```

## 5. Quick start

There is nothing to install yet. To clone and confirm you are in the right place:

```bash
git clone <repo-url> novel-fusion
cd novel-fusion
pwd     # should print the novel-fusion root
ls      # should show this README and the layout above
```

Phase 1 will add a real `pip install -e .` (or `uv sync`) step. Until then, the workspace metadata in [`pyproject.toml`](pyproject.toml) exists only so editors and tooling recognize the repo as a Python workspace.

## 6. Packages

| Package           | Layer | Path                            | Status (this commit)            |
| ----------------- | ----- | ------------------------------- | ------------------------------- |
| `llm-adapter`     | L2    | `packages/llm-adapter/`         | skeleton only — no adapters yet |
| `memory`          | L3    | `packages/memory/`              | skeleton only — no store yet    |
| `workflow-engine` | L4    | `packages/workflow-engine/`     | skeleton only — no engine yet   |

All three ship `src/` and `tests/` directories but contain no implementation files. Do not import them in Phase 0; Phase 1 will add real modules after the V1.2 vote.

## 7. Documentation index

| Doc                                                | Purpose                                          |
| -------------------------------------------------- | ------------------------------------------------ |
| [`docs/novel-fusion-design.md`](docs/novel-fusion-design.md)   | Main design spec, 8 layers, 5-phase roadmap |
| [`docs/fusion-manifest.schema.md`](docs/fusion-manifest.schema.md) | JSON Schema v1.0.0 for fusion manifests    |
| [`docs/ai-tic-unified-rule-table.md`](docs/ai-tic-unified-rule-table.md) | 59 unified rules (26 HARD / 31 SOFT / 2 INFO) |
| [`docs/license-audit.md`](docs/license-audit.md)   | License audit of all 22 source projects          |
| [`docs/diagrams/sequence-diagrams.md`](docs/diagrams/sequence-diagrams.md) | 5 Mermaid sequence diagrams              |
| [`docs/rules-json-patch/`](docs/rules-json-patch/) | Patch to merge into parent's `rules.json`       |
| [`docs/adr/`](docs/adr/)                           | Architecture Decision Records                    |

## 8. License

MIT — see [`LICENSE`](LICENSE). Copyright 2026 novel-fusion contributors. (Framework shell only; downstream content inherits per-source licenses — see `docs/license-audit.md`.)

## 9. Related projects

- **Parent runtime**: [`../`](../) (`skill-evolution-studio`) — supplies the multi-agent self-evolution runtime that novel-fusion plans to consume as a sidecar orchestrator.
- **22 source projects**: inventoried in `docs/license-audit.md`. Snapshots live under [`../novel-tools/`](../novel-tools/). They are read-only inputs to this fusion, not submodules.
- **Decision-circle handoff**: see `.workspaces/skill-evolution/.../decision-handoff.md` (parent repo) — V1.2 vote pending.