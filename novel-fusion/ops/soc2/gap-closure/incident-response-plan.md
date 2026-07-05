# Incident Response Plan

**Document ID:** NF-SEC-IRP-001
**Owner:** Security WG
**Effective date:** 2026-07-15
**Review cycle:** Semi-annual (and after every SEV-1)

Closes SOC2 CC7.4 and CC7.5.

---

## §1. Purpose

This plan establishes how novel-fusion detects, responds to, contains, and recovers from
security incidents. It extends the five existing runbooks in
`novel-fusion/docs/runbooks/` (which cover operational incidents like the
`ws-queue-depth-high` runbook) by adding the security-incident layer.

---

## §2. Incident severity matrix

| Severity | Definition | Examples | Response time | Comms cadence |
|---|---|---|---|---|
| **SEV-1** | Customer data at risk; production down; regulatory threshold | Data breach, ransomware, full region outage, key compromise | Acknowledge within 15 minutes | Every 30 min internal; customer email within 4 hours |
| **SEV-2** | Limited data risk; degraded service | Single-tenant data leak, partial outage, suspected phishing | Acknowledge within 1 hour | Every 2 hours internal |
| **SEV-3** | No data risk; brief impact | Vulnerability disclosed (no exploit), failed login spike | Acknowledge within 4 hours | Daily standup |
| **SEV-4** | Informational | Vendor advisory, scanner noise | Next business day | Backlog |

---

## §3. Roles (CC7.4)

| Role | Primary | Backup |
|---|---|---|
| **Incident Commander (IC)** | Head of Engineering | Security WG chair |
| **Security Lead** | Security WG chair | External IR retainer (see §7) |
| **Communications Lead** | Founder | Marketing lead |
| **Customer Support Lead** | Head of CX | Support manager |
| **Engineering Lead** | On-call SRE | Backup SRE |
| **Legal / Compliance** | External counsel (see §7) | Founder |

The IC has authority over engineering decisions for the duration of the incident.

---

## §4. Detection sources

| Source | Type | Owner | Runbook |
|---|---|---|---|
| `scripts/observability/telemetry.py` | App + agent events | Engineering | (auto) |
| Datadog monitors | Infra anomalies | Engineering | `docs/runbooks/ws-queue-depth-high.md` |
| GitHub Dependabot / CodeQL | Vulnerability | Engineering | (auto-PR) |
| Trivy container scans | CVE in images | Engineering | (auto-PR) |
| Customer report | Manual | CX | (intake form) |
| Vendor advisory | Manual | Security WG | (intake form) |
| Bug bounty | External | Security WG | `novel-fusion/SECURITY.md` |
| AWS GuardDuty | Cloud anomaly | Engineering | (auto) |

---

## §5. Response procedure

### 5.1 Detect & declare (target: ≤ 15 minutes for SEV-1)

1. Detection source fires.
2. On-call acknowledges in PagerDuty.
3. IC declares incident in Slack #sec-incidents using `/incident sev1 <title>`.
4. Status page flipped to "Investigating".

### 5.2 Contain (target: ≤ 1 hour for SEV-1)

1. IC assembles the team on a dedicated Slack thread + Zoom bridge.
2. Containment actions per the relevant runbook:
   - **Data exfil suspected**: rotate all secrets, revoke compromised tokens, block egress at
     WAF.
   - **Ransomware**: isolate affected hosts via AWS Systems Manager; preserve snapshots.
   - **DDoS**: enable Cloudflare "Under Attack" mode; throttle at ALB.
   - **Bad deploy**: roll back via `scripts/release_publish.py` revert.
3. The 5 existing runbooks map to common scenarios:
   - `docs/runbooks/core-body-audit-failed.md` — SEV-2 (data-integrity alarm)
   - `docs/runbooks/l3-commit-gate-slow.md` — SEV-3 (build slowdown, not security)
   - `docs/runbooks/publishing-pipeline-slow.md` — SEV-3
   - `docs/runbooks/ws-event-delivery-slow.md` — SEV-2 (latency)
   - `docs/runbooks/ws-queue-depth-high.md` — SEV-2 (back-pressure)
4. IC authorizes any production access needed (pre_write_hook.py can be temporarily relaxed
   for emergency containment with audit trail).

### 5.3 Eradicate (target: ≤ 4 hours for SEV-1)

- Root cause identified and patched.
- Compromised credentials rotated.
- Backdoor code removed.

### 5.4 Recover (target: ≤ 1 RTO for SEV-1)

- Per `gap-closure/bcp.md` §4 — restore from backup or fail over.
- Validate via `scripts/check_all.py` and smoke tests.
- Customer-facing services confirmed green.

### 5.5 Post-incident review (within 5 business days for SEV-1/2)

- Blameless postmortem authored in `evidence-pack-template/CC7.4/postmortems/`.
- Action items assigned with owners and due dates.
- This incident-response plan updated if a gap was discovered.

---

## §6. Communication

### 6.1 Internal

- Slack #sec-incidents — all comms.
- Daily written summary posted during multi-day incidents.
- Incident folder created in Google Drive with all artifacts.

### 6.2 Customers

- Status page (status.novel-fusion.app) updated within 15 minutes of declaration.
- For SEV-1 or SEV-2 affecting customer data: email to affected customers within 4 hours.
- For data breaches: written notice within 72 hours (per CC7.4 + GDPR Art. 33).

### 6.3 Regulators

- Per legal counsel guidance within 72 hours of confirmed data breach.
- Per US state laws (e.g., CCPA) — notifications follow state-specific timelines.

### 6.4 Press

- Only the Founder speaks externally.
- Holding statement: "We are aware of an issue and investigating. Customer security is our
  top priority."

---

## §7. External retainers

| Function | Vendor | Contact | Contract |
|---|---|---|---|
| Incident response (DFIR) | Mandiant | ir@mandiant.com | Retainer (renewed annually) |
| Outside legal | Cooley LLP | partner name TBD | Engagement letter |
| Cyber insurance | Coalition | claims@coalitioninc.com | Active policy |

These are pre-authorized to be engaged by the IC.

---

## §8. Evidence collection during incidents

All incident artifacts are preserved for 7 years:

- Slack thread exports (JSON) → `evidence-pack-template/CC7.4/slack-exports/`
- Status page screenshots (every 30 minutes) → `evidence-pack-template/CC7.4/status-page/`
- Customer emails sent → `evidence-pack-template/CC7.4/customer-comms/`
- Decision log (who decided what when) → `evidence-pack-template/CC7.4/decisions/`
- Code commits during the incident → git history (immutable)

---

## §9. Metrics

Tracked monthly:

- Mean time to detect (MTTD)
- Mean time to acknowledge (MTTA)
- Mean time to contain (MTTC)
- Mean time to recover (MTTR)
- Postmortem action-item closure rate

Posted to `evidence-pack-template/CC7.4/metrics/monthly.csv`.

---

## §10. Tabletop exercises

Quarterly tabletop exercises cover different scenarios:

- Q1: data exfiltration via compromised LLM API key
- Q2: ransomware on a publishing worker
- Q3: DDoS during a product launch
- Q4: rogue employee with admin access

Records at `evidence-pack-template/CC7.4/tabletops/`.

---

## Version history

| Version | Date | Author | Notes |
|---|---|---|---|
| 1.0 | 2026-07-05 | Security WG | Initial SOC2 Type 1 readiness package |