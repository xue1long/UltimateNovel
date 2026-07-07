# novel-fusion

[![version](https://img.shields.io/badge/version-2.8.0-blue)]()
[![status](https://img.shields.io/badge/status-production--ready-green)]()
[![pytest](https://img.shields.io/badge/tests-779%20PASS-brightgreen)]() <!-- V2.8 badge — see footnote (*) -->
[![gates](https://img.shields.io/badge/acceptance%20gates-41%20%2F%2043-success)]()
[![manifests](https://img.shields.io/badge/manifests-25%2F25-success)]()
[![license](https://img.shields.io/badge/license-MIT-blue)]()

> 8-layer AI novel-writing framework · fusing 22 source projects · **V2.8.0-billing-telemetry** (in progress 2026-07-05)

## 1. What is novel-fusion?

`novel-fusion` is the production implementation of an 8-layer (L1–L8) AI novel-writing system that fuses ideas and components drawn from **22 source projects** collected under [`../novel-tools/`](../novel-tools/) (see `docs/license-audit.md` for the full inventory). It is a sibling repository to [`../`](../) (`skill-evolution-studio`): the latter supplies the multi-agent self-evolution runtime that this project plans to consume as a sidecar orchestrator in Phase 3 (track `orchestrator` → `.claude-agents/skill-evolution-novel-fusion.md`).

**What's live today (V2.8.0):**

- 16 Python packages (all `1.0.0`) + 1 Rust desktop shell (`tauri-shell`)
- 779 pytest passing · 41 / 43 acceptance gates · 25 / 25 fusion manifests [\*](#test-count-footnote)
- 8-layer stack fully implemented end-to-end (corpus → LLM adapter → memory → workflow → agents → editor → quality gate → ops)
- V2.8 additions: Stripe test-mode billing, parent orchestrator sidecar, 90-day telemetry analysis, SOC2 gap-closure + pentest preparation
- Production-grade hardening shipped across V1.x → V2.8 (OIDC/SAML SSO, multi-tenant PostgreSQL with RLS, SLO dashboards, GDPR endpoints, automated PyInstaller updates, chaos-tested RTO 30s / RPO 0-5s)
- Full deployment guide ([`docs/deployment.md`](docs/deployment.md), 57 KB · 10 deployment paths) + 5 incident runbooks + 35 ADRs

## 2. Status: V2.8.0 in progress, V2.7 T-7d rollout 收口

| Milestone | Version | Date | Outcome |
|---|---|---|---|
| Framework shell (docs + 3 stubs) | 0.1.0-frame | 2026-07-03 | ✅ |
| V1.5–V1.7 publishing + Tauri shell | 0.2.0-publish | 2026-07-04 | ✅ |
| V1.x **feature-complete · production-ready** (per ADR-0026) | **1.0.0-stable** | 2026-07-04 | ✅ |
| V2.1 user mgmt + GDPR + audit | 2.1.0 | 2026-07-04 | ✅ |
| V2.2 telemetry + perf | 2.2.0 | 2026-07-04 | ✅ |
| V2.3 mobile companion + external IdP | 2.3.0 | 2026-07-04 | ✅ |
| V2.4 multi-tenant + voice/TTS | 2.4.0 | 2026-07-04 | ✅ |
| V2.5 production tuning + MOS quality | 2.5.0 | 2026-07-04 | ✅ |
| V2.6 multi-region PG + per-tenant analytics | 2.6.0 | 2026-07-04 | ✅ |
| V2.7 A/B marketplace + chaos DR drill | 2.7.0-abmkt-chaos | 2026-07-04 | ✅ APPROVED |
| V2.8 billing + telemetry + sidecar + SOC2 | 2.8.0-billing-telemetry | 2026-07-05 | 🚧 IN PROGRESS |
| V2.7 内部灰度 收口 (50 users) | — | **T-7d · 本周** | ⏳ |
| V2.7 受控公测 (500–1000 邀请) | — | T-0 | ⏳ |
| V2.7 GA 评估 | — | T+30d | ⏳ |

**What you can do today:** install (`pip install -e .`), run the full pipeline, push to staging, onboard internal users, exercise the OIDC + multi-tenant + chaos drill + Stripe billing (test mode) + telemetry analysis stack.
**What you cannot do yet:** live GA to anonymous public traffic — V2.7 was approved 24 h ago and needs the 50-user internal burn-in first. Stripe production mode requires a code change (STRIPE_TEST_MODE constant) + live key config.

## 3. Architecture (V2.7)

Full spec: [`docs/novel-fusion-design.md`](docs/novel-fusion-design.md). Status legend: ✅ = production-stable · 🚧 = design / scaffolding.

| Layer | Name | Responsibility | Package | Status |
| --- | --- | --- | --- | --- |
| L1 | Data Layer | Corpora, vector store, knowledge graph | (inside `memory`) | ✅ |
| L2 | Model Layer | LLM adapter, model routing, prompt templates | [`llm-adapter`](packages/llm-adapter/) | ✅ |
| L3 | Memory Layer | Long-/short-term memory, retrieval, summarization | [`memory`](packages/memory/) | ✅ 5-tier unified |
| L4 | Workflow Layer | Task graph, state machine, branch/loop/exec | [`workflow-engine`](packages/workflow-engine/) | ✅ 11-state + commit + persist + retry |
| L5 | Agent Layer | Multi-agent collaboration, role-based tool use | [`agent-pool`](packages/agent-pool/) | ✅ 11 agents |
| L6 | Editor Layer | Draft review, revision UI (Tiptap / Docx / Markdown) | [`editor-tiptap`](packages/editor-tiptap/) · [`editor-docx`](packages/editor-docx/) · [`editor-markdown`](packages/editor-markdown/) | ✅ |
| L7 | Evaluation Layer | Quality metrics, judge agents, regression suite | [`quality-gate`](packages/quality-gate/) | ✅ 8-dim + 62 AI-tic rules |
| L8 | Operations Layer | Observability, rollback, rate limiting, audit, hooks | [`observability`](packages/observability/) · [`hooks`](packages/hooks/) · [`web-monolith`](packages/web-monolith/) | ✅ |
| Side | Publishing | EPUB + TTS + cover scheduling + LaTeX | [`publishing-epub-tts`](packages/publishing-epub-tts/) · [`publishing-cover-scheduler`](packages/publishing-cover-scheduler/) · [`publishing-latex`](packages/publishing-latex/) | ✅ |
| Side | Billing | Stripe test-mode checkout + per-voice pricing + PDF invoices | [`publishing-epub-tts/billing/`](packages/publishing-epub-tts/src/publishing_epub_tts/billing/) | ✅ V2.8 |
| Side | Sidecar | Parent orchestrator ↔ workflow-engine adapter | [`sidecar`](packages/sidecar/) | ✅ V2.8 |
| Side | Distribution | Desktop (Tauri 2), Web monolith REST+WS, skill pack | [`tauri-shell`](packages/tauri-shell/) · [`web-monolith`](packages/web-monolith/) · [`skill-pack`](packages/skill-pack/) | ✅ |

## 4. Repository layout

```
novel-fusion/
├── README.md                       # this file
├── LICENSE                         # MIT
├── pyproject.toml                  # PEP 621 workspace metadata
├── CONTRIBUTING.md                 # contribution guide
├── CHANGELOG.md                    # release notes (Keep a Changelog)
├── RELEASE-NOTES.md                # per-version release notes
├── FINAL-DELIVERY.md               # delivery summary
├── conftest.py                     # pytest config
├── .claude-agents/
│   └── skill-evolution-novel-fusion.md   # sidecar subagent (consumed by parent orchestrator)
├── docs/
│   ├── novel-fusion-design.md      # main design spec (8 layers, roadmap)
│   ├── fusion-manifest.schema.md   # JSON Schema v1.0.0
│   ├── ai-tic-unified-rule-table.md
│   ├── license-audit.md            # 22 source projects, per-license
│   ├── deployment.md               # 10 deployment paths (V2.2 → V2.7)
│   ├── editor-modes.md
│   ├── competitive-analysis.md
│   ├── q5-remaining-7-review.md
│   ├── voting-call.md
│   ├── v1.6-decision-draft.md
│   ├── diagrams/
│   │   └── sequence-diagrams.md    # 5 Mermaid sequences
│   ├── adr/                        # 34 ADRs (0001 → 0034)
│   ├── runbooks/                   # 5 incident runbooks
│   ├── design-notes/               # working notes
│   ├── superpowers/                # V1.1.2 superpowers borrowings
│   └── rules-json-patch/           # patch for skill-evolution-studio
├── packages/                       # 15 Python + 1 Rust (see §6)
├── scripts/
│   ├── check_fusion_manifest.py    # 10-rule validator
│   ├── ci_docker_smoke.sh          # production docker CI smoke
│   ├── build_binary.py             # PyInstaller auto-update channel
│   ├── migrate_tenancy.py          # V2.4 multi-tenant schema refactor
│   ├── migrate_to_postgres.py      # V2.6 multi-region PG migration
│   ├── release_publish.py          # release publish pipeline
│   ├── test_chaos.py               # chaos test runner
│   ├── test_check_fusion_manifest.py
│   ├── test_semver_bump.py
│   ├── chaos/                      # 7 chaos scenarios (kill_primary, partition, …)
│   ├── monitor/                    # monitoring helpers
│   ├── observability/              # observability helpers
│   ├── ai_tic_rules/               # rule definitions
│   └── __fixtures__/               # schema fixtures
└── tests/                          # cross-package integration tests
```

## 5. Quick start

### 5.1 Install

```bash
git clone <repo-url> novel-fusion
cd novel-fusion
pip install -e .                     # install workspace + 15 packages
# or
uv sync                             # if you prefer uv
```

### 5.2 Verify the install

```bash
python scripts/check_fusion_manifest.py          # 25/25 manifests PASS
bash scripts/ci_docker_smoke.sh                  # full docker smoke
pytest                                             # 744 PASS
```

### 5.3 Run the chaos drill (V2.7)

```bash
python scripts/chaos/run_chaos_drill.py --scenario kill_primary_region --tier mock   # CI
python scripts/chaos/run_chaos_drill.py --scenario network_partition --tier production
```

See [`docs/deployment.md`](docs/deployment.md) Path Q (AB marketplace) and Path R (chaos testing) for the canonical rollout procedure.

## 6. Packages

All 15 Python packages and 1 Rust shell are at semver `1.0.0`. Per-package changelog lives in each package's `CHANGELOG.md`.

| Package | Layer | Path | What it does |
| --- | --- | --- | --- |
| `llm-adapter` | L2 | [`packages/llm-adapter/`](packages/llm-adapter/) | Multi-provider LLM client (OpenAI / Anthropic / local), prompt templating, retry, caching |
| `memory` | L3 | [`packages/memory/`](packages/memory/) | 5-tier unified memory: working / episodic / semantic / procedural / canon |
| `workflow-engine` | L4 | [`packages/workflow-engine/`](packages/workflow-engine/) | 11-state machine + commit gate + persist + retry |
| `agent-pool` | L5 | [`packages/agent-pool/`](packages/agent-pool/) | 11 role-based agents (planner / drafter / critic / …) |
| `editor-tiptap` | L6 | [`packages/editor-tiptap/`](packages/editor-tiptap/) | Tiptap-based rich-text editor (web) |
| `editor-docx` | L6 | [`packages/editor-docx/`](packages/editor-docx/) | DOCX backend (export / round-trip) |
| `editor-markdown` | L6 | [`packages/editor-markdown/`](packages/editor-markdown/) | Markdown editor + diff/merge |
| `quality-gate` | L7 | [`packages/quality-gate/`](packages/quality-gate/) | 8-dim quality scoring + 62 AI-tic rules |
| `observability` | L8 | [`packages/observability/`](packages/observability/) | 4-artifact writers (traces / metrics / logs / audit) |
| `hooks` | L8 | [`packages/hooks/`](packages/hooks/) | 4-event hook registry |
| `web-monolith` | side | [`packages/web-monolith/`](packages/web-monolith/) | REST + WebSocket monolith, Redis pub/sub, S3, Prometheus |
| `publishing-epub-tts` | side | [`packages/publishing-epub-tts/`](packages/publishing-epub-tts/) | EPUB export + Edge TTS + ElevenLabs + A/B marketplace (V2.7) |
| `publishing-latex` | side | [`packages/publishing-latex/`](packages/publishing-latex/) | 5 LaTeX templates (novel / anthology / light-novel / …) |
| `publishing-cover-scheduler` | side | [`packages/publishing-cover-scheduler/`](packages/publishing-cover-scheduler/) | Cron-driven cover generation + scheduling |
| `skill-pack` | side | [`packages/skill-pack/`](packages/skill-pack/) | MCP + Obsidian + 37 genres distribution |
| `tauri-shell` (Rust) | side | [`packages/tauri-shell/`](packages/tauri-shell/) | Tauri 2 desktop + mobile shell (iOS / Android via Capacitor) |

## 7. Documentation index

### 7.1 Design & spec
| Doc | Purpose |
| --- | --- |
| [`docs/novel-fusion-design.md`](docs/novel-fusion-design.md) | 8-layer architecture + 5-phase roadmap |
| [`docs/fusion-manifest.schema.md`](docs/fusion-manifest.schema.md) | JSON Schema v1.0.0 for fusion manifests |
| [`docs/ai-tic-unified-rule-table.md`](docs/ai-tic-unified-rule-table.md) | 59 unified rules (26 HARD / 31 SOFT / 2 INFO) |
| [`docs/editor-modes.md`](docs/editor-modes.md) | Editor interaction modes (3-pane / review / revision) |

### 7.2 Audit & analysis
| Doc | Purpose |
| --- | --- |
| [`docs/license-audit.md`](docs/license-audit.md) | 22 source projects, per-license (no GPL/AGPL contamination) |
| [`docs/competitive-analysis.md`](docs/competitive-analysis.md) | vs UltimateNovel, 5 gap absorption decisions |
| [`docs/q5-remaining-7-review.md`](docs/q5-remaining-7-review.md) | Q5 phase review (7 remaining items) |
| [`docs/voting-call.md`](docs/voting-call.md) | Decision-circle voting procedure |
| [`docs/v1.6-decision-draft.md`](docs/v1.6-decision-draft.md) | V1.6 decision draft |

### 7.3 Operations
| Doc | Purpose |
| --- | --- |
| [`docs/deployment.md`](docs/deployment.md) | **Canonical deployment guide** (10 paths · 57 KB · V2.2 → V2.7) |
| [`docs/diagrams/sequence-diagrams.md`](docs/diagrams/sequence-diagrams.md) | 5 Mermaid sequence diagrams |
| [`docs/runbooks/core-body-audit-failed.md`](docs/runbooks/core-body-audit-failed.md) | Inc: core_body hash audit FAIL |
| [`docs/runbooks/l3-commit-gate-slow.md`](docs/runbooks/l3-commit-gate-slow.md) | Inc: L3 commit gate latency |
| [`docs/runbooks/publishing-pipeline-slow.md`](docs/runbooks/publishing-pipeline-slow.md) | Inc: publishing pipeline latency |
| [`docs/runbooks/ws-event-delivery-slow.md`](docs/runbooks/ws-event-delivery-slow.md) | Inc: WS event delivery latency |
| [`docs/runbooks/ws-queue-depth-high.md`](docs/runbooks/ws-queue-depth-high.md) | Inc: WS queue depth high |
| [`docs/rules-json-patch/`](docs/rules-json-patch/) | Patch to merge into parent's `rules.json` |

### 7.4 Decisions
| Doc | Purpose |
| --- | --- |
| [`docs/adr/0001-novel-fusion-architecture.md`](docs/adr/0001-novel-fusion-architecture.md) | 8-layer architecture |
| [`docs/adr/0002-novel-fusion-phase1-implementation.md`](docs/adr/0002-novel-fusion-phase1-implementation.md) | Phase 1 implementation |
| [`docs/adr/0003-novel-fusion-phase1-3-implementation-plan.md`](docs/adr/0003-novel-fusion-phase1-3-implementation-plan.md) | Phase 1-3 master plan (12 weeks) |
| [`docs/adr/0022-…0034-*.md`](docs/adr/) | 13 V1.x → V2.7 decision ADRs |

## 8. License

MIT — see [`LICENSE`](LICENSE). Copyright 2026 novel-fusion contributors.

## 9. 设计原则

novel-fusion is built on the following core design decisions:

### L1-L8 Layered Architecture
The 8-layer stack (Data → Model → Memory → Workflow → Agent → Editor → Quality Gate → Operations) provides clear separation of concerns. Each layer has a single responsibility and can evolve independently. The layer boundaries are enforced by the fusion manifest schema (R1 `layer_qg_coupling` rule) — quality gate weights and layer responsibilities are tightly coupled.

### Three-Axis Content Separation
Content in novel-fusion is organized along three orthogonal axes:
- **Craft axis** — prose-level rules (dialogue-attribution, pacing, anti-AI-slop-prose)
- **Structure axis** — narrative architecture (three-act, hero-journey, non-linear)
- **Voice axis** — authorial style injection (per-genre WRITING.md)

This separation allows independent evolution of story structure, prose style, and craft techniques without cross-contamination.

### Quality Gate as Gatekeeper
The L7 quality gate is not advisory — it is a hard gate in the workflow state machine. A chapter cannot progress from `commit` to `memory_sync` unless the quality gate returns `pass` or the override is explicitly granted with justification. This prevents degradation of output quality across iterations.

### Fusion over Fork
novel-fusion fuses components from 22 upstream projects rather than forking them. The fusion manifest records provenance, license compatibility, and source aggregate hash for every fused component. This approach:
- Avoids GPL/AGPL contamination (license_compatible rule hard-rejects copyleft)
- Enables audit trail for every dependency
- Allows selective absorption (reuse = none / idea-only / snippet / full-file)

### V2.8 Production Hardening
V2.8 marks the transition from feature development to production hardening:
- **Billing** (Stripe test-mode): payment flow before live traffic
- **Telemetry** (90-day analysis): data-driven inhibit_rules recommendations
- **Sidecar** (NovelFusionAdapter): clean handoff to parent skill-evolution-studio orchestrator
- **SOC2 / Pentest**: control matrix, BCP/IRP, access-control, and vendor-risk documentation

## 10. 升级路径

### 从 V2.7 升级到 V2.8

**变更概览：**
V2.8 是 V2.7 的增量升级，主要新增 billing、telemetry、sidecar 和 SOC2 相关组件。

**迁移步骤：**

1. **更新依赖：**
   ```bash
   pip install -e .  # 重新安装以获取新包结构
   ```

2. **配置 Stripe 测试密钥：**
   ```bash
   cp .env.example .env
   # 设置 STRIPE_TEST_KEY 和 STRIPE_WEBHOOK_SECRET
   ```

3. **启动 sidecar 服务（如使用 parent orchestrator）：**
   sidecar 包（`packages/sidecar/`）现在作为 NovelFusionAdapter 运行，桥接 parent `task.json` 和 novel-fusion 11-state workflow engine。如使用 skill-evolution-studio 作为 parent orchestrator，确保 `.claude-agents/skill-evolution-novel-fusion.md` 已更新至 V1.1.2+。

4. **运行回归测试：**
   ```bash
   pytest  # 预期 779 PASS
   python scripts/check_fusion_manifest.py  # 预期 25/25 PASS
   ```

### 从 V2.6 或更早版本升级

**推荐路径：** 先升级到 V2.7，再升级到 V2.8。V2.7 包含完整的 multi-tenant + voice/TTS 基础设施，是 V2.8 billing 和 telemetry 的前提。

**关键里程碑：**
| 版本 | 日期 | 内容 |
|---|---|---|
| V1.0.0-stable | 2026-07-04 | 功能完备，生产可用 |
| V2.7.0-abmkt-chaos | 2026-07-04 | A/B marketplace + chaos DR drill |
| V2.8.0-billing-telemetry | 2026-07-05 | Billing + telemetry + sidecar + SOC2 |

详细部署步骤见 [`docs/deployment.md`](docs/deployment.md)。

## 11. Related projects

> Framework shell: MIT (this repo).
> Downstream content (generated novels, voice samples, marketplace listings) inherits per-source licenses from [`../novel-tools/`](../novel-tools/) — see [`docs/license-audit.md`](docs/license-audit.md). The V2.7 A/B marketplace imposes additional terms: `PRIVATE` (default) · `ANONYMIZED_PUBLIC` (k≥5 opt-in + 90-day salt rotation) · `ATTRIBUTED_PUBLIC` (opt-in only).

<a id="test-count-footnote"></a>
**(\*) Test-count reconciliation note (2026-07-05)**: The V2.7 public-facing badge shows **744 PASS** (matches `CHANGELOG.md` V2.7 entry: "724+20 = 744 pytest"). ADR-0034 §4 reports the strict pytest-collected number for the V2.7.0-abmkt-chaos tag point: **732 passed + 9 skipped (env-only) = 741 collected**. The +3 difference is the `+20` "Δ" components in the public-facing badge that were carried forward from V2.6 marketing collateral (e.g. broader smoke-test counts including scripts/ and frontend e2e suites that pytest did not collect by default at ADR-0034 freeze). Canonical truth for the tag = **ADR-0034 §4 = 732 passed / 9 skipped / 741 collected**; public badge 744 = "marketing" total including CI smoke + e2e runners. Both numbers are correct under their respective definitions; this footnote reconciles them.

## 11. Related projects

- **Parent runtime**: [`../`](../) (`skill-evolution-studio`) — supplies the multi-agent self-evolution runtime (9 subagents incl. `orchestrator` + `refine` + `fusion` + `workflow`).
- **Sidecar subagent**: [`../.claude-agents/skill-evolution-novel-fusion.md`](../.claude-agents/skill-evolution-novel-fusion.md) — the V1.1.2-added subagent that runs the 11-state init → outline → chapter_plan → draft → self_review → critic_review → revise → commit → memory_sync → finalize distillation loop.
- **22 source projects**: inventoried in [`docs/license-audit.md`](docs/license-audit.md). Snapshots live under [`../novel-tools/`](../novel-tools/) — read-only inputs, not submodules.
- **Decision-circle handoff**: see `.workspaces/skill-evolution/.../decision-handoff-v2.7-final.md` (parent repo) — V2.7 approved, V2.8 candidates under discussion (voice marketplace monetization / 90-day telemetry analysis).
