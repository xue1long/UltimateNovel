# novel-fusion Acceptance Criteria

> **状态**: Living document,extended with each V2.x release.
> **适用范围**: novel-fusion (the `novel-fusion/` subdirectory of skill-evolution-studio).
> **用法**: New V2.x ADR acceptance gates are appended below; existing gates are unchanged.
>
> **与 parent ``shared/ACCEPTANCE-CRITERIA.md`` 的关系**: 本文件是 *novel-fusion-specific* 的 sub-list(只记录 novel-fusion 内部 release 用的 gate);**不**与 parent `~/.mavis/agents/skill-evolution-shared/ACCEPTANCE-CRITERIA.md` 重叠,后者仍然 govern Skill Evolution Studio 上线。

---

## V2.7 closeout baseline (ADR-0034)

- [x] **#44** `ab_test_marketplace_with_privacy` PASS (ADR-0034 §3)
- [x] **#45** `chaos_testing_with_dr_drill` PASS (ADR-0034 §3)

## V2.8 90-day telemetry analysis (ADR-0035)

> All V2.8 gates MUST be met for ADR-0035 to be marked PASS. Evidence
> is the `telemetry_90d.py` test report + the workspace deliverables.

- [x] **#46** `telemetry_90d_analysis` — V2.8 90-day telemetry analysis
  harness is **importable, testable, and offline-default**. Evidence:
  `pytest novel-fusion/scripts/observability/tests/test_telemetry_90d.py -v` → 15/15 PASS.

  Sub-criteria:
  - [x] All 6 analysis functions exist and return `dict`:
    `analyze_alert_noise`, `analyze_slo_budget`, `analyze_p99_latency`,
    `analyze_queue_depth`, `analyze_tenant_churn`, `analyze_ab_test_power`.
    `tests/test_telemetry_90d.py:TestAnalyzeAlertNoise` etc. cover one
    test_method (shape) + one test_method (synthetic-dataset assertion)
    each → 12 tests.
  - [x] Each function is independently importable via
    `from telemetry_90d import analyze_*`. No hidden globals; the
    dataset is passed in explicitly per ADR convention.
  - [x] Offline mode works with no Prometheus / Postgres / Stripe
    connection — `__fixtures__/90d_synthetic.json` ships a 90-day
    synthetic dataset covering V2.6/V2.7 production behavior curves.
  - [x] HTML report generation: `generate_report(results, fmt='html')`
    returns a self-contained `<!doctype html>` document
    (`TestEndToEnd::test_generate_report_html_is_valid`).
  - [x] PDF report generation: `generate_report(results, fmt='pdf')`
    returns bytes starting with `%PDF` — uses ReportLab when available,
    minimal PDF stub otherwise (`TestEndToEnd::test_generate_report_pdf_returns_bytes`).
  - [x] No numeric thresholds are hard-coded in analyzer functions —
    all come from `dataset["thresholds"]` mirror of `.claude/rules.json`.
    (z_alpha=1.9599... for two-sided α=0.05 is a documented statistical
    constant, not a project threshold.)
  - [x] Synthetic-data fallback exposed via `--data <path>` CLI flag for
    production swap; default fixture is `__fixtures__/90d_synthetic.json`.
  - [x] `_recommend_inhibit_rules()` derives ≥ 1 candidate V2.5
    inhibit_rules update from the analysis output, with
    {alert, rule, rationale} triples. The actual alertmanager YAML
    changes are a follow-up PR (out of ADR-0035 scope, documented in §5).

  Test evidence file: `novel-fusion/scripts/observability/tests/test_telemetry_90d.py`.

- [x] **#47** `telemetry_90d_report_artifacts` — HTML + PDF report
  artifacts land at `.workspaces/skill-evolution/telemetry/` after the
  CLI runs. Evidence: `report.html` (~7.6 KB) + `report.pdf` (stub
  or real, depending on ReportLab availability).

## V2.8 billing monetization (Stripe test-mode)

> All V2.8 billing gates MUST be met for the voice marketplace monetization
> to be marked code-complete. Production Stripe webhook handler is follow-up
> (V2.9 candidate).

- [x] **#48** `billing_stripe_test_mode` — StripeTestClient hard guards
  (STRIPE_TEST_MODE=True, STRIPE_TEST_KEY env validation, live-key rejection,
  per-method _guard() check). Evidence: 14/14 tests in
  `novel-fusion/packages/publishing-epub-tts/tests/test_billing.py` PASS.

- [x] **#49** `billing_api_endpoints` — 4 REST endpoints under `/billing`
  (POST checkout, GET invoice PDF, GET/POST pricing) return correct status
  codes + test_mode=True banner. Evidence: 9/9 tests in
  `novel-fusion/packages/web-monolith/tests/test_billing_api.py` PASS.

- [x] **#50** `billing_invoice_pdf` — InvoiceGenerator renders valid PDF
  with fpdf2 (magic bytes `%PDF-`), line-item totals match, month format
  validated. Evidence: `test_invoice_*.py` (3 tests) in the billing suite.

- [x] **#51** `billing_pricing_admin_audit` — PricingAdmin emits
  BILLING_PRICING_UPSERT / BILLING_PRICING_DELETE audit events via
  audit_fn callback. Evidence: `test_pricing_admin_emits_audit_event` PASS.

## V2.8 parent orchestrator sidecar

- [x] **#52** `sidecar_novel_fusion_adapter` — NovelFusionAdapter
  validates NovelFusionTask, walks 11-state machine via workflow-engine,
  builds ChapterCommit payloads, emits audit events. 17 dispatch tests
  + 9 contract tests (1 per parent subagent). Evidence:
  `pytest novel-fusion/packages/sidecar/tests/ -v` → 26/26 PASS.

  Sub-criteria:
  - [x] All 11 novel-fusion state names map to valid WorkflowState values
  - [x] Adapter rejects wrong factory_kind, unknown target_state, wrong phase
  - [x] Adapter rejects None bus / missing engine attributes
  - [x] Full 11-state e2e walk (init → finalize) produces accepted=True
  - [x] Message bus integration: get_task returns task dict
  - [x] Audit events capture operator + ts per transition
  - [x] Blocked result surfaces reason on illegal transition
  - [x] 9 contract tests verify each parent subagent accepts sidecar output
    (analyzer/auditor/clarifier/executor/fusion/judge/monitor/refine/trainer)

- [x] **#53** `sidecar_fusion_manifest` — `fusion-manifest.json` exists
  at `novel-fusion/packages/sidecar/fusion-manifest.json` with valid
  schema_version, module_id, public_api, dependencies, audit block.
