# Information Security Policy

**Document ID:** NF-SEC-POL-001
**Owner:** Security WG (Engineering)
**Effective date:** 2026-07-15
**Review cycle:** Annual (next review 2027-07-15)
**Approval:** Founder + Security WG chair

This is the umbrella information security policy. It satisfies SOC2 CC1.1, CC1.2, CC1.5,
CC3.3, CC5.3, C1.1, and C1.2 by establishing the rules under which novel-fusion operates.

---

## §1. Code of conduct and ethical values (CC1.1)

novel-fusion operates under the following commitments:

1. **Honesty in publishing.** Authors retain IP. We do not train foundation models on
   customer manuscripts. Every LLM call passes through `novel-fusion/packages/llm-adapter`
   which records the provider + prompt hash, never the body, in `scripts/observability/telemetry.py`.
2. **No silent data sale.** Customer content is never sold, licensed, or shared with third
   parties except the named subprocessors in `gap-closure/vendor-risk-register.md`.
3. **Open disclosure of breaches.** Any incident categorized SEV-1 or SEV-2 is disclosed to
   affected customers within 72 hours, per `gap-closure/incident-response-plan.md`.
4. **Whistleblower protection.** Employees may report concerns to the Security WG chair or
   the founder; retaliation is itself a fireable offense.

These commitments are published at `novel-fusion/docs/code-of-conduct.md` (to be added
within 7 days of policy effective date) and referenced in every employment agreement.

---

## §2. Board oversight (CC1.2)

novel-fusion is a small company and does not maintain a formal corporate board. Instead:

- The **Founder** acts as the senior accountable executive.
- A **Security Working Group** chaired by the Head of Engineering acts as the de facto
  board for security matters.
- A **Privacy & Risk Advisor** (external) reviews security decisions quarterly and signs
  off on material changes.

Quarterly the Security WG produces a one-page memo to the Founder covering:

- Status of SOC2 Type 1 readiness (this package).
- Status of SOC2 Type 2 readiness (future).
- Open risks (severity, owner, mitigation date).
- Any incident postmortems from the quarter.

The memo is uploaded to `evidence-pack-template/CC1.2/` and signed by the Founder.

---

## §3. Authority, responsibility, and accountability (CC1.5)

Roles and authority are codified in `novel-fusion/docs/adr/0001-novel-fusion-architecture.md`
(the three-powers doctrine) and `.claude/agents/*.md` (the 9 subagents under Claude Code
mode). The matrix:

| Role | Authority | Accountability |
|---|---|---|
| **Judge** (Analyst + Reviewer subagents) | Decision rights on accept / reject | Each decision logged to `judge_result/` |
| **Executor** (subagents + CI) | Action rights: write code, run builds | Each action logged to `telemetry.jsonl` |
| **Auditor** (Auditor subagent + check_all.py) | Inspection rights only | Each inspection produces a check report |

No single subagent or employee may exercise any two of these powers simultaneously. This
is enforced at runtime by `scripts/bus.py`.

Violations are tracked in `evidence-pack-template/CC1.5/violations.json`. If a violation
count > 0 in any quarter, the Security WG chair convenes a special review.

---

## §4. Fraud risk (CC3.3)

Fraud risk in novel-fusion is concentrated in three areas:

1. **LLM bill inflation.** A malicious or buggy agent could burn LLM tokens. Mitigations:
   - Per-tenant rate limit at `packages/llm-adapter/src/llm_adapter/core.py`.
   - Monthly cost review; alert at 110 % of budget.
   - Every LLM call signed with a nonce so replays are rejected.
2. **Author IP exfiltration.** An employee could copy manuscripts. Mitigations:
   - RBAC: only the assigned editor and the author can read `manuscript://...`.
   - All reads logged; >10 reads/hour triggers SEV-2 alert.
3. **Stripe payout fraud.** A bad actor could reroute author payouts. Mitigations:
   - Stripe Connect with KYC; payouts require both author AND platform approval above $1k.
   - All payout events reviewed weekly by Finance.

Fraud risk is re-assessed annually and any new product line is risk-assessed before launch.

---

## §5. Confidential information classification (C1.1)

novel-fusion classifies all data into four tiers:

| Tier | Examples | Storage | Access |
|---|---|---|---|
| **Public** | Marketing site, open-source code | Any | Anyone |
| **Internal** | Roadmap, ADRs, runbooks | GitHub (private org) | All employees + NDA contractors |
| **Confidential** | Unpublished manuscripts, LLM API keys, Stripe keys | Encrypted at rest (KMS), TLS in transit | Named employees on need-to-know |
| **Restricted** | Customer PII (email, billing), author payout bank info | AWS RDS with column-level encryption | Direct author + assigned employees only |

Every data store must have a `classification: <tier>` annotation in its README or schema.
This is enforced manually for now (see roadmap for automation in Q4 2026).

---

## §6. Confidential information disposal (C1.2)

Disposal procedures:

- **Manuscripts**: when an author closes their account, manuscripts are soft-deleted
  immediately, hard-deleted after 30 days, and unrecoverable after 90 days via S3 lifecycle
  policy. Disposal is logged at `evidence-pack-template/C1.2/manuscript-disposals.csv`.
- **LLM API keys**: rotated every 90 days. Old keys are revoked at the provider then
  deleted from our secret manager within 24 hours. Rotation evidence is in
  `evidence-pack-template/C1.2/key-rotation.csv`.
- **Backups**: encrypted with KMS, retained 35 days, then destroyed by S3 lifecycle.
  Destruction log at `evidence-pack-template/C1.2/backup-destruction.csv`.
- **Employee devices**: re-imaged on offboarding; encryption keys destroyed; certificate
  of destruction filed.

---

## §7. Policy maintenance

This policy is reviewed annually by the Security WG and approved by the Founder. Material
changes are communicated to all employees within 5 business days and acknowledged via
the HR system.

The version history is at the bottom of this file. The current version is the authoritative
version; older versions are retained for audit but marked superseded.

---

## Version history

| Version | Date | Author | Notes |
|---|---|---|---|
| 1.0 | 2026-07-05 | Security WG | Initial SOC2 Type 1 readiness package |