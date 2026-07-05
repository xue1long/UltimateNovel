# Access Control Policy

**Document ID:** NF-SEC-POL-002
**Owner:** Security WG
**Effective date:** 2026-07-15
**Review cycle:** Annual

This policy closes SOC2 CC6.2, CC6.3, CC6.5.

---

## §1. Identity & authentication

All production access requires:

- **SSO via OIDC** (Auth0 for customers, WorkOS for employees). No local passwords.
- **Hardware MFA** (YubiKey or TOTP) for all employees.
- **Phishing-resistant MFA** (passkey or WebAuthn) for all admins.
- **Just-in-time elevation**: production DB access requires a 1-hour break-glass request
  approved in Slack #sec-access by the Security WG chair.

Bypassing MFA requires dual approval from Founder + Security WG chair, expires in 4 hours,
and is logged to `evidence-pack-template/CC6.2/mfa-bypasses.json`.

---

## §2. Prior authorization for new / modified access (CC6.2)

New access (production deploy, customer data export, secret read) requires:

1. A GitHub PR or Linear ticket with the **access-change** label.
2. Approval from the resource owner listed in the CODEOWNERS file.
3. For customer data: explicit customer consent captured in the ticket.

Templates:

- **New employee onboarding**: `evidence-pack-template/CC6.2/templates/onboarding.md`
- **Contractor access**: `evidence-pack-template/CC6.2/templates/contractor.md`
- **Production DB break-glass**: `evidence-pack-template/CC6.2/templates/break-glass.md`

Quarterly the Security WG reviews all standing access for appropriateness.

---

## §3. Removal of access (CC6.3)

| Trigger | Action | SLA |
|---|---|---|
| Employee termination (involuntary) | All access revoked within 1 hour by HR ticket | 1 hour |
| Employee resignation | All access revoked by last working day | 5 business days |
| Contractor end-of-contract | All access revoked within 24 hours | 24 hours |
| Role change | Old-role access removed on effective date | 1 business day |
| Lost / stolen device | Remote wipe + key revocation | 1 hour |

A monthly attestation by HR confirms every employee on payroll has only the access they
need. Attestation is filed at `evidence-pack-template/CC6.3/monthly-attestations.csv`.

---

## §4. Discontinuing protection (CC6.5)

When a system is decommissioned:

1. Owner files a `system-decommission` ticket.
2. Security WG approves the decommission.
3. All access removed; AWS IAM role deleted; DNS record removed.
4. Final snapshot encrypted and archived for 7 years.
5. Decommission record filed at `evidence-pack-template/CC6.5/decommissions.csv`.

If a system is being *replaced*, both old and new exist for a maximum of 30 days.
Decommissioning the old system before day 30 requires Security WG chair approval.

---

## §5. Privileged access review

- **Admin accounts** (root, AWS root, GitHub org owner) are inventoried at
  `evidence-pack-template/CC6.2/admin-inventory.csv` and reviewed monthly.
- **Standing production access** is reviewed quarterly.
- **API keys** (LLM, Stripe, OIDC) are inventoried and rotated on a 90-day cadence.
- **Customer data access** is reviewed for each customer annually.

All findings are tracked in the same monthly attestation file.

---

## §6. Password / secret hygiene

- No passwords stored in code or `.env` files committed to git. Pre-commit hook enforces.
- Secrets stored in AWS Secrets Manager or Doppler; rotation automatic where possible.
- Personal access tokens reviewed quarterly; unused tokens revoked.

---

## §7. Exceptions

Exceptions to this policy require Security WG chair approval, are time-limited (max 90
days), and are logged at `evidence-pack-template/CC6.5/exceptions.csv`.

---

## Version history

| Version | Date | Author | Notes |
|---|---|---|---|
| 1.0 | 2026-07-05 | Security WG | Initial SOC2 Type 1 readiness package |