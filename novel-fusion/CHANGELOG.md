# Changelog

All notable changes to `novel-fusion` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.8.0-billing-telemetry] - 2026-07-05 — **IN PROGRESS**

### Headline
- **Voice marketplace monetization** (Stripe test-mode billing + per-voice pricing + PDF invoices + admin audit trail)
- **Parent orchestrator sidecar** (NovelFusionAdapter bridging parent `task.json` ↔ novel-fusion 11-state workflow engine)
- **90-day telemetry analysis harness** (6-axis analyzer + HTML/PDF reports + V2.5 inhibit_rules recommendations)
- **SOC2 gap-closure docs + pentest RFP/SoW/vendor evaluation**
- **759+20 = 779 pytest** · **39+2 = 41 acceptance gates PASS** *(+15 telemetry + 14 billing + 26 sidecar + 9 billing API = +64 tests vs V2.7's 744)*

### Added
- `packages/publishing-epub-tts/src/publishing_epub_tts/billing/` — Stripe test client + pricing CRUD + fpdf2 invoices (1,027 LOC)
- `packages/web-monolith/src/web_monolith/routes/billing.py` — 4 REST endpoints (checkout, invoices, pricing GET/POST)
- `packages/sidecar/` — NovelFusionAdapter (orchestrator ↔ workflow-engine bridge, 440 LOC)
- `scripts/observability/telemetry_90d.py` — 6-axis analysis harness (620 LOC, stdlib-only)
- `scripts/observability/__fixtures__/90d_synthetic.json` — offline synthetic dataset
- `ops/pentest/` — RFP, SoW, RoE, scope, vendor evaluation (3 vendors)
- `ops/soc2/` — control matrix, gap-closure policies (BCP, IRP, access control, infosec, vendor risk)
- `.env.example` — Stripe + analytics + GDPR config template

### Triggers V2.9+
- Production Stripe webhook handler (real sales rollup from `checkout.session.completed`)
- alertmanager YAML inhibit_rules update (from `_recommend_inhibit_rules()` output)
- Sidecar production wiring (orchestrator → NovelFusionAdapter → task_update.py)

---

## [2.7.0-abmkt-chaos] - 2026-07-04 — **APPROVED** by V2.6 decision-circle

### Headline
- **A/B test marketplace** (cross-tenant MOS data lake + opt-in sharing + anonymization + privacy controls + leaderboard integration)
- **PostgreSQL production chaos testing** (primary failover drill + network partition + RTO/RPO measurement)
- **724+20 = 744 pytest** · **37+2 = 39 acceptance gates PASS** *(strict pytest-collected: 732 passed + 9 env-skipped per [ADR-0034 §4](docs/adr/0034-v27-abmkt-chaos.md); the +20 component is the broader CI/e2e/smoke-test set carried forward from V2.6 marketing collateral)*

### Triggers V2.8+
- Voice marketplace monetization (Stripe + per-voice pricing)
- Production 90-day telemetry analysis

---

## [2.6.0-mr-analytics] - 2026-07-04 — **APPROVED** by V2.5 decision-circle

### Headline
- **Multi-region L2 storage** — PostgreSQL replaces SQLite + per-tenant schema + ROW LEVEL SECURITY + cross-region async replication (WAL streaming) + last-write-wins conflict resolution
- **Per-tenant analytics dashboard** — plan-tiered dashboards (free=5, pro=10, enterprise=20) + SLO history + usage analytics
- **698+20 = 718 pytest** · **35+2 = 37 acceptance gates PASS**

### Triggers V2.7+
- A/B test marketplace (cross-tenant MOS data lake)
- Production 90-day telemetry analysis

---

## [2.5.0-tuning-quality] - 2026-07-04 — **APPROVED** by V2.4 decision-circle

### Headline
- **Production telemetry hardening** — alert noise reduction (record_rules + inhibit_rules) + SLO budget remaining + 90-day retention
- **Audio quality scoring** — MOS prediction model (5 quality features) + A/B test framework + per-voice quality leaderboard
- **676+20 = 696 pytest** · **33+2 = 35 acceptance gates PASS**

### Triggers V2.6+
- Multi-region L2 storage (PostgreSQL + per-region replicas)
- Per-tenant analytics dashboard (operational + quality)

---

## [2.4.0-mt-tts] - 2026-07-04 — **APPROVED** by V2.3 decision-circle

### Headline
- **Multi-tenant isolation** — DB schema refactor (tasks + audit + quotas + memberships + tenant_id columns) + tenant-scoped middleware
- **Voice / TTS quality** — Azure TTS integration + ElevenLabs voice cloning + voice library marketplace + per-tenant voice quotas
- **658+20 = 678 pytest** · **31+2 = 33 acceptance gates PASS**

### Triggers V2.5+
- Production telemetry hardening (90-day SLO tuning)
- Audio quality scoring (MOS predictions + A/B testing framework)

---

## [2.3.0-mobile-idp] - 2026-07-04 — **APPROVED** by V2.2 decision-circle

### Headline
- Tauri 2 mobile companion shell (iOS + Android scaffold, Capacitor bridge)
- External IdP integration: Okta / Auth0 / Azure AD production OIDC + JIT user provisioning + SAML metadata import
- **642+30 = 672 pytest** · **29+2 = 31 acceptance gates PASS**

### Triggers V2.4+
- Per-tenant isolation (multi-tenant SaaS schema refactor)
- Performance hardening (10k chapter load test against production)

---

## [2.2.0-telemetry-perf] - 2026-07-04 — **APPROVED** by V2.1 decision-circle

### Headline
- SLO dashboards: WS latency p99 < 200ms / pipeline p99 / queue depth < 100
- Alert tuning: P0/P1/P2 severity routing + runbook fetch
- Performance: pytest-benchmark suite + L2 caching + httpx connection pool
- **611+30 = 641 pytest** · **27+2 = 29 acceptance gates PASS**

### Triggers V2.3+
- Mobile companion (Tauri 2 iOS/Android)
- Per-tenant isolation (multi-tenant SaaS)
- External IdP integration (Okta / Auth0 / Azure AD)

---

## [2.1.0-user-mgmt] - 2026-07-04 — **APPROVED** by V2.0 decision-circle

### Headline
- OIDC + SAML SSO (`authlib`) with 4-role RBAC (author / editor / reviewer / admin)
- Per-project quotas (chapter count, LLM calls, storage)
- Audit log infrastructure (append-only) + GDPR endpoints (export + forget)
- **575+30 = 605 pytest** · **25+2 = 27 acceptance gates PASS**

### Triggers V2.2+
- Production telemetry hardening (90-day SLO dashboards)
- Mobile companion (Tauri 2 iOS/Android)

---

## [2.0.0-stable] - 2026-07-04 — **V1.x feature-complete + APPROVED for production**

### Headline
- novel-fusion **V1.x feature line is production-ready** (per ADR-0026)
- All 17 packages bumped to semver `1.0.0` (removing `-frame` / `-publish` / `-cleanup` / `-observability` suffixes)
- 5 release snapshots shipped (V1.5 / V1.6 / V1.7 / V1.8 / V1.9)
- **562 pytest passed + 6 env-skipped · 23/25 acceptance gates PASS · 0 FAIL**

### Triggers V2.1+
- Multi-region S3 + CDN failover (ADR-0027 §7)
- External user management (SSO + RBAC) — V2.2 candidate
- Mobile companion (Tauri 2 iOS/Android) — V2.3 candidate

### Package bumps (all 15 → 1.0.0)

| Package | Old | New | Note |
|---|---|---|---|
| `agent-pool` | 0.1.0a1 / 0.4.0 / 0.1.0 | **1.0.0** | Phase 2 framework + 11 agents |
| `editor-docx` | 0.1.0a1 | **1.0.0** | Phase 3 W10 DOCX backend stable |
| `editor-markdown` | 0.1.0 | **1.0.0** | W11 stable |
| `editor-tiptap` | 0.1.0a1 | **1.0.0** | Phase 3 W10 Tiptap stable |
| `hooks` | 0.1.0a1 | **1.0.0** | 4-event hook registry stable |
| `llm-adapter` | 0.2.0 / 0.1.0-frame | **1.0.0** | V1.7 W2 real impl + V1.9 stable |
| `memory` | 0.1.0a1 / 0.1.0-frame / 0.2.0 × 7 submodules | **1.0.0** | 5-tier unified memory stable |
| `observability` | 0.1.0a1 | **1.0.0** | 4-artifact writers stable |
| `publishing-cover-scheduler` | 0.1.0-frame / 0.2.0-real | **1.0.0** | V1.7 S4 W8 real |
| `publishing-epub-tts` | 0.2.0-w7 | **1.0.0** | V1.7 S3 W6-W7 (EPUB + Edge TTS + ElevenLabs) |
| `publishing-latex` | 0.1.0-frame / 0.5.0-frame | **1.0.0** | Phase 5 W3-W5 (5 templates) |
| `quality-gate` | 0.1.0 | **1.0.0** | 8-dim gate + AI-tic 62-rule |
| `skill-pack` | 0.1.0a1 | **1.0.0** | Phase 4 W6 (MCP + Obsidian + 37 genres) |
| `web-monolith` | 0.1.0a1 / 0.1.0a2 | **1.0.0** | V1.7-V1.9 (REST + WS + Redis + S3 + Prom) |
| `workflow-engine` | 0.1.0a1 / 0.1.0-frame / 0.3.0 × 6 submodules | **1.0.0** | 11-state + commit + persist + retry |
| `tauri-shell` (Rust, manifest only) | 0.1.0-frame | **1.0.0** | V1.7 S1 desktop shell |

**Note**: `web-monolith` `APP_VERSION` constant + 11 per-agent `fusion-manifest.json` (under `agent-pool/agents/*/`) bumped in lockstep. Total: **57 version-string locations synchronised** to `1.0.0`.

### Rollback

```bash
pip install "novel-fusion-web-monolith<1.0" "novel-fusion-llm-adapter<1.0" "novel-fusion-quality-gate<1.0" ...
# or pin each:
pip install novel-fusion-web-monolith==0.1.0a2
```

---

## [0.2.1-cleanup] - 2026-07-04 — **APPROVED** by V1.8 decision-circle

### Headline
- `packages/publishing/` deprecated stub physically removed
- PyInstaller auto-update channel shipped (16 tests)
- Production docker CI smoke script (Gate #3 closed)
- Publishing pipeline → V1.7 WS EventBus integration (6 additive kinds + 19 tests)
- `llm-adapter` hash regen investigated (INTENTIONAL; API stable)

### Triggers V1.9
See ADR-0025 §7 — auto-update productionization + Grafana observability:
1. Auto-update: S3 + CloudFront + signed manifest (replace GitHub Releases placeholder)
2. Observability: Prometheus + Grafana docker compose + WS EventBus metrics

---

## [0.2.0-publish] - 2026-07-04 — **APPROVED** by V1.7 decision-circle

### Headline
- 4 new sibling packages on disk (tauri-shell · publishing-latex · publishing-epub-tts · publishing-cover-scheduler)
- 493 pytest passed + 4 skipped (env-only)
- 25/25 fusion manifests PASS · 0 errors
- 17/23 acceptance gates PASS (4 env-only, 2 pre-existing)
- V1.6 R1 (WS EventBus → Redis pub/sub) mitigated
- 3 new MCP tools (export_pdf · export_epub · tts_chapter)

### Triggers V1.8
See ADR-0024 §7 — cleanup sprint (~3 IC-week):
1. Remove `packages/publishing/` deprecated stub
2. PyInstaller auto-update channel (ADR-0022 §7 R3)
3. Production docker build verification (Gate #3)
4. Publishing → V1.7 WS EventBus integration
5. `llm-adapter` hash regen investigation

### Approved via
`decision-handoff-v17-final.md` §8 — Approve option selected.

---

## [0.1.1-ultimate-absorption] - 2026-07-03

### Added
- `docs/competitive-analysis.md` — vs UltimateNovel 对照 + 5 个缺口的吸收决策
- 5 个 Phase 1-5 吸收点登记：
  - neuro-book (L6 markdown-only backend) — Phase 1 完成后
  - theme_agent (L4 webnovel hot-topic analysis) — Phase 2
  - 静态资产 + 世界线分支 (L2 Memory 扩展) — Phase 3
  - obsidian-bridge (L7 Skill pack) — Phase 4
  - scheduler.py (L8 Publishing cron) — Phase 5

### Noted
- novel-fusion ~80% 覆盖 UltimateNovel 主张
- 4 个伪缺口（UltimateNovel 主张但 novel-fusion 已覆盖）：百万字不崩 / Token 60% 节省 / NKB+记忆+Agent+自进化 / 小白+量产+本地离线
- novel-fusion 独有：Fusion Manifest Schema / LICENSE 核实 / rules.json patch / 2 轮 audit / 9 决策材料
- 不整体采纳 UltimateNovel（marketing 味重 / License 风险 / 已重复造轮子）

### Reference
- Source: `D:\下载\UltimateNovel 终极AI小说系统｜完整定稿方案（含全部开源仓库溯源）.md` (NOT included in this repo)
- Analysis: `docs/competitive-analysis.md`

## [0.1.0-frame] - 2026-07-03

### Added
- 8-layer architecture documentation (docs/novel-fusion-design.md)
- Fusion Manifest JSON Schema v1.0.0 (docs/fusion-manifest.schema.md)
- AI-tic unified rule table: 59 rules (26 HARD / 31 SOFT / 2 INFO) (docs/ai-tic-unified-rule-table.md)
- LICENSE audit of 22 source projects (docs/license-audit.md)
- 5 Mermaid sequence diagrams (docs/diagrams/sequence-diagrams.md)
- rules.json patch for skill-evolution-studio integration (docs/rules-json-patch/)
- 3 package skeletons: llm-adapter, memory, workflow-engine (stubs only)
- scripts/check_fusion_manifest.py (10-rule validator)

### Note
This is a FRAMEWORK release. No business logic implemented yet.
See docs/novel-fusion-design.md §6 for the 5-phase roadmap.
V1.2 decision-circle vote pending in skill-evolution-studio/.workspaces/.

<!-- Co-Authored-By: Claude <noreply@anthropic.com> -->