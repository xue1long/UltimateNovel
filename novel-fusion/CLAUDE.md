# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

> **Sibling to [`../CLAUDE.md`](../CLAUDE.md)** — the parent `skill-evolution-studio` repo owns the multi-agent runtime, the graphify watcher, and the global Python/UTF‑8 execution conventions. **Read the parent CLAUDE.md first; this file only documents what is unique to `novel-fusion`.**

---

## What this repo is

`novel-fusion` is the production implementation of an **8-layer (L1–L8) AI novel-writing framework** that fuses ideas and components from **22 source projects** under `../novel-tools/`. It is a sibling to `../` (`skill-evolution-studio`); the parent supplies the multi-agent runtime that this repo consumes as a sidecar orchestrator via `.claude-agents/skill-evolution-novel-fusion.md`.

**Current status (2026‑07‑05):** V2.8.0-billing-telemetry in progress · V2.7.0-abmkt-chaos APPROVED · 779 pytest PASS · 41 / 43 acceptance gates · 25 / 25 fusion manifests. See `README.md §2`, `CHANGELOG.md`, and `docs/adr/0034-v27-abmkt-chaos.md`.

---

## Hard rules unique to this repo

1. **License hygiene is enforced.** `AGPL-*`, `GPL-3.0`, `BSL-*`, `SSPL-*` upstream code → **`reuse ∈ {none, idea-only}`** only (no snippet / full-file). See `docs/license-audit.md` §3‑§4 and `docs/rules-json-patch/` (pending V1.2 decision-circle apply).
2. **Manifest is the source of truth for fusion provenance.** Every fused package carries a `packages/<pkg>/fusion-manifest.json` validated by the 10-rule checker. Editing manifests is a stateful action — don't hand-edit the `audit.source_aggregate_hash`.
3. **No GPL/AGPL contamination in shipped code.** The fusion manifest schema's `R3 license_compatible` rule hard-rejects any manifest that imports copyleft code outside the allow-list.
4. **Pyproject root version is a stub.** Root `pyproject.toml` still reads `0.1.0-frame`; real versioning is **per-package** (each `packages/*/pyproject.toml` carries its own `version`). The framework-level version lives in `CHANGELOG.md` / README badges, not in the root pyproject.
5. **Rollback is via parent snapshots, not `git checkout`.** `.git/` is empty in this workspace; rollback reads `../.workspaces/skill-evolution/proactivity/v10_snapshots/` (see parent CLAUDE.md §"Hard environment rules").

---

## Repository layout (workspace pattern)

This is a **PEP 621 + uv workspace**, not a flat repo. Each package owns its own `pyproject.toml`, `src/<pkg>/`, and `tests/`. The root `pyproject.toml` references only 3 packages in `[tool.uv.workspace].members` for Phase 0 (the others are installed independently / not yet wired):

```
novel-fusion/
├── pyproject.toml                  # PEP 621 workspace root (members = 3 Phase-0 pkgs)
├── conftest.py                     # ← sys.path shim (see below)
├── .env.example                    # Stripe test-mode + analytics + audit templates
├── packages/                       # 15 Python + 1 Rust (tauri-shell)
│   ├── llm-adapter/      (L2)      # Multi-provider LLM client
│   ├── memory/           (L3)      # 5-tier unified memory
│   ├── workflow-engine/  (L4)      # 11-state machine + commit + persist + retry
│   ├── agent-pool/       (L5)      # 11 role-based agents
│   ├── editor-tiptap/    (L6)      # web rich-text editor
│   ├── editor-docx/      (L6)      # DOCX backend
│   ├── editor-markdown/  (L6)      # markdown editor + diff/merge
│   ├── quality-gate/     (L7)      # 8-dim scoring + 62 AI-tic rules
│   ├── observability/    (L8)      # 4-artifact writers
│   ├── hooks/            (L8)      # 4-event hook registry
│   ├── web-monolith/     (side)    # FastAPI + Vue SPA + WS, Redis pub/sub, S3
│   ├── publishing-epub-tts/ (side)  # EPUB + TTS + Stripe billing (V2.8)
│   ├── publishing-latex/(side)      # 5 LaTeX templates
│   ├── publishing-cover-scheduler/(side)
│   ├── skill-pack/       (side)    # MCP + Obsidian + 37 genres
│   ├── sidecar/          (side)    # V2.8 · NovelFusionAdapter (orchestrator↔workflow)
│   └── tauri-shell/      (Rust)    # Tauri 2 desktop + mobile shell
├── scripts/
│   ├── check_fusion_manifest.py    # 10-rule validator (run pre-commit + CI)
│   ├── test_check_fusion_manifest.py # pytest for the checker itself
│   ├── test_semver_bump.py
│   ├── ci_docker_smoke.sh          # production docker smoke
│   ├── build_binary.py             # PyInstaller auto-update channel
│   ├── migrate_tenancy.py          # V2.4 multi-tenant schema
│   ├── migrate_to_postgres.py      # V2.6 multi-region PG
│   ├── release_publish.py
│   ├── chaos/                      # 7 chaos scenarios (kill_primary, partition, rto/rpo)
│   ├── ai_tic_rules/               # rule definitions
│   ├── monitor/                    # monitoring helpers
│   ├── observability/              # telemetry + 90-day analyzer + fixtures
│   └── __fixtures__/               # schema fixtures
├── tests/                          # cross-package integration + rto/rpo + chaos
├── docs/                           # 35 ADRs · 5 runbooks · deployment · diagrams
└── .claude-agents/
    └── skill-evolution-novel-fusion.md   # sidecar subagent consumed by parent
```

The 8-layer architecture table is canonical in `README.md §3`; keep it in sync if you add or rename a layer.

---

## Environment

### Python / encoding (Windows GBK trap)

```bash
# Always set UTF-8 — Windows defaults to GBK and corrupts stdout from checkers.
PYTHONIOENCODING=utf-8 python scripts/check_fusion_manifest.py --root .

# Always run from the repo root. The checker resolves packages/*/fusion-manifest.json
# relative to cwd; `cd scripts` will silently scan nothing.
cd "/c/Users/hp/OneDrive/240 - 项目/skill-evolution-studio/novel-fusion"
```

### Install

```bash
pip install -e .                     # workspace + 15 packages
# or
uv sync                              # uv preferred (uv workspace members = 3 Phase-0 pkgs)
cp .env.example .env                 # Stripe test-mode + DB paths
```

### Required env vars (V2.8)

`STRIPE_TEST_KEY=sk_test_...` and `STRIPE_WEBHOOK_SECRET=whsec_...` are required by `publishing_epub_tts.billing.stripe_client` — the module **refuses to import** without them. Tests install a fake stripe SDK plus set the key in conftest. See `.env.example` for the full list (Stripe, analytics DB, A/B DB, GDPR audit DB, quotas YAML).

---

## Common commands

| Goal | Command |
|---|---|
| Install workspace + 15 packages | `pip install -e .` (or `uv sync`) |
| Run full pytest suite (779) | `pytest` |
| Run a single package's tests | `pytest packages/agent-pool/tests -v` |
| Run a single test by name | `pytest packages/agent-pool/tests -v -k "test_dispatch"` |
| Validate fusion manifests (10 rules) | `python scripts/check_fusion_manifest.py` (exits 0–7 by failure class) |
| Verbose manifest check (per-rule ✓/✗/⚠) | `python scripts/check_fusion_manifest.py --verbose` |
| Test the checker itself | `pytest scripts/test_check_fusion_manifest.py -v` |
| Production docker smoke | `bash scripts/ci_docker_smoke.sh` |
| Chaos drill (CI tier) | `python scripts/chaos/run_chaos_drill.py --scenario kill_primary_region --tier mock` |
| Chaos drill (production tier) | `python scripts/chaos/run_chaos_drill.py --scenario network_partition --tier production` |
| 90-day telemetry analysis | `python scripts/observability/telemetry_90d.py` |
| Build PyInstaller binary | `python scripts/build_binary.py` |
| Roll a release | `python scripts/release_publish.py` |
| Migrate V2.4 multi-tenant | `python scripts/migrate_tenancy.py` |
| Migrate V2.6 multi-region PG | `python scripts/migrate_to_postgres.py` |
| Lint (ruff, ruleset E/F/I/W/B/UP, line-length 100) | `ruff check packages/ scripts/ tests/` |
| Format (black, line-length 100, py311) | `black packages/ scripts/ tests/` |
| Type-check (mypy, non-strict, py311) | `mypy packages/` |

> Per-package `pyproject.toml` files also define `pytest`, `ruff`, `mypy` configs — root config wins only for the workspace test discovery paths.

---

## How to add a package

1. Create `packages/<pkg-name>/` with the standard layout: `pyproject.toml` (PEP 621 + `[tool.setuptools.packages.find] where = ["src"]`), `src/<pkg_name>/__init__.py`, `tests/`, `README.md`, `CHANGELOG.md`.
2. Add `packages/<pkg-name>/fusion-manifest.json` following `docs/fusion-manifest.schema.md`; this is what `check_fusion_manifest.py` validates.
3. **Adding to the uv workspace is opt-in** — root `pyproject.toml [tool.uv.workspace].members` deliberately lists only 3 Phase-0 packages. New package joins the workspace only when a V-* decision-circle approves it; until then it lives as a standalone install.
4. Cross-package imports must remain within the same layer; consult `docs/adr/0001-novel-fusion-architecture.md` before crossing layer boundaries.

## How to add a fusion manifest rule

Each rule lives as a `CHECKED_RULES` entry in `scripts/check_fusion_manifest.py`. Increase the exit-code table in `scripts/README.md §4` if you add a new failure class, and document the rule in `docs/fusion-manifest.schema.md §7`. Stub-phase rule R6 is the reference for how to demote a rule to warning-only.

---

## Testing conventions

- **Layout:** `packages/<pkg>/src/<pkg>/<module>.py` ↔ `packages/<pkg>/tests/test_<module>.py`.
- **Rootdir trickery:** `conftest.py` at repo root walks `packages/*/src` and inserts each path into `sys.path` ahead of site-packages. **Do not delete this file** — without it, `from <pkg> import …` in tests fails because pytest doesn't auto-prepend `src/` for src-layouts.
- **Async tests:** per-package dev deps include `pytest-asyncio>=0.23`.
- **Cross-package integration tests:** live under `tests/` (not under any single package) and exercise multiple packages end-to-end.
- **Existing top-level test files:** `tests/test_chaos.py`, `tests/test_rto_rpo.py`, `tests/integration/*`.

## Lint / format / type

`ruff` rules are `E, F, I, W, B, UP`, line-length 100, target `py311` (E501 ignored). `black` line-length 100, py311. `mypy` Python 3.11, **non-strict** (so internal helpers may use `# type: ignore` with justification — public functions must type-hint). See `CONTRIBUTING.md §4` for the full style guide and Conventional Commits format.

---

## Manifest schema & AI-tic rules

- **Schema:** `docs/fusion-manifest.schema.md` (JSON Schema v1.0.0). 10 static rules (`schema_valid`, `layer_qg_coupling`, `license_compatible`, `deps_version_resolved`, `qg_weights_sum_to_one`, `source_aggregate_hash_matches`, `rollback_vector_format`, `rules_path_resolvable`, `fixtures_aligned_with_runner`, `audit_metadata_complete`) — full definitions in `scripts/README.md §5`.
- **AI-tic rules:** 59 unified rules (26 HARD · 31 SOFT · 2 INFO) catalogued in `docs/ai-tic-unified-rule-table.md`; enforcement code lives under `scripts/ai_tic_rules/` and at runtime in `packages/quality-gate/`.
- **Acceptance gates:** `docs/acceptance-criteria.md` is the 41/43 checklist that maps to CI smoke + integration suites.

---

## V2.8 specifics (Stripe / sidecar / telemetry / SOC2)

- **Stripe (test mode only):** `packages/publishing-epub-tts/src/publishing_epub_tts/billing/` exposes the `pricing CRUD` + `fpdf2 invoice` surface; `packages/web-monolith/src/web_monolith/routes/billing.py` exposes 4 REST endpoints (checkout, invoices, pricing GET/POST). **Production flip** = change `STRIPE_TEST_MODE` constant + supply live keys.
- **Sidecar:** `packages/sidecar/` defines `NovelFusionAdapter` bridging parent `task.json` ↔ novel-fusion 11-state `workflow-engine`. Consumed by `.claude-agents/skill-evolution-novel-fusion.md`.
- **Telemetry analyzer:** `scripts/observability/telemetry_90d.py` is a 6-axis, stdlib-only analyzer driven by `scripts/observability/__fixtures__/90d_synthetic.json`; output feeds back to `inhibit_rules` recommendations.
- **SOC2 / pentest:** `ops/soc2/` (control matrix + BCP/IRP/access-control/infosec/vendor-risk policies) and `ops/pentest/` (RFP, SoW, RoE, scope, 3-vendor evaluation). These are reference docs, not runtime code.

---

## Sidecar subagent contract

`.claude-agents/skill-evolution-novel-fusion.md` runs the 11-state loop **`init → outline → chapter_plan → draft → self_review → critic_review → revise → commit → memory_sync → finalize`** via the `NovelFusionAdapter`. The adapter is the **only** entry point from parent `skill-evolution-studio`'s `orchestrator` subagent into this repo's workflow engine — do not bypass it by importing `workflow_engine` directly from outside the package.

---

## Where to read more

| Question | Doc |
|---|---|
| What does each layer do? | `docs/novel-fusion-design.md` + `docs/adr/0001-novel-fusion-architecture.md` |
| How do I deploy this? | `docs/deployment.md` (10 paths · V2.2 → V2.7) |
| What's the diff for version X? | `CHANGELOG.md` (Keep a Changelog) + `RELEASE-NOTES.md` |
| What decisions led to the current state? | `docs/adr/0001-0035` |
| How do I diagnose an incident? | `docs/runbooks/{core-body-audit-failed,l3-commit-gate-slow,publishing-pipeline-slow,ws-event-delivery-slow,ws-queue-depth-high}.md` |
| What is the upstream-fusion contract? | `docs/fusion-manifest.schema.md` + `docs/license-audit.md` |
| What AI-tic rules apply? | `docs/ai-tic-unified-rule-table.md` |
| What does the parent runtime look like? | `../CLAUDE.md` |
| What is the handoff procedure to parent? | `../.workspaces/skill-evolution/proactivity/v10_snapshots/decision-handoff.md` |
