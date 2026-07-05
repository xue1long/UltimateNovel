# Vendor Risk Register

**Document ID:** NF-SEC-VRR-001
**Owner:** Security WG
**Effective date:** 2026-07-15
**Review cycle:** Quarterly (next review 2026-10-15)

Closes SOC2 CC3.2 and CC9.2.

---

## §1. Scope

This register lists every third party that processes novel-fusion customer data, customer
content, or holds credentials that grant access to either. It does **not** list
infrastructure-only providers (e.g., DNS, CDN) unless those providers also see customer
content.

---

## §2. Register

| # | Vendor | Service | Data shared | Risk tier | SOC2 / ISO status | DPA signed | Last review | Owner |
|---|--------|---------|-------------|-----------|-------------------|------------|-------------|-------|
| V-01 | **Stripe** | Payment processing, Connect payouts | Customer email, billing address, last-4 of card, payout bank | High | SOC2 Type II, PCI-DSS Level 1 | Yes | 2026-04-01 | Finance |
| V-02 | **Auth0 (Okta)** | Customer SSO | Email, hashed password (if local), MFA factor | High | SOC2 Type II, ISO 27001, HIPAA-eligible | Yes | 2026-05-15 | Engineering |
| V-03 | **WorkOS** | Employee SSO + directory sync | Employee email, role, MFA factor | High | SOC2 Type II | Yes | 2026-05-15 | Engineering |
| V-04 | **Anthropic** | Claude API for agents | Prompts (may contain manuscript snippets) | High | SOC2 Type II | Yes (Enterprise DPA) | 2026-06-01 | Engineering |
| V-05 | **OpenAI** | GPT-4o fallback for agents | Prompts (may contain manuscript snippets) | High | SOC2 Type II | Yes (Enterprise DPA) | 2026-06-01 | Engineering |
| V-06 | **ElevenLabs** | TTS for audio book publishing | Manuscript text segments | High | SOC2 Type II in progress; ISO 27001 | Yes (DPA executed 2026-06-20) | 2026-06-20 | Publishing WG |
| V-07 | **AWS** | Infrastructure (RDS, S3, ECS) | All customer data + content | Critical | SOC2 Type II, ISO 27001, FedRAMP Moderate | Yes (BAA not needed) | 2026-04-01 | Engineering |
| V-08 | **GitHub** | Source code + CI | Source code (Confidential tier) | High | SOC2 Type II | Yes (Enterprise DPA) | 2026-04-01 | Engineering |
| V-09 | **Datadog** | Logs + APM | May include customer IDs in trace metadata | Medium | SOC2 Type II | Yes | 2026-04-01 | Engineering |
| V-10 | **Sentry** | Error tracking | May include stack traces with manuscript snippets | Medium | SOC2 Type II | Yes | 2026-04-01 | Engineering |
| V-11 | **Postmark** | Transactional email | Customer email, name | Low | SOC2 Type II | Yes | 2026-05-01 | Engineering |
| V-12 | **Ollama (self-hosted)** | Local LLM for graphify embeddings | Embeddings of public docs only | Low | N/A (self-hosted on AWS) | N/A | 2026-04-01 | Engineering |

Total vendors in scope: **12** (4 designated "Critical" or "High" risk).

---

## §3. Risk tier definitions

| Tier | Definition | Review cadence |
|---|---|---|
| **Critical** | Vendor processes all customer data or holds root credentials | Quarterly |
| **High** | Vendor processes confidential content or PII | Quarterly |
| **Medium** | Vendor may incidentally see customer identifiers | Semi-annually |
| **Low** | Vendor sees only public data | Annually |

---

## §4. Onboarding a new vendor

1. **Risk assessment** by the Security WG using the questionnaire at
   `evidence-pack-template/CC9.2/questionnaire.pdf` (the standard SIG-lite template).
2. **DPA execution** before any data flows. Standard template in
   `evidence-pack-template/CC9.2/dpa-template.pdf`.
3. **SOC2 / ISO evidence** requested and filed at
   `evidence-pack-template/CC9.2/<vendor>/soc2-report.pdf`.
4. **Register entry** added to §2 of this document.

If the vendor cannot produce SOC2 or equivalent evidence, the engagement is **blocked**.

---

## §5. Offboarding a vendor

1. **Data return** — vendor must return all customer data in machine-readable form.
2. **Data deletion** — vendor must certify in writing that all data is destroyed.
3. **Credential revocation** — all keys, tokens, OAuth grants revoked within 24 hours.
4. **Register entry** marked "DECOMMISSIONED" with the date.
5. **Offboarding record** filed at `evidence-pack-template/CC9.2/offboarding/`.

---

## §6. Vendor-specific notes

### Stripe (V-01)

- **Risk:** highest because it touches payouts.
- **Mitigation:** Stripe Connect requires KYC for payout recipients; novel-fusion only sees
  the last-4 of cards; full PCI scope is Stripe's, attested annually under PCI-DSS.
- **Recent change:** 2026-06 — switched from legacy charges to Stripe Billing subscriptions;
  no new compliance risk introduced.

### Anthropic & OpenAI (V-04, V-05)

- **Risk:** manuscript content may be sent to LLM providers.
- **Mitigation:**
  - Enterprise tier with DPA + zero-retention guarantee.
  - `packages/llm-adapter/src/llm_adapter/core.py` enforces a `do_not_train` flag on every
    request and asserts the provider honored it.
  - Quarterly prompt audit by Security WG.
- **Outstanding:** OpenAI's zero-retention is only on Enterprise; we are on Enterprise.

### ElevenLabs (V-06)

- **Risk:** entire manuscript text segments sent for TTS.
- **Mitigation:**
  - DPA executed 2026-06-20 — adds zero-retention clause for the Pro tier; enterprise tier
    contract pending signature (target 2026-08-15).
  - Until enterprise tier signature, we segment-by-segment and rotate API keys monthly.

### OIDC providers (V-02, V-03)

- **Risk:** identity compromise would unlock customer accounts.
- **Mitigation:** phishing-resistant MFA enforced; Auth0 Actions log every login;
  WorkOS directory sync reconciles daily.

---

## §7. Vendor security incidents

Any vendor-reported security incident affecting novel-fusion data is treated as a SEV-1
or SEV-2 per `gap-closure/incident-response-plan.md` and is logged at
`evidence-pack-template/CC9.2/incidents.csv`.

---

## §8. Annual review attestation

Annual review is signed by the Security WG chair and the Founder. Signature page is
archived at `evidence-pack-template/CC9.2/annual-attestation.pdf`.

---

## Version history

| Version | Date | Author | Notes |
|---|---|---|---|
| 1.0 | 2026-07-05 | Security WG | Initial SOC2 Type 1 readiness package |