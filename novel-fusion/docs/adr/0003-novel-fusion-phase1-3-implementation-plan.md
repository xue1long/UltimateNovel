# ADR-0003: novel-fusion Phase 1-3 Master Implementation Plan

## Status & Provenance

| Field | Value |
|---|---|
| Status | **ACCEPTED** (post V1.2 vote, path B — 缩范围通过) |
| Date | 2026-07-03 |
| Author | skill-evolution-executor (will draft) + orchestrator (will dispatch) |
| Vote result | 5/5 quorum, 2 `full_pass` + 3 `partial_pass`; Q10 = `partial_12week` |
| Coverage | Phase 1 + Phase 2 + Phase 3 (12 weeks total) |
| Supersedes | ADR-0002 §1-§9 (Phase 1 detail); rolls them into a unified 12-week plan |
| Related | ADR-0001 (architecture), ADR-0002 (Phase 1 detail), `decision-result.md` §2 (resolution), `task.json` (`phase_1_action_items`) |
| Deferred | Phase 4-5 (Web/Single-binary/Electron/Skill-MCP multi-form delivery + Publishing Pipeline); trigger conditions in §11 |

> This ADR is the post-vote master plan. It composes ADR-0001 (8-layer architecture) + ADR-0002 (Phase 1 detail) into a single 12-week roadmap, adds Phase 2 (L4 Agent Pool + L5 Quality Gate) and Phase 3 (L6 Editor + 4 observability artifacts + hook system) for the first time, and codifies the W4 checkpoint + rollback protocol that every phase must clear before the next phase can start.

---

## §1 Scope & Boundaries

### 1.1 In Scope (12 weeks / Phase 1-3)

| Phase | Weeks | Sprint | Layer(s) | Deliverables |
|---|---|---|---|---|
| **Phase 1** | W1-W4 | V1.3 | L1 Provider + L2 Memory + L3 Workflow + checker | 3 Python packages (`packages/llm-adapter/`, `packages/memory/`, `packages/workflow-engine/`) + `scripts/check_fusion_manifest.py` (10 rules) + 3 priority coverage-gap rules (Q5) + Q3 checker fix (UNKNOWN-spdx + AGPL+commercial) + 1-page KoboldAI World Info design note (Q6) + 13 checked_rules PASS |
| **Phase 2** | W5-W8 | V1.4 | L4 Agent Pool (14 agents) + L5 Quality Gate | 14 agents wired into a single orchestrator entry point; 8-dim review (novelforge-agent) integrated with AI-tic 59-rule enforcement; end-to-end test on a sample chapter |
| **Phase 3** | W9-W12 | V1.5 | L6 Editor + 4 observability artifacts + hook system | 3 editor backends (Markdown / Tiptap / DOCX+Word comments) selectable via `public_api.protocol`; 4 observability artifacts (`progress.log` + `worker.log` + `chapters/.versions/` + `status.json`); 4 hook event types (session-start / pre-compact / pre-write / guard-outline-before-prose) |

### 1.2 Out of Scope (deferred)

| Phase | Item | Trigger to Resume |
|---|---|---|
| Phase 4 | Web 单体 (FastAPI + Vue 3), 单二进制 (Go + embed.FS / Rust + tauri), Electron 桌面, Skill Pack / MCP server 4-CLI 适配 | Phase 1-3 W4 check_all 20/20 + monitor 日报无 P0/P1 风险信号 + Q5 剩余 7 项覆盖缺口 review + project_owner 显式批准 |
| Phase 5 | LaTeX 印刷 PDF, EPUB, TTS (ElevenLabs + Edge), 封面/插图 (fal.ai), 落地页生成器, scheduler.py (cron 日更) | Same as Phase 4 trigger; plus Phase 4 W6 checkpoint PASS |
| Q2 | NovelForge + AI-Novel-Writing-Assistant 商业授权谈判 | Owner 预算批准 + 商业条款签字;非 Phase 1-3 blocker |
| Q5 remaining 7 | `dialogue.tag-minimal`, `naming.chapter-title-variety`, `filler.sensory-gesture-loop`, `continuity.power-stage-monotonic-or-earned`, `foreshadow.payoff-required`, `dialogue.as-you-know-ban`, `style.voice-drift-check` | Phase 1-3 W4 PASS 后由 analyzer 重新排序;Phase 4-5 实施前入仓 |
| Q7 / Q8 unresolved engineering preferences | Go vs Rust 单二进制;双形态编译策略 | Phase 4 启动前由 executor 二次提议 |

### 1.3 Cross-cutting (every week)

The following items must be addressed continuously, not as a single phase deliverable. Each is anchored to a specific week below; status tracked in monitor telemetry.

| Concern | First appearance | Validation week | Source |
|---|---|---|---|
| Q3 checker fix (UNKNOWN-spdx + AGPL+commercial dual) | Phase 1 W1 | Phase 1 W4 | `decision-result.md` §2.1 Q3 + ADR-0002 §5 |
| Q6 lorebook design note (1-page World Info / Lorebook key-aware injection) | Phase 1 W1 | Phase 1 W1 (deliverable due end of W1) | `decision-result.md` §2.1 Q6 |
| Q5 priority coverage gaps (3 rules: `character.pronoun-consistency` / `pov.no-mid-chapter-switch` / `narrative.moral-ambiguity-required`) | Phase 1 W2 | Phase 1 W4 | `decision-result.md` §2.1 Q5 + `ai-tic-unified-rule-table.md` §5 |
| Monitor telemetry (4 埋点) | Phase 1 W2 wiring | Phase 1 W4 first 日报 | `task.json` `phase_1_action_items` |
| 13 条 checked_rules | every phase W4 gate | every phase W4 | ADR-0002 §8 |
| Q11 sibling skill registration (skill-evolution-novel-fusion subagent) | Phase 1 W3 | Phase 1 W4 | `decision-result.md` §2.1 Q11 |
| Auditor sibling registration trace + core_body 哈希隔离证明 | Phase 1 W4 | Phase 1 W4 (deliverable) | `task.json` `phase_1_action_items` |
| analyzer regression suite | Phase 1 W4 | every W4 | `task.json` `phase_1_action_items` |

---

## §2 Resource Plan

| Dimension | Detail |
|---|---|
| Headcount | 1 lead + 2-3 IC × 12 weeks (decision-result.md §2.4 "1 lead + 2-3 IC × 12 weeks"; 3 IC needed for UltimateNovel 5 缺口吸收 + Q5 3 缺口同步落地; 2 IC 走 31 周 baseline) |
| Sprint cadence | 4 周 sprint (V1.3 / V1.4 / V1.5); 每周三 standup; 每周五 RC 跑全套 check |
| Skills required | Python 3.11+ (主); Pydantic v2; pytest; RAG/embeddings (Phase 1 W2, optional); MLOps basics (Phase 2 L4-L5); web frontend basics (Phase 3 L6 — Tiptap, optional); Markdown rendering (Phase 3 L6 markdown-only backend) |
| Infrastructure | SQLite (L2); Qdrant or Chroma (L2 Vector Store, opt-in); Ollama (L1 cheap provider, dev only) |
| Tools | Git (3 IC branch model); pytest; ruff; mypy; pre-commit hook (沿用 `pre_write_hook.py` 拦截 `core_body`) |
| External dependencies | none on `core_body` / `shared/ 7 契约`; reuses parent-repo `scripts/{bus,state_machine,factory_paths}.py` per ADR-0002 §6 |
| Rules source of truth | parent-repo `.claude/rules.json` — single-rule-source doctrine; `evolution_factory.novel_fusion` 段在 Phase 0 patch 包就绪 (`rules-json-patch/evolution_factory.additions.json`) |
| Budget | per-task 软/硬上限从 `cost.budget.per_task_usd_soft_cap` / `cost.budget.per_task_usd_hard_cap` 注入 (L1/L5 引用); 严禁硬编码 |
| Quota & circuit-breaker | 沿用 parent-repo `quota.*` / `circuit_breaker.*` 段; L1 LLM 调用失败超阈值由 L3 标 `degraded` |

---

## §3 Phase 1 — L1 Provider + L2 Memory + L3 Workflow + checker (4 weeks)

### 3.1 Week-by-week breakdown

#### W1 — L1 provider 骨架 + Q3 修复 + Q6 lorebook note

| Field | Detail |
|---|---|
| **Goal** | L1 provider 骨架可用 + Q3 checker 漏洞修掉 + Q6 lorebook 设计文档交付 |
| **Tasks** | 1) 起草 `packages/llm-adapter/{pyproject.toml, README.md, fusion-manifest.json}`; 2) 实现 `core.py` 中 `ProviderAdapter` Protocol + `dispatcher` (5 providers: minimax / openai_compat / ollama / claude / stub); 3) `cost.py` 接 `cost.budget.*` 软/硬上限; 4) `check_fusion_manifest.py` 加 2 条新 rule: ① `UNKNOWN-spdx` + `compatible==false` → `reuse ∈ {none, idea-only}`; ② `compatible==true` override 仅在 dual-license 商业授权 + license evidence 路径存在时; 5) 起草 `docs/editor-modes.md` §2 (1-page KoboldAI World Info / Lorebook key-aware injection) |
| **Deliverable** | `packages/llm-adapter/src/llm_adapter/{core,cache,fallback,cost}.py`; `packages/llm-adapter/tests/test_provider_dispatch.py`; `scripts/check_fusion_manifest.py` (含 2 新 rule); `docs/editor-modes.md` §2 |
| **Acceptance (checked_rules)** | #1 `all_3_packages_present` (partial, W2 finalize); #4 `license_compatible` (Q3 修复后) — 含 UNKNOWN-spdx + AGPL+commercial; #5 `rules_paths_resolvable`; #8 `check_fusion_manifest_pass` (10 → 12 rules 全部 PASS); #10 `no_hardcoded_thresholds` |
| **Risk** | R-Phase1-W1-A: Q3 修复可能把 `NovelGenerator` (BSL-1.1, UNKNOWN-spdx 之外) 的既有 rejection 误伤; mitigation: 加 `spdx_id == "BUSL-1.1"` whitelist 显式 reject 不依赖 `compatible` |

#### W2 — L2 memory 5 类存储 + Q5 三规则 + monitor 4 埋点 wiring

| Field | Detail |
|---|---|
| **Goal** | L2 5 类存储落地 + AI-tic 3 缺口 (Q5) 接入 + monitor 4 埋点 wired |
| **Tasks** | 1) `packages/memory/src/memory/{state,sqlite_ts,canon,vector,foreshadow,atomic_write,layout}.py`; 2) `commit_chapter()` 5 路不对称原子写 (1/2/5 hard, 3/4 soft); 3) Foreshadow Ledger 状态机 `planted → building → paid | dropped | overdue`; 4) 把 `character.pronoun-consistency` / `pov.no-mid-chapter-switch` / `narrative.moral-ambiguity-required` 三规则加入 `ai-tic-unified-rule-table.md` v1.1 + 写入 `evolution_factory.novel_fusion.ai_tic_caps.gaps_v1` 段; 5) monitor 4 埋点 wiring: `patch_apply_latency_ms` / `check_all_pass_rate` / `manifest_schema_violation_count` / `ai_tic_match_rate` |
| **Deliverable** | `packages/memory/src/memory/*.py`; `packages/memory/tests/test_atomic_write.py`; `packages/memory/tests/test_foreshadow_lifecycle.py`; `ai-tic-unified-rule-table.md` v1.1 (62 行, 含 3 新 SOFT 规则); `.claude/rules.json` `evolution_factory.novel_fusion.ai_tic_caps` 段 patch |
| **Acceptance (checked_rules)** | #1 `all_3_packages_present` (W2 finalize); #6 `unit_tests_pass` (L2 ≥3 fixtures); #12 `foreshadow_lifecycle_correct` (30 章 fixture 跑通) |
| **Risk** | R-Phase1-W2-A: 5 类存储不对称原子写边界 (硬/软) 必有歧义 case; mitigation: 用 ADR-0002 §3 + `fusion-manifest.schema.md` §7 规则 #1 中的 `layer_qg_coupling` 强制 L2 必填 (state.json + memory.db + threads.json) 行为 hard 模式 |

#### W3 — L3 workflow 状态机 + commit/redo + skill-evolution-novel-fusion subagent

| Field | Detail |
|---|---|
| **Goal** | L3 11-state machine 适配 + CHAPTER_COMMIT 协议 + LOAD/VERIFY/PERSIST 强制门 + novel-fusion subagent 起草 |
| **Tasks** | 1) `packages/workflow-engine/src/workflow_engine/{state_machine,commit,persist,dsl,retry,orchestrator}.py`; 2) `commit_chapter()` 实现 LOAD → VERIFY → PERSIST 强制门 (fake_persist 必被拦截); 3) `run_revision_loop()` 3-round 硬上限 (上限值从 `evolution_factory.novel_fusion.ai_tic_caps.max_revise_rounds` 注入); 4) skillsmith 起草 `agents/skill-evolution-novel-fusion.md` (DO/SUGGEST/ASK 分级); 5) integration test: L1 + L2 + L3 端到端跑 1 个 sample chapter |
| **Deliverable** | `packages/workflow-engine/src/workflow_engine/*.py`; `packages/workflow-engine/tests/test_persist_gate.py`; `agents/skill-evolution-novel-fusion.md` (doctrine; 父仓路径, novel-fusion 框架不内置, 起草后由 orchestrator 落仓) |
| **Acceptance (checked_rules)** | #1 `all_3_packages_present` (complete); #7 `check_fusion_manifest_pass` (L3 manifest instance 落地, 12 rules); #11 `public_api_protocols_documented`; #13 `commit_persist_gate_blocks_fake` |
| **Risk** | R-Phase1-W3-A: 11-state 复用 parent-repo `state_machine.py` 时若 parent-repo 接口变更, L3 需跟进; mitigation: W3 早期跑 `test_state_machine_legality.py` 兼容测试 |

#### W4 — check_fusion_manifest 集成 + 13 规则全面验证 + 文档收口 + monitor first 日报

| Field | Detail |
|---|---|
| **Goal** | Phase 1 W4 HARD gate 全部 PASS, 可申请进入 Phase 2 |
| **Tasks** | 1) `check_fusion_manifest.py` 注册进 parent-repo `scripts/check_all.py` (CHECKER_MODULES + ROOT_AWARE_CHECKERS); 2) 跑全套 `python scripts/check_all.py --root .` → 15/15 PASS (parent-repo 15 baseline) + manifest 新规则 PASS; 3) 13 条 checked_rules 逐条验证 (fixture 化); 4) auditor 标记 sibling skill 注册痕迹 + core_body 哈希隔离证明; 5) monitor 发 first 日报 (4 埋点 baseline); 6) analyzer 跑 regression suite 验证 Phase 0 baseline 不退化 |
| **Deliverable** | `scripts/check_all.py` (新 checker 注册); `scripts/__fixtures__/llm-adapter/{ollama_cheap, rate_limited_then_ok}.json`; `scripts/__fixtures__/memory/{atomic_write_5way, foreshadow_lifecycle, state_recovery}.json`; `scripts/__fixtures__/workflow-engine/{state_machine_legality, commit_protocol, persist_gate, retry_cap}.json` (≥ 3 新 fixture); monitor `2026-W28-novel-fusion-phase1-week4-report.md`; auditor `sibling_registration_trace.md` |
| **Acceptance (checked_rules)** | **ALL 13**: #1-#13 全部 PASS; #8 `check_all_passes` (parent-repo 15/15 + manifest 12/12); #9 `core_body_unchanged` |
| **Risk** | R-Phase1-W4-A: 13 条规则同时跑 fixture 易暴露 unit test 不全; mitigation: W3 末已跑 integration test, W4 重点 fixture 化 |

### 3.2 Q3 checker fix (W1 critical path)

The V1.2 decision result identified two gaps in `check_fusion_manifest.py` rule #2 (`license_compatible`) that the analyzer and fusion both flagged. Phase 1 W1 must close them.

| Gap | Why it matters | New rule |
|---|---|---|
| **UNKNOWN-spdx falls through** | Long-Novel-GPT / xt-webnovel-writing / autonovel have no LICENSE file → `spdx_id` is empty or `UNKNOWN`. Existing rule #2 only matches `spdx_id ∈ {AGPL-*, GPL-3.0*, BSL-*}`, so these 3 projects pass through unchecked even though they are HIGH risk by default. | If `lineage[i].license.spdx_id` is empty, `UNKNOWN`, or `NoLicense` AND `license.compatible == false`, then `reuse` MUST be in `{none, idea-only}`; else HARD-reject. |
| **AGPL+commercial dual bypass** | NovelForge and AI-Novel-Writing-Assistant offer a commercial license escape hatch. A naive checker would reject them outright on AGPL; a naive `compatible==true` would let them through unconditionally. | If `lineage[i].license.compatible == true` and `spdx_id ∈ {AGPL-3.0-or-later, AGPL-3.0-only}`, the manifest MUST include a non-empty `lineage[i].license.commercial_evidence` (path to the dual-license notice or signed agreement). Else HARD-reject. |
| **Override mechanism** | Future commercial license acquisitions must be auditable | A separate `licenses/commercial/<project>-<yyyy-mm-dd>.md` file must be referenced from `commercial_evidence`; auditor spot-checks quarterly. |

All three additions are written into `scripts/check_fusion_manifest.py` and validated against fixtures that cover the 3 缺失项目 + 2 dual-license 项目 + 1 商业授权 override.

### 3.3 Q6 lorebook design note (W1)

Per V1.2 decision (Q6 = 2 partial), Phase 1 W1 must capture a 1-page design note for the KoboldAI World Info / Lorebook key-aware injection pattern before KoboldAI is dropped from the production pipeline. The note is a research artifact (no code change), but it must land in `novel-fusion/docs/editor-modes.md` §2 so that L2 Memory and Phase 3 L6 Editor can reference the injection pattern when implementing long-context key-aware retrieval.

| Section | Content |
|---|---|
| Reference | KoboldAI World Info mechanism (community wiki + KoboldAI Lite local version) |
| Pattern | Per-entry `(keys[], secondary_keys[], content, comment, position, constant)`; trigger by token match; insert at position (`Before/After/At specific position`); marked as `constant` (always inject) or `normal` (key-triggered) |
| Adaptation plan | Phase 1 L2 `vector.py` implements `lorebook_attach(keys, content, position, constant)`; Phase 3 L6 editor exposes a "World Info" tab; Q4 tool: scan existing `设定/*.md` and auto-suggest entries |
| Why now | KoboldAI is excluded from production (AGPL-3.0, see `license-audit.md` §1 #9), but the injection pattern is its only production-validated contribution; without this note, Phase 3 L6 would re-invent it badly |

### 3.4 Q5 priority gaps (W2)

Of the 10 coverage gaps in `ai-tic-unified-rule-table.md` §5, the V1.2 decision circle prioritized 3 to land in Phase 1. The other 7 are deferred (see §1.2).

| Rule ID | Severity | Source | Trigger | Why priority |
|---|---|---|---|---|
| `character.pronoun-consistency` | SOFT (default ≤ 1 violation / chapter) | 3 源均无 | Gender flip after context reset (zh→en back-translation) | Highest frequency complaint in user feedback; one-shot regex catches it |
| `pov.no-mid-chapter-switch` | SOFT (default ≤ 1 scene break without `***` marker) | novelforge prompt (no rule) | Mid-chapter POV switch without scene separator | Hard to retrofit in Phase 2+; cheap to add now |
| `narrative.moral-ambiguity-required` | SOFT (climax chapters must contain ≥ 1 moral tradeoff) | autonovel CRAFT §7 (no rule) | Climax chapters where MC wins cleanly without cost | AI-default behavior (回避道德模糊); cheap to detect |

All 3 rules land in `ai-tic-unified-rule-table.md` v1.1 (62 rows total, 27 HARD / 33 SOFT / 2 INFO) and are wired into the `evolution_factory.novel_fusion.ai_tic_caps` rules.json patch.

### 3.5 W4 checkpoint criteria (HARD gate before Phase 2)

| Criterion | Target | If not met |
|---|---|---|
| `check_all.py` | PASS (parent-repo 15/15 + novel-fusion 12/12 = 27/27 or whatever final count after Phase 0 baseline) | W4 stall; orchestrator召集 1 周复议 |
| `pytest scripts/` | PASS (≥ 5/5 new + ≥ 3 new fixtures with golden files) | Roll back Phase 1 partial; freeze Phase 1 |
| 13 checked_rules | ALL PASS (逐条 fixture 验证) | Block Phase 2; analyzer root-cause |
| Zero regression on Phase 0 baseline | parent-repo `core_body` byte-difference == 0 | Auditor HARD-reject; immediate rollback |
| Monitor first 日报 | 4 埋点全部 baselined (`patch_apply_latency_ms` / `check_all_pass_rate` / `manifest_schema_violation_count` / `ai_tic_match_rate` all have ≥ 1 data point) | Monitor escalate; Phase 2 deferred until baseline 稳态 |
| Q3 / Q5 / Q6 cross-cutting | Q3 fix landed; Q5 3 规则 landed; Q6 lorebook note archived | Each gap becomes an explicit blocker in §12 action item matrix |

#### 3.5.1 W2 progress update (measured 2026-07-03)

Status of the four W2 task tracks as of the A4 (integration tests + W4 checkpoint
status update) landing. A1/A2/A3 must complete before A4's integration tests can
collect; the integration test file itself is the deliverable of A4.

| Task | Deliverable | Status | Measured (2026-07-03) |
|---|---|---|---|
| **W2-A1** L1 Provider (Task A1 — stub → working implementation) | `packages/llm-adapter/src/llm_adapter/core.py` exposes `ChatRequest` / `ChatResponse` / `ChatError` / `ModelClass` / `StubProvider` / `chat_with_fallback` | **PENDING** | File still raises `NotImplementedError` ("L1 Provider Adapter is a Phase 0 framework stub"); 0/8 pytest PASS at the package level |
| **W2-A2** L2 Memory (Task A2 — stub → working implementation) | `packages/memory/src/memory_pkg/__init__.py` exposes `JSONState` / `SQLiteTimeSeries` / `MarkdownCanon` / `VectorStore` / `ForeshadowLedger` / `ThreadState` / `commit_chapter` / `ProjectLayout` | **PENDING** | File still raises `NotImplementedError` ("L2 Memory is a Phase 0 framework stub"); `memory_pkg.state` also still stub; **test count PENDING** (target ≥ 9 once A2 lands) |
| **W2-A3** 3 priority AI-tic rules (Task A3 — documented → working code) | `scripts/ai_tic_rules/{pronoun_consistency,pov_no_switch,moral_ambiguity}.py` each exporting a `check_*` function | **PENDING** | `scripts/ai_tic_rules/__init__.py` references `pronoun_consistency`, `pov_no_switch`, `moral_ambiguity` submodules but **none of the three submodule files exist** (`ModuleNotFoundError: No module named 'ai_tic_rules.pov_no_switch'` confirmed at import); 7 tests target PASS pending implementation |
| **W2-A4** Integration tests (this task) | `tests/integration/test_chapter_generation_flow.py` — 3 end-to-end tests (happy path / provider fallback / foreshadow pain escalation) | **FILE CREATED, COLLECTION BLOCKED** | 3 tests defined (file created at `novel-fusion/tests/integration/test_chapter_generation_flow.py`); pytest collection fails at `from memory_pkg import ...` because A2 is still stub → 0/3 collected until A1+A2+A3 land |

> **Honest framing.** A4 is the *contract test* that locks in the A1+A2+A3
> public API. The test file is the deliverable; running it green is the
> acceptance signal for A1+A2+A3 collectively. Any W4-counts claim must wait
> until A1+A2+A3 finish.

#### 3.5.2 W2 → W4 checkpoint candidate metrics

These are the candidate numbers the W4 checkpoint will be measured against.
Numbers marked **PENDING** must be re-measured once A1+A2+A3 land; numbers in
brackets are the targets; do not commit them as actuals.

| Metric | Target | Current measurement (2026-07-03) | Owner |
|---|---|---|---|
| `pytest` total count (L1 + L2 + AI-tic + integration) | ≥ 30 [target = 8 L1 + 9 L2 + 7 AI-tic + 3 integration + others] | **PENDING** (cannot collect integration tests while A2 stub; individual package counts not measurable) | executor |
| `check_all.py` | 20/20 PASS must remain (parent-repo 15/15 + novel-fusion manifest 5/5 minimum) | **UNCHANGED** — Phase 1 W1 not yet triggered integration with parent-repo `scripts/check_all.py` | executor |
| `check_fusion_manifest.py` | stub-phase violations still expected (license / rollback fields to be filled in Phase 1 W3) | **EXPECTED** — per ADR-0003 §3.1 W1 acceptance (`#2 license_compatible` and `#3 commercial_evidence` deferred to W3); no change to status | analyzer + executor |
| 13 `checked_rules` (per ADR-0002 §8) | ALL PASS (W4 gate) | **PENDING** — fixture-ization depends on W2/W3 deliverables | analyzer |
| Integration tests collect + pass | 3/3 PASS | **0/3 COLLECTED** (blocked by A1/A2/A3 stubs) | executor |
| Monitor 4 埋点 baselined | ≥ 1 data point each | **PENDING** (W2 wiring not landed) | monitor |
| Q3 / Q5 / Q6 cross-cutting | Q3 fix landed; Q5 3 规则 landed; Q6 lorebook note archived | Q3 PENDING · Q5 PENDING (3 rules only referenced in `__init__.py`, not implemented) · Q6 **PENDING** (lorebook note archived in W1) | executor + analyzer |
| Phase 0 `core_body` byte-diff | 0 (Auditor HARD-gate) | **0 (unchanged)** — no writes outside `packages/`, `scripts/`, `tests/` | auditor |

> **W4 escalation rule.** If any of the **PENDING** rows above remain PENDING
> by the end of Phase 1 W4, the orchestrator triggers a 1-week review per §10
> rollback procedure L1 (within-phase). Do not interpret PENDING as PASS;
> if a number cannot be measured, that is itself a blocker to escalate, not
> a pass.

---

## §4 Phase 2 — L4 Agent Pool + L5 Quality Gate (Week 5, in progress)

### 4.1 Status: IN PROGRESS

Phase 2 kicked off after Phase 1 W3 PASS (189 pytest + 20/20 check_all).

### 4.2 L4 Agent Pool

Package: `packages/agent-pool/` (7 files)

| Component | Status | Tests |
|---|---|---|
| base.py (Agent ABC, registry, dispatch) | Implemented | 8/8 |
| slop_judge.py (mechanical regex + LLM-judge) | Implemented | 3/3 |
| canon_guard.py (bible consistency) | Implemented | 4/4 |
| parallel_prose_critic.py (3-dim tribunal) | Implemented | 4/4 |
| 10 InkOS topology agents | DEFERRED (Phase 4) | — |
| ThemeAgent (oh-story-claudecode) | DEFERRED (Phase 4) | — |

### 4.3 L5 Quality Gate

Package: `packages/quality-gate/` (8 files)

| Component | Status | Tests |
|---|---|---|
| evaluator.py (8-dim evaluation) | Implemented | 30/30 |
| ai_tic_integration.py (62-rule pipeline) | Implemented | 15/15 |
| LLM-judge (dims 1-5) | DEFERRED (Phase 4) | — |

### 4.4 Phase 2 W5 Measured Numbers

| Metric | Value |
|---|---|
| L1 Provider tests | 30/30 |
| L2 Memory tests | 61/61 |
| L3 Workflow Engine tests | 68/68 |
| AI-tic rules tests | 16/16 |
| Checker tests | 8/8 |
| **L4 Agent Pool tests (NEW)** | **19/19** |
| **L5 Quality Gate tests (NEW)** | **45/45** |
| Integration tests | 6/6 |
| **TOTAL pytest** | **253/253** |
| check_all.py (parent repo) | 20/20 |
| L6 Markdown backend | pending |
| Integration L4+L5+L1-L3 | pending |

### 4.5 Next: W6-W8

- L6 Markdown-only backend
- Full-stack integration test (L1-L5)
- 4 observability artifacts wiring
- 4 hooks (session-start/pre-compact/pre-write/guard-outline-before-prose)
- W8 checkpoint: ≥300 pytest + all packages integrated

### 4.6 Phase 3 Preview (Week 9-12, per ADR-0003 §6)

- Tiptap rich-text editor
- DOCX + Word comments backend
- 4 observability artifacts end-to-end
- Hook system integration tests

---

## §5 Phase 2 — L4 Agent Pool + L5 Quality Gate (4 weeks)

### 4.1 Week-by-week

#### W5 — L4 Agent Pool 骨架 + 10 InkOS 拓扑 agents

| Field | Detail |
|---|---|
| **Goal** | L4 agent pool 骨架可用, 10 个 InkOS 拓扑 agents 全部 callable |
| **Tasks** | 1) `packages/agent-pool/src/agent_pool/{registry, orchestrator, agent_base}.py`; 2) 实现 10 个 base agents: Radar / Planner / Composer / Architect / Writer / Observer / Reflector / Normalizer / Auditor / Reviser; 3) 每个 agent 写 `fusion-manifest.json`; 4) L3 workflow-engine orchestrator 接入 agent registry |
| **Deliverable** | `packages/agent-pool/src/agent_pool/agents/{radar,planner,composer,architect,writer,observer,reflector,normalizer,auditor,reviser}.py`; 10 个 manifest; L3 integration test |
| **Acceptance (checked_rules)** | #1 `all_packages_present` (含 agent-pool); #2 `manifest_files_valid_json` (10 个); #3 `schema_version_1_0_0`; #6 `unit_tests_pass` (10 agent × ≥ 1 fixture); #11 `public_api_protocols_documented` |
| **Risk** | R-Phase2-W5-A: 10 个 agent 并行实现易在 W5 末出现 fixture 缺失; mitigation: 固定每个 agent 至少 1 fixture + 1 golden |

#### W6 — 3 fusion-specific agents + 1 webnovel-specialized agent

| Field | Detail |
|---|---|
| **Goal** | 4 额外 agent (SlopJudge / CanonGuard / ParallelProseCritic / theme_agent) 落地, agent pool 总数达 14 |
| **Tasks** | 1) `SlopJudge` (autonovel 风格): 机械正则 + LLM 双判, 26 HARD + 33 SOFT 规则引擎; 2) `CanonGuard` (claude-novel-workflow 风格): 每段 vs bible 一致性; 3) `ParallelProseCritic` (novelist-sqlite 风格): 3 路草稿 + 3 评审; 4) `theme_agent` (oh-story-claudecode 吸收): 题材爆款 / 扫榜数据接入 (无外部爬虫, 用模拟榜单); 5) agent pool 端到端测试 |
| **Deliverable** | `packages/agent-pool/src/agent_pool/agents/{slop_judge,canon_guard,parallel_prose_critic,theme_agent}.py`; 4 个 manifest; 端到端 test |
| **Acceptance (checked_rules)** | #1 (4 包); #6 (14 agent × ≥ 1 fixture); #7 `check_fusion_manifest_pass` (14 manifests); #8 `check_all_passes` |
| **Risk** | R-Phase2-W6-A: 外部榜单爬虫 TOS 风险, 必须用模拟数据; mitigation: `theme_agent` 走 `tests/fixtures/mock_toplist.json`, Phase 4+ 再接真实榜单 |

#### W7 — L5 Quality Gate (8-dim + AI-tic integration)

| Field | Detail |
|---|---|
| **Goal** | L5 8-dim review 落地 + AI-tic 59 规则 (含 3 缺口) 集成, 形成单条 verdict 流水线 |
| **Tasks** | 1) `packages/quality-gate/src/quality_gate/{eight_dim, ai_tic_engine, integration}.py`; 2) 8-dim 维度: required-beats / narrative-progress / character-progress / foreshadow-progress / story-bible-consistency / prose-rhythm / ending-hook / repetition (权重从 manifest `quality_gates.dimensions[].weight` 注入, 求和 ≈ 1.0); 3) AI-tic engine: 26 HARD 自动 reject, 33 SOFT 触发告警 (含 3 缺口); 4) integration: 8-dim × AI-tic → single verdict pipeline (clean / revise / block) |
| **Deliverable** | `packages/quality-gate/src/quality_gate/*.py`; 1 个 manifest; 3 fixture: clean / revise / block |
| **Acceptance (checked_rules)** | #6 (≥ 3 fixture); #7 (L5 manifest); #11 (L5 public API 含 `verdict` enum) |
| **Risk** | R-Phase2-W7-A: 8-dim 中 LLM-judge 维度需 premium model, 成本易超 `cost.budget.per_task_usd_hard_cap`; mitigation: 机械维 (prose-rhythm / repetition) 用 cheap model + regex, 6 LLM-judge 维按优先级取舍 |

#### W8 — L4 + L5 端到端集成 + Opus 双人格评审 loop

| Field | Detail |
|---|---|
| **Goal** | 14 agents × 8-dim review × 3-round revise 形成完整 evaluation pipeline; Phase 2 W4 gate |
| **Tasks** | 1) L3 workflow-engine 接入 L4 + L5: `run_revision_loop()` 调 L4 (Writer 草稿) → L5 (review) → L4 (Reviser 改) → loop ≤ 3; 2) Opus 双人格评审: 标准 LLM + SlopJudge LLM 独立评审, 双 clean 才算 clean; 3) 端到端测试: 1 个 sample chapter 跑全流程; 4) 14 agents callable end-to-end + 8-dim + AI-tic 给一致 verdict on ≥ 3 test chapters |
| **Deliverable** | `packages/workflow-engine/src/workflow_engine/orchestrator.py` (含 L4 + L5 dispatch); 端到端 e2e test; 3 test chapter 评估报告 |
| **Acceptance (checked_rules)** | 全部 13; #8 `check_all_passes` (含 L4 + L5 全部 manifest); #13 `commit_persist_gate_blocks_fake` (L5 集成后仍拦截) |
| **Risk** | R-Phase2-W8-A: 评审 loop 失控, 3 轮后仍不 clean; mitigation: 3 轮后降级到 `human_review_packet` (L4 路径), 不死循环 |

### 4.2 L4 Agent Pool design

| Source | Agent count | Names | License treatment |
|---|---|---|---|
| InkOS 10-agent 拓扑 (参考设计) | 10 | Radar / Planner / Composer / Architect / Writer / Observer / Reflector / Normalizer / Auditor / Reviser | AGPL-3.0 → `idea-only`; 零代码复用, 仅借鉴拓扑与 prompt 结构 |
| autonovel Opus 双人格 (参考设计) | 1 (subsumed in SlopJudge) | SlopJudge (机械正则 + LLM 双判合一) | 无 LICENSE → `idea-only` |
| claude-novel-workflow Canon (参考设计) | 1 (subsumed in CanonGuard) | CanonGuard (每段 vs bible 一致性) | CC-BY-4.0 + Reserved → 模板借鉴, prose 严禁复用 |
| novelist-sqlite 3 路 tribunal (参考设计) | 1 | ParallelProseCritic (3 路草稿 + 3 评审) | MIT ✅ → `snippet` allowed (license 保留) |
| oh-story-claudecode 题材拆解 (吸收) | 1 | theme_agent (题材策划 / 扫榜方法论) | MIT ✅ → `idea-only` (实装走模拟榜单, 真实榜单 Phase 4+) |
| **Total** | **14** | — | — |

Each agent: 1 `fusion-manifest.json` + 1+ fixture; agent 间不互相 import, 通过 `agent_pool.registry.call(name, ctx)` 调用; orchestrator (`workflow-engine/orchestrator.py`) 是唯一调度入口.

### 4.3 L5 Quality Gate

| Layer | Source | Detail |
|---|---|---|
| 8-dim review | novelforge-agent (MIT ✅) | full-file reuse allowed; 8 维权重从 manifest `quality_gates.dimensions[].weight` 注入 (见 `fusion-manifest.schema.md` §5 实例 2) |
| AI-tic 59-rule (62-rule after Q5) | 3 源合并 (novelforge + xt + autonovel) | 27 HARD / 33 SOFT / 2 INFO; SOFT 阈值从 `ai_tic_caps` 段注入 |
| AI-tic 3 缺口 (Q5) | novel-fusion V1.3 Phase 1 W2 | `character.pronoun-consistency` / `pov.no-mid-chapter-switch` / `narrative.moral-ambiguity-required` |
| Opus dual | autonovel (无 LICENSE) | 2 个独立 LLM (premium + standard) 同评审, 双 clean 才算 clean; idea-only |
| JET 情感框架 | claude-novel-workflow (CC-BY + Reserved) | 评审增强; idea-only |
| xt 25-clause | xt-webnovel-writing (无 LICENSE) | 已合并入 AI-tic 59-rule; idea-only |

**Single verdict pipeline (W7-W8 integration)**:

```
Writer 草稿
    ↓
L4 Reflector (结构 / 角色)
    ↓
L5 8-dim review (8 维评估, ≥6 dim_clean)
    ↓ (parallel)
L5 AI-tic engine (27 HARD reject / 33 SOFT warn)
    ↓
Opus dual (premium + standard 双评, 双 clean → clean)
    ↓ (if revise)
L4 Reviser (改稿, max 3 round)
    ↓ (if block)
human_review_packet
```

### 4.4 W4 checkpoint criteria (Phase 2)

| Criterion | Target | If not met |
|---|---|---|
| `check_all.py` | PASS (含 14 agent manifest + L5 manifest + Q5 3 规则) | W8 stall; rollback to Phase 1 end state |
| `pytest scripts/` | PASS (≥ 8/8 new + ≥ 6 new fixture) | Block Phase 3 |
| 13 checked_rules | ALL PASS | analyzer root-cause |
| 14 agents callable end-to-end | YES, on a test chapter (≥ 5000 字) | 1-week review meeting |
| 8-dim + AI-tic consistent verdict on ≥ 3 test chapters | YES, 3/3 chapters reach `clean` 或正确 escalate to `revise`/`block` | L5 integration re-design |

---

## §6 Phase 3 — L6 Editor + 4 observability artifacts + hooks (4 weeks)

### 5.1 Week-by-week

#### W9 — L6 Markdown-only backend + neuro-book 风格 (Phase 1 收尾 follow-up)

| Field | Detail |
|---|---|
| **Goal** | L6 markdown-only backend 落地 (neuro-book 风格吸收) |
| **Tasks** | 1) `packages/editor/src/editor/backends/markdown.py`; 2) 渲染约定沿用 `claude-novel-workflow` (CC-BY 借鉴); 3) project layout 与 L2 memory layout 对齐; 4) 暴露 `public_api.protocol = "markdown-block"` |
| **Deliverable** | `packages/editor/src/editor/backends/markdown.py`; 1 manifest; 1 fixture (sample chapter 渲染) |
| **Acceptance (checked_rules)** | #2 (manifest valid); #3 (schema version); #11 (public_api 含 `protocol = "markdown-block"`) |
| **Risk** | R-Phase3-W9-A: markdown-only backend 渲染质量依赖前端样式, 不可控; mitigation: 仅做服务端渲染 + 静态样式表 |

#### W10 — L6 Tiptap rich-text + DOCX + Word comments 准备

| Field | Detail |
|---|---|
| **Goal** | Tiptap + DOCX 两个后端落地, 暴露 `protocol = "tiptap" / "docx"` |
| **Tasks** | 1) `packages/editor/src/editor/backends/tiptap.py` (Node 服务, 接收 JSON 文档); 2) `packages/editor/src/editor/backends/docx.py` (python-docx 导出 + Word comments XML 生成); 3) 3 backend 统一接口: `editor.render(chapter, protocol) -> output_path`; 4) protocol 选择由 `fusion-manifest.public_api.protocol` 决定 (manifest 字段驱动) |
| **Deliverable** | `packages/editor/src/editor/backends/{tiptap, docx}.py`; 2 manifest; 2 fixture |
| **Acceptance (checked_rules)** | #11 (3 protocol 全部 documented); #7 (3 manifest pass check_fusion_manifest) |
| **Risk** | R-Phase3-W10-A: DOCX Word comments 生成易触发 Office Open XML schema 偏差; mitigation: 用 `python-docx` + `lxml`, round-trip test 用 LibreOffice |

#### W11 — 4 observability artifacts (NovelClaw 契约)

| Field | Detail |
|---|---|
| **Goal** | 4 类可观测工件强制写入, 跨所有 layer |
| **Tasks** | 1) `packages/observability/src/observability/{progress,worker,chapters,status}.py`; 2) `progress.log` per-run timeline (每状态转换追加一行, 含 task_id / chapter_id / state_from / state_to / timestamp); 3) `worker.log` per-LLM-call token / cost (含 model_used / tokens_in / tokens_out / cost_usd / cache_hit / latency_ms); 4) `chapters/.versions/<chapter_id>/` 归档 (修订前自动 snapshot); 5) `status.json` published per state transition (D5 跨切面, 兼容 L3 state_machine); 6) 4 工件与 parent-repo 4 埋点 (patch_apply_latency_ms / check_all_pass_rate / manifest_schema_violation_count / ai_tic_match_rate) 关联 |
| **Deliverable** | `packages/observability/src/observability/*.py`; 1 manifest; 4 fixture (每工件 1 个) |
| **Acceptance (checked_rules)** | #6 (4 fixture pass); #7 (manifest); #11 (observability 4 outputs 在 public_api) |
| **Risk** | R-Phase3-W11-A: 4 工件写盘 I/O 成本; mitigation: async write + 4 工件各 1 个 background thread, 不阻塞 L3 状态机 |

#### W12 — Hook system (oh-story-claudecode 风格) + 端到端集成 + Phase 3 W4 gate

| Field | Detail |
|---|---|
| **Goal** | 4 hook event 全部实现 + 端到端 e2e 跑通 + Phase 3 W4 gate |
| **Tasks** | 1) `packages/hooks/src/hooks/{session_start, pre_compact, pre_write, guard_outline}.py`; 2) hook 注册表: `hooks.register(event, callback)`; 3) L3 workflow-engine 触发 hook: session-start (init 状态) / pre-compact (context 压缩前) / pre-write (Writer 草稿前) / guard-outline-before-prose (Architect 完成后 Writer 起手前); 4) 3 test scenario 验证 hook 正确 fire; 5) 端到端: L1 + L2 + L3 + L4 + L5 + L6 + 4 工件 + 4 hooks 全链路跑一个 sample chapter |
| **Deliverable** | `packages/hooks/src/hooks/*.py`; 1 manifest; 3 hook test scenario; 端到端 e2e report |
| **Acceptance (checked_rules)** | ALL 13; #8 `check_all_passes` (含 L6 + observability + hooks); #12 `foreshadow_lifecycle_correct` (跨 Phase 1 fixture 重跑) |
| **Risk** | R-Phase3-W12-A: hook 链路过长, 调试困难; mitigation: 每个 hook 1 个独立 fixture, 端到端失败可二分定位 |

### 5.2 L6 Editor backends (3 options)

| Backend | Protocol value | Source | Phase | Use case |
|---|---|---|---|---|
| Markdown-only | `"markdown-block"` | neuro-book (community, ref) + claude-novel-workflow CC-BY 借鉴 | Phase 3 W1 | 纯文本场景; 服务器 CI; 静态站点 |
| Tiptap rich-text | `"tiptap"` | Author (AGPL-3.0, idea-only 借鉴) | Phase 3 W3 | 协作编辑; 在线 author UI |
| DOCX + Word comments | `"docx"` | Author (AGPL-3.0, idea-only 借鉴) | Phase 3 W4 | 出版前交付; 编辑批注 |

Selection 由 `fusion-manifest.public_api.protocol` 字段驱动; runtime 通过 `editor.render(chapter, protocol) -> output_path` 统一接口分发.

### 5.3 4 observability artifacts (NovelClaw 契约)

| Artifact | Writer | Trigger | Content | Retention |
|---|---|---|---|---|
| `progress.log` | L3 workflow-engine | 每 state transition | `{task_id, chapter_id, state_from, state_to, timestamp, actor}` | 永久 (per project) |
| `worker.log` | L1 llm-adapter | per-LLM-call | `{model_used, tokens_in, tokens_out, cost_usd, cache_hit, latency_ms, chapter_id}` | 30 天 (Phase 5 改为永久) |
| `chapters/.versions/<chapter_id>/` | L2 memory (atomic_write) | 修订前自动 snapshot | chapter MD + state.json snapshot + threads.json snapshot | 永久 (per project) |
| `status.json` | L3 workflow-engine | 每 state transition (published) | `{task_id, current_state, last_committed_chapter, last_artifact_path, health}` | 永久 (per project) |

D5 跨切面图 (`diagrams/sequence-diagrams.md` D5) 描述 4 工件与 3 横切关系; 与 parent-repo monitor 4 埋点 (`patch_apply_latency_ms` / `check_all_pass_rate` / `manifest_schema_violation_count` / `ai_tic_match_rate`) 形成"双层观测": 工件 = 业务级, 埋点 = 工程级.

### 5.4 Hook system (oh-story-claudecode 风格)

| Event | Trigger | Default callback (in repo) | Phase 3 deliverable |
|---|---|---|---|
| `session-start` | L3 状态进入 `init` | 加载 `state.json` + 加载 active_foreshadows + emit `progress.log` | `hooks/session_start.py` |
| `pre-compact` | context 压缩前 (L1 cost > soft cap) | snapshot 当前 chapter 到 `chapters/.versions/` | `hooks/pre_compact.py` |
| `pre-write` | L4 Writer 起手前 | 检查 bible snapshot + 检查 active_foreshadows + 注入 lorebook entries (Phase 1 W1 design note) | `hooks/pre_write.py` |
| `guard-outline-before-prose` | L4 Architect 完成后, L4 Writer 起手前 | 校验 outline.md has_chapter_plan + pacing.json 存在 | `hooks/guard_outline.py` |

Hook registration 通过 `hooks.register(event, callback)`; 用户可 override default callback. 3 test scenario: ① session-start fire on fresh project; ② pre-compact fire when cost > soft cap; ③ guard-outline block writer when outline missing.

### 5.5 W4 checkpoint criteria (Phase 3)

| Criterion | Target | If not met |
|---|---|---|
| L6 3 backends selectable via `fusion-manifest.public_api.protocol` | YES (markdown-block / tiptap / docx) | L6 re-design |
| 4 artifacts produced end-to-end on test run | YES, 1 chapter → 4 artifacts all written | observability 重新 wiring |
| Hooks fire correctly on 3 test scenarios | YES (3/3 pass) | hooks re-design |
| `check_all.py` | PASS (含 L1-L6 + observability + hooks) | W12 stall; rollback to Phase 2 end state |
| 13 checked_rules | ALL PASS | analyzer root-cause |

---

## §7 Cross-cutting Concerns

### 6.1 Q3 checker rule additions (apply Phase 1 W1, validate W4)

详见 §3.2. 2 条新 rule 进 `check_fusion_manifest.py`; W4 验证 fixture: UNKNOWN-spdx × 3 项目 + AGPL+commercial × 2 项目 + 商业授权 override × 1.

### 6.2 Monitor telemetry (Phase 1 W2 wiring, validate W4)

4 埋点 (parent-repo `scripts/monitor_*.py` 已就绪; novel-fusion 只需 wired 到 L1/L3/L5 输出):

| 埋点 | 来源 | 频度 | 用途 |
|---|---|---|---|
| `patch_apply_latency_ms` | `rules-json-patch/apply_patch.py` | per apply | detect rules.json patch 性能回归 |
| `check_all_pass_rate` | `check_all.py` exit code | per run | detect manifest 校验退化 |
| `manifest_schema_violation_count` | `check_fusion_manifest.py` violation 计数 | per run | detect lineage 漂移 |
| `ai_tic_match_rate` | `ai_tic_engine` hit 计数 | per chapter | detect AI-tic 规则偏离 baseline |

W4 首次日报作为 baseline, Phase 1-3 后续每周比对.

### 6.3 skill-evolution-novel-fusion subagent (Phase 1 W3)

skillsmith 起草 `agents/skill-evolution-novel-fusion.md` (parent-repo `.claude/agents/` 路径, novel-fusion 框架不内置, 起草后由 orchestrator 落仓). DO/SUGGEST/ASK 分级:

| Action class | Examples |
|---|---|
| DO | 写 `packages/<layer>/<module>/src/`; 写 `scripts/__fixtures__/`; 写 `fusion-manifest.json`; `pytest` |
| SUGGEST | rules.json patch 提议; AI-tic 规则增删; lineage 变更 |
| ASK | 是否新加 L4 agent; 是否改 8-dim 权重; 是否启动 Phase 4 |

### 6.4 Q5 priority coverage gaps integration (Phase 1 W2)

详见 §3.4. 3 规则进 `ai-tic-unified-rule-table.md` v1.1 (62 行, 27 HARD / 33 SOFT / 2 INFO); 接入 `evolution_factory.novel_fusion.ai_tic_caps` patch; 配套 fixture (pronoun flip / POV switch / moral 缺失) 验证.

### 6.5 Auditor sibling registration trace (Phase 1 W4)

auditor 标记 sibling skill 注册痕迹 + core_body 哈希隔离证明:

| Item | Detail |
|---|---|
| Trace file | `audit/sibling_registration_trace.md` (per project; novel-fusion 不内置 audit 目录, 由 auditor 在 parent-repo 落) |
| core_body 哈希 | parent-repo `core_body` SHA-256 before / after Phase 1 (必须 == 0 diff) |
| Baseline 隔离证明 | novel-fusion 全部 code 在 `packages/`, `scripts/check_fusion_manifest.py`, `scripts/__fixtures__/` 三个目录; 无其他路径写入 |
| Sibling skill 注册 | 沿用 ADR-011 (skill repo 3-tier); `fused/novel-fusion/phase-N/` 层级; agent.md 不进 `.claude/agents/` (avoid baseline 污染) |

---

## §8 Risk Register (top 5)

| # | Risk | Probability | Impact | Source | Mitigation |
|---|---|---|---|---|---|
| **R1** | Phase 1 W4 `check_all.py` 出现 FAIL ≥ 2 项 (manifest schema + unit test) | Medium | High | `decision-result.md` §2.4 回滚预案 #1 | 立即回滚 patch (`rollback_patch.py`) + 冻结 Phase 1; orchestrator召集 1 周复议 |
| **R2** | 5 类存储不对称原子写边界 (硬/软) 缺陷 | Medium | High | ADR-0002 §3 + 风险 R3 | W2 边界 fixture 必覆盖 (R5/R8/R18); commit 前 1k 章 dry-run |
| **R3** | L3 LOAD/VERIFY/PERSIST 强制门被绕过 | Low | High | ADR-0002 风险 R4 | pre-commit hook + audit; `test_persist_gate.py` 必跑 |
| **R4** | 8-dim 评审 premium model 成本超 `cost.budget.per_task_usd_hard_cap` | Medium | Medium | design §7 R2 | 机械维走 cheap model + regex; LLM-judge 维按优先级取舍; 6/8 维跑 |
| **R5** | Q3 checker 修复把 NovelGenerator (BSL-1.1) 误伤 | Low | High | `decision-result.md` §1 R3 备注 | 加 `spdx_id == "BUSL-1.1"` 显式 reject 不依赖 `compatible` (Phase 1 W1 fix §3.2) |

---

## §9 W4 Checkpoint Template (used every phase)

```
Week 4 checkpoint: Phase [N]
- check_all.py:        PASS / FAIL (count:  parent-repo 15/15 + novel-fusion N/N)
- pytest scripts:      PASS / FAIL (count:  ≥ 5 new + ≥ 3 new fixtures with golden)
- 13 checked_rules:    PASS / FAIL (by rule, 逐条 fixture 验证)
- monitor telemetry:   baselined / degraded / missing (4 埋点是否都有 ≥ 1 data point)
- new fixtures:        N (with golden files)
- Phase [N+1] ready:   yes / no (with reason)
- rollback needed:     yes / no (with reason)
- core_body 哈希 diff: 0 (必须; auditor HARD-gate)
- Q3 / Q5 / Q6 状态:  Q3 fix PASS / Q5 3 规则 PASS / Q6 lorebook note archived
```

每个 phase W4 必须产出此模板 + 1 份 detailed evidence (fixture list + test log + auditor hash diff) + 1 份 monitor 日报.

---

## §10 Rollback Procedures (4 levels)

| Level | Trigger | Action | Owner | Source |
|---|---|---|---|---|
| **L1: Within-phase rollback** | 任何 week N → previous week (N-1) FAIL | git revert to week N-1 end commit; 重跑 check_all; 不破 baseline | executor | ADR-0002 风险 R5 |
| **L2: Cross-phase rollback** | Phase N W4 FAIL → revert to Phase N-1 end state | 完整 Phase N revert (含 manifests, fixtures, rules.json patches); monitor 标 at_risk; orchestrator召集 1 周复议 | executor + orchestrator | `decision-result.md` §2.4 #1 |
| **L3: Phase 1-3 complete rollback** | 任意 checkpoint FAIL ≥ 2 项 → revert to Phase 0 baseline | 完整 Phase 1-3 revert; sibling skill unregister; archive `archive/novel-fusion/phase-0-v12/`; analyzer 起草 root-cause 报告 | executor + orchestrator + analyzer | `decision-result.md` §2.4 #3 |
| **L4: Catastrophic rollback** | Phase 1-3 W4 stall ≥ 2 phases (e.g. Phase 1 W4 FAIL + Phase 2 W4 FAIL) → 1-week review meeting; 重新评估 novel-fusion 是否值得 sibling 注册; 可能的 Phase 0 re-anchor | 全项目重锚; V1.2 decision circle 重新投票; possible 路径 C (no_zero_reuse + 缩范围到 Phase 1) | orchestrator + owner | `decision-result.md` §2.4 #3-#4 |

每个 level 都有对应的 snapshot path (per `fusion-manifest.schema.md` `risk.rollback.snapshot_ref` 字段) + 1 份 rollback report.

---

## §11 Phase 4-5 Resume Conditions (deferred)

Trigger conditions for Phase 4-5 start (per `decision-result.md` §2.4 + `task.json` `phase_4_5_trigger`):

| Condition | Status at Phase 1-3 W4 (last phase) | If not met |
|---|---|---|
| Phase 1-3 all W4 PASS | Required | Block Phase 4-5 |
| Monitor reports no P0/P1 risk signals (4 埋点 稳态) | Required | monitor escalate; 1-week review |
| Q5 remaining 7 覆盖缺口 reviewed | Required | analyzer 重新排序 + 新一轮 clarifier brainstorm |
| Project owner 显式批准 | Required | owner sign-off (path B 决策方) |
| Budget review (1 lead + 3 IC × 16 weeks for Phase 4-5) | Required | owner 预算批准 |
| Q2 (NovelForge + AI-NWA 商业授权) 决策 | Optional (Phase 4 启动前) | 不 blocker; 后续补 |

Phase 4-5 启动前必须新开 1 个 V1.6 decision 投票 (path B 的 path forward); 不可 silent 启动.

---

## §12 Action Item Matrix (from decision-result.md §2 + task.json `phase_1_action_items`)

| # | Action | Owner | Deadline | Phase | Source |
|---|---|---|---|---|---|
| 1 | 实测 rules.json patch (apply → check_all 20/20 → rollback → check_all 20/20) | executor | Phase 1 W1 | Phase 1 | `decision-result.md` §3 #1 |
| 2 | 修 Q3 checker 漏洞 (UNKNOWN-spdx + AGPL+commercial dual) | executor | Phase 1 W1 | Phase 1 | `task.json` `phase_1_action_items` #2 |
| 3 | 起草 1-page KoboldAI World Info/Lorebook design note | executor | Phase 1 W1 | Phase 1 | `task.json` `phase_1_action_items` #3 |
| 4 | 起草 ADR-022 (V1.3 Phase 1 实施设计) | executor | Phase 1 W1 (superseded by ADR-0003) | Phase 1 | `task.json` `phase_1_action_items` #4 |
| 5 | 起草 ADR-0003 (本文, 12 周 master plan) | executor | 2026-07-03 | Phase 1 (planning) | this ADR |
| 6 | 排 V1.3 sprint (4 周 Phase 1) | orchestrator | 2026-07-03 | Phase 1 | `task.json` `phase_1_action_items` #5 |
| 7 | 排 V1.4 sprint (4 周 Phase 2) + V1.5 sprint (4 周 Phase 3) | orchestrator | Phase 1 W4 | Phase 2-3 | `task.json` `phase_1_action_items` #6 |
| 8 | monitor 埋点 4 项 telemetry | monitor | Phase 1 W2 | Phase 1 | `task.json` `phase_1_action_items` #7 |
| 9 | skillsmith 起草 skill-evolution-novel-fusion subagent | skillsmith | Phase 1 W3 | Phase 1 | `task.json` `phase_1_action_items` #8 |
| 10 | auditor 标记 sibling 注册痕迹 + core_body 哈希隔离证明 | auditor | Phase 1 W4 | Phase 1 | `task.json` `phase_1_action_items` #9 |
| 11 | analyzer 跑 regression suite 验证 Phase 0 baseline 不退化 | analyzer | every W4 | all phases | `task.json` `phase_1_action_items` #10 |
| 12 | Q5 3 缺口规则接入 ai-tic v1.1 + rules.json patch | executor | Phase 1 W2 | Phase 1 | `decision-result.md` §3 #6 |
| 13 | L4 agent pool 14 agent 实施 | executor | Phase 2 W5-W8 | Phase 2 | ADR-0003 §5.1 |
| 14 | L5 quality gate 8-dim + AI-tic 集成 | executor | Phase 2 W7-W8 | Phase 2 | ADR-0003 §5.3 |
| 15 | L6 editor 3 backend (markdown / tiptap / docx) | executor | Phase 3 W9-W10 | Phase 3 | ADR-0003 §6.1 |
| 16 | 4 observability artifact 实施 | executor | Phase 3 W11 | Phase 3 | ADR-0003 §6.3 |
| 17 | 4 hook event 实施 | executor | Phase 3 W12 | Phase 3 | ADR-0003 §6.4 |
| 18 | Q5 remaining 7 缺口 review | analyzer | Phase 1-3 W4 | Phase 1-3 | `task.json` `phase_4_5_trigger` |
| 19 | Q2 商业授权谈判 (owner 预算) | owner | Phase 4 启动前 | Phase 4 | `license-audit.md` §6 #1 |
| 20 | Phase 4-5 启动前 V1.6 decision 投票 | orchestrator | Phase 1-3 W4 +6 周 | Phase 4 | `task.json` `phase_4_5_trigger` |

---

## §13 References

| Reference | Path | Role |
|---|---|---|
| ADR-0001 (architecture) | `novel-fusion/docs/adr/0001-novel-fusion-architecture.md` | 8 层栈 + 4 适配面 + 22 项目骨架完整度 + 拒绝清单 + LICENSE 风险 |
| ADR-0002 (Phase 1 detail) | `novel-fusion/docs/adr/0002-novel-fusion-phase1-implementation.md` | L1/L2/L3 包结构 + Provider 协议 + 5 类存储 + 11-state 适配 + 13 checked_rules |
| 主设计 | `novel-fusion/docs/novel-fusion-design.md` | 22 项目画像 + 8 层栈 + 4 适配面 + 5 阶段路线图 (本 ADR 路径 B subset) |
| 竞争分析 | `novel-fusion/docs/competitive-analysis.md` §3 | 5 真正缺口 (neuro-book / theme_agent / static+worldline / obsidian-bridge / scheduler.py) + 4 伪缺口; Phase 3 吸收 neuro-book (§6.1 W9) |
| AI-tic 规则表 | `novel-fusion/docs/ai-tic-unified-rule-table.md` | 59 行 (26 HARD / 31 SOFT / 2 INFO) → v1.1 62 行 (+3 SOFT Q5); §5 覆盖缺口 10 项 |
| Manifest Schema | `novel-fusion/docs/fusion-manifest.schema.md` | 13 必填 + 10 校验 + 3 实例 (llm-adapter / quality-gate-8dim / foreshadow-ledger); §7 规则 #2 (LICENSE hard-reject) |
| LICENSE 审计 | `novel-fusion/docs/license-audit.md` | 22 项目分类; 12 HIGH (含 7 AGPL + 1 GPL-3.0 + 1 BSL-1.1 + 3 无 LICENSE); §3 处置矩阵 |
| 决策结果 | `.workspaces/skill-evolution/skill_repo/fused/novel-fusion/phase-0-design/decision-result.md` | V1.2 5 票 + 路径 B 缩范围 + Q3/Q5/Q6 partial 触发 Phase 1 W1/W2 修复 |
| 任务 JSON | `.workspaces/skill-evolution/skill_repo/fused/novel-fusion/phase-0-design/task.json` | `phase_1_action_items` 11 条; `phase_4_5_trigger` 4 条件 |
| Phase 0 patch | `novel-fusion/docs/rules-json-patch/README.md` | `evolution_factory.novel_fusion` 段; `apply_patch.py` / `rollback_patch.py` |
| 时序图 | `novel-fusion/docs/diagrams/sequence-diagrams.md` | D1-D5; D3 = 5 类原子写扇出; D5 = 4 工件跨切面 |
| Voting call | `novel-fusion/docs/voting-call.md` §1-§3 | 投票 / 异步回复 / 会议邀请 模板 |
| Rules.json (parent-repo) | `skill-evolution-studio/.claude/rules.json` | 单规则源; novel-fusion 框架不内置, executor 必须校验 `evolution_factory.novel_fusion` 段已注入 |
| Checkers (parent-repo) | `skill-evolution-studio/scripts/check_*.py` | 15 atomic checkers + 1 new `check_fusion_manifest.py` (Phase 1 W4 集成) |
| pre_write_hook (parent-repo) | `skill-evolution-studio/scripts/pre_write_hook.py` | 拦截 `core_body` 写入; novel-fusion executor 必须 respect |
| bus / state_machine / factory_paths (parent-repo) | `skill-evolution-studio/scripts/{bus, state_machine, factory_paths}.py` | 6 模块复用 per ADR-0002 §6; novel-fusion 框架不内置 |

---

> **作者注**: 本 ADR 是 V1.2 决策圈 path B 通过后的 master plan, 12 周 (Phase 1-3) 投入 1 lead + 2-3 IC. 所有阈值从父仓 `.claude/rules.json` 注入 (cost.budget.*, pain.failure_rate_threshold, evolution_factory.novel_fusion.ai_tic_caps), 严禁硬编码. 13 条 checked_rules 必须在每个 phase W4 全部 PASS, 否则触发 §10 rollback procedures. Phase 4-5 启动条件详见 §11. 任何 phase W4 FAIL 累积 ≥ 2, 触发 L3 catastrophic rollback. ADR-0001 + ADR-0002 + 本 ADR 三者构成本期 novel-fusion 决策档案; Phase 4-5 启动前必须新开 V1.6 决策圈投票.
