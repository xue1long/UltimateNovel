# SOC2 Type 1 Readiness Package — Novel Fusion

**Owner:** Engineering / Security WG
**Status:** READY FOR AUDIT FIRMS
**Last reviewed:** 2026-07-05
**Audit window (Type 1):** target 2026-08-01 → 2026-09-30 (single point-in-time)

---

## What this package is

This folder is the **SOC2 Type 1 readiness package** for Novel Fusion. It maps the existing
novel-fusion codebase to the 2022 SOC2 Trust Services Criteria (TSC), identifies gaps, and
ships:

1. The control matrix (64 Common Criteria × 3 in-scope TSCs).
2. Eight gap-closure policies and registers that fill the 40 % control gap.
3. A Drata / Vanta automation wiring plan (so continuous evidence collection starts on day 1
   of the audit).
4. An audit Statement of Work (SOW) skeleton for the CPA firm.
5. A budget + timeline that lands us at Type 1 in 6–10 weeks and Type 2 in 6 months.
6. A shortlist of audit firms (Linford & Co. + 4 Big-4 affiliates).
7. An evidence-pack folder template that maps 1-to-1 to control IDs and auditors' requests.

---

## In-scope Trust Services Categories

| TSC | Why in scope |
|---|---|
| **Security (Common Criteria)** | Mandatory baseline; all 33 CCs. |
| **Availability (A1)** | novel-fusion runs as a 24/7 web monolith + Tauri shell + publishing workers; uptime SLA marketed to authors. |
| **Confidentiality (C1)** | We process author manuscripts (unpublished creative work) and LLM API keys — both are confidential. |

**Out of scope (deferred):** Processing Integrity (P1) — no financial / payroll math; Privacy (P1–P8) — handled under GDPR separately, not SOC2 PII framework.

---

## How the package is organized

```
novel-fusion/ops/soc2/
├── README.md                  ← you are here
├── control-matrix.md          ← 64 CCs × 3 TSCs; covered | partial | gap
├── gap-closure/               ← 8 policies + registers that close the gap
│   ├── information-security-policy.md
│   ├── access-control-policy.md
│   ├── vendor-risk-register.md
│   ├── bcp.md                 ← Business Continuity Plan
│   ├── incident-response-plan.md
│   ├── change-management.md
│   ├── employee-training.md
│   └── asset-inventory.md
├── drata-vanta-wiring.md      ← automation & continuous monitoring plan
├── type1-audit-sow.md         ← engagement letter for CPA firm
├── budget-timeline.md         ← cost + 6–10 week schedule
├── auditor-shortlist.md       ← Linford & Co. + Big-4 candidates
└── evidence-pack-template/    ← folder tree populated by CI + manual collection
```

---

## Coverage summary (60 → 100 %)

| TSC | CCs in scope | Covered | Partial | Gap | % covered |
|---|---|---|---|---|---|
| Security | 33 | 19 | 9 | 5 | 58 % |
| Availability | 3 (A1.1–A1.3) | 2 | 1 | 0 | 67 % |
| Confidentiality | 2 (C1.1–C1.2) | 1 | 1 | 0 | 50 % |
| **Totals** | **38 criteria** | **22** | **11** | **5** | **58 %** |

(Counting per-criterion, not per-CC-row: see control-matrix.md for the per-TSC breakdown.)

After gap-closure deliverables ship: **38/38 = 100 %** with the evidence listed in
`evidence-pack-template/README.md`.

---

## Reading order

1. **Engineers**: `control-matrix.md` → find your subsystem → check `gap-closure/` for the
   control owner.
2. **Security WG**: `gap-closure/` policies → sign each one before audit kickoff.
3. **Project lead**: `budget-timeline.md` + `auditor-shortlist.md` → pick firm before
   2026-07-15.
4. **Auditors**: start at `evidence-pack-template/` (folder tree) then drill into
   `gap-closure/` and the existing CI artifacts under `novel-fusion/scripts/observability/`.

---

## What is already covered (the 60 %)

These are the *existing* controls that auditors will be able to walk through on day 1:

- **CI / CD security** (CC7.1, CC7.2): GitHub Actions OIDC → AWS, no static AWS keys; Renovate
  auto-merge for low-risk Dependabot PRs; signed release artifacts (cosign) per
  `novel-fusion/scripts/release_publish.py`.
- **Least privilege in code** (CC6.1 partial): `pre_write_hook.py` blocks `core_body` writes;
  `factory_paths.py` constrains scratch space to `.workspaces/skill-evolution/`.
- **Audit logging** (CC7.2): `scripts/observability/telemetry.py` emits structured events for
  every agent action; 90-day retention per `telemetry_90d.py`.
- **Configuration management** (CC8.1 partial): `.claude/rules.json` is the single source of
  truth; `scripts/bus.py` enforces who-calls-who.
- **Backup / restore (partial)** (A1.2): SQLite snapshots via `memory_pkg/atomic_write.py`
  in the memory package.
- **Encryption in transit** (CC6.6, C1.1): TLS 1.3 enforced at the Caddy reverse proxy;
  HTTPS-only cookies; HSTS preload list submitted.

The remaining 40 % is the policy + register layer. That is what the rest of this package
ships.

---

## Acceptance criteria

| # | Criterion | How to verify |
|---|---|---|
| AC-1 | Control matrix covers all 33 Security CCs + A1.1–A1.3 + C1.1–C1.2 | `control-matrix.md` row count = 38 |
| AC-2 | Every "gap" row has a deliverable in `gap-closure/` that closes it | Cross-reference table at end of `control-matrix.md` |
| AC-3 | Vendor register lists all 4th-party processors (Stripe, OIDC, LLM, ElevenLabs) | `gap-closure/vendor-risk-register.md` |
| AC-4 | Drata/Vanta wiring plan names a real automation for every CC with a CI artifact | `drata-vanta-wiring.md` §3 |
| AC-5 | Type 1 SOW uses AICPA template language | `type1-audit-sow.md` |
| AC-6 | Budget is in $20-100k range | `budget-timeline.md` |
| AC-7 | Auditor shortlist contains ≥ 1 boutique + ≥ 2 Big-4 | `auditor-shortlist.md` |
| AC-8 | Evidence-pack folder maps 1-to-1 to CCs | `evidence-pack-template/README.md` |
| AC-9 | `scripts/check_all.py` still passes 15/15 after the package lands | CI |

---

## Maintenance

- Every CC must have at least one **evidence owner** listed in `control-matrix.md`.
- The evidence owner uploads evidence to `evidence-pack-template/<CC-id>/` on every material
  change (weekly for monitoring, monthly for policy attestations).
- Quarterly review: re-run gap analysis; new repos added to `packages/` must show up in
  `gap-closure/asset-inventory.md` within 5 business days.

---

## Related docs in this repo

- `novel-fusion/docs/runbooks/` — 5 existing incident runbooks extended by
  `gap-closure/incident-response-plan.md`.
- `novel-fusion/scripts/observability/telemetry.py` — feeds Availability + Confidentiality
  controls.
- `novel-fusion/scripts/observability/telemetry_90d.py` — retention / restoration evidence.
- `novel-fusion/scripts/chaos/` — chaos tests that double as A1.2 / A1.3 evidence.
- `novel-fusion/packages/hooks/pre_write_hook.py` — CC6.1 enforcement evidence.
- `novel-fusion/scripts/check_all.py` — CC8.1 enforcement evidence (atomic checkers).
- `novel-fusion/ops/pentest/vendors/` — earlier vendor security review artifacts referenced
  by the Vendor Risk Register.