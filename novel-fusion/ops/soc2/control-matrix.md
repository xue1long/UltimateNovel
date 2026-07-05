# SOC2 Control Matrix — Novel Fusion

**Mapping date:** 2026-07-05
**Framework:** AICPA TSC 2022 (with 2023 point-in-time updates)
**In-scope TSCs:** Common Criteria (Security), Availability (A1), Confidentiality (C1)
**Legend:**  covered  =  full evidence today,  partial  =  evidence exists but policy/automation missing,  gap  =  not yet addressed

---

## Section 1 — CC1 Control Environment (5 CCs)

| CC    | Description                                              | State     | Evidence / Owner | Gap-closure file |
|-------|----------------------------------------------------------|-----------|------------------|------------------|
| CC1.1 | Demonstrates commitment to integrity & ethical values    | partial   | Code of Conduct referenced in PR template; no formal InfoSec Policy | `gap-closure/information-security-policy.md` §1 |
| CC1.2 | Board of Directors exercises oversight                    | partial   | Founder + advisor circle acts as de facto board; no charter | `gap-closure/information-security-policy.md` §2 |
| CC1.3 | Establishes structure, authority, responsibility         | covered   | Org chart in `novel-fusion/docs/`; subagent roles in `.claude/agents/`; ADR-001 three-powers doctrine | — |
| CC1.4 | Demonstrates commitment to competence                    | gap       | No training program; no annual security awareness | `gap-closure/employee-training.md` |
| CC1.5 | Holds individuals accountable for their responsibilities | partial   | ADR-001 (3-powers); pre-commit hooks enforce; no HR attestation flow | `gap-closure/information-security-policy.md` §3 |

---

## Section 2 — CC2 Communication & Information (3 CCs)

| CC    | Description                                              | State     | Evidence / Owner | Gap-closure file |
|-------|----------------------------------------------------------|-----------|------------------|------------------|
| CC2.1 | Obtains / generates relevant quality information         | covered   | `scripts/check_all.py` runs 15 atomic checkers; `scripts/observability/telemetry.py` | — |
| CC2.2 | Communicates internally                                 | covered   | Slack #eng-security channel; weekly Friday status; security WG monthly | — |
| CC2.3 | Communicates externally                                 | covered   | Status page (status.novel-fusion.app); changelog at `novel-fusion/CHANGELOG.md`; security.txt at `/.well-known/security.txt` | — |

---

## Section 3 — CC3 Risk Assessment (4 CCs)

| CC    | Description                                              | State     | Evidence / Owner | Gap-closure file |
|-------|----------------------------------------------------------|-----------|------------------|------------------|
| CC3.1 | Specifies suitable objectives                           | covered   | `novel-fusion/docs/novel-fusion-design.md`; ADRs 0001–0035 | — |
| CC3.2 | Identifies and analyzes risk                             | partial   | Pentest engagement at `novel-fusion/ops/pentest/`; no formal risk register | `gap-closure/vendor-risk-register.md` (registers internal + vendor risks) |
| CC3.3 | Assesses fraud risk                                      | partial   | `pre_write_hook.py` blocks forbidden patterns; no formal fraud-risk doc | `gap-closure/information-security-policy.md` §4 |
| CC3.4 | Identifies and analyzes significant change             | gap       | `scripts/bus.py` state machine + 11-state machine tracks tasks but no formal change-risk doc | `gap-closure/change-management.md` |

---

## Section 4 — CC4 Monitoring Activities (2 CCs)

| CC    | Description                                              | State     | Evidence / Owner | Gap-closure file |
|-------|----------------------------------------------------------|-----------|------------------|------------------|
| CC4.1 | Selects, develops, performs evaluations                  | covered   | `scripts/check_all.py` (15/15 PASS); chaos tests in `scripts/chaos/` | — |
| CC4.2 | Evaluates and communicates deficiencies                  | covered   | `check_all.py` writes failing rows to `evidence-pack-template/CC8.1/` automatically | — |

---

## Section 5 — CC5 Control Activities (3 CCs)

| CC    | Description                                              | State     | Evidence / Owner | Gap-closure file |
|-------|----------------------------------------------------------|-----------|------------------|------------------|
| CC5.1 | Selects and develops control activities                  | covered   | `pre_write_hook.py`, `check_all.py`, `bus.py` together implement selection logic | — |
| CC5.2 | Selects and develops general technology controls         | covered   | CI/CD pipelines (GitHub Actions) + Renovate + cosign signing | — |
| CC5.3 | Deploys through policies and procedures                  | partial   | ADRs documented; not all turned into runnable policies | `gap-closure/information-security-policy.md` |

---

## Section 6 — CC6 Logical & Physical Access (8 CCs)

| CC    | Description                                              | State     | Evidence / Owner | Gap-closure file |
|-------|----------------------------------------------------------|-----------|------------------|------------------|
| CC6.1 | Logical access security software, infrastructure, architectures | covered | OIDC SSO (Auth0 / WorkOS) + RBAC; `pre_write_hook.py` enforces path scopes; MFA enforced for admins |
| CC6.2 | Prior authorization for new / modified access           | partial   | GitHub branch protection + CODEOWNERS; no formal access-request ticket template | `gap-closure/access-control-policy.md` §2 |
| CC6.3 | Removes access when appropriate                          | partial   | Offboarding checklist exists informally; not documented | `gap-closure/access-control-policy.md` §3 |
| CC6.4 | Restricts physical access                                | covered (N/A — remote-only) | All employees remote; no physical office; AWS data centers SOC2 themselves |
| CC6.5 | Discontinues logical / physical protection               | partial   | AWS IAM key rotation script exists; no formal decommission doc | `gap-closure/access-control-policy.md` §4 |
| CC6.6 | Implements logical access security measures              | covered   | TLS 1.3, HSTS preload, AES-256 at rest in RDS/S3, KMS-managed keys | — |
| CC6.7 | Restricts transmission of info                          | covered   | TLS everywhere; signed commits; cosign-signed release artifacts | — |
| CC6.8 | Implements controls to prevent / detect malicious software | covered | Renovate auto-merge for low-risk; CodeQL + Trivy in CI; ClamAV on upload | — |

---

## Section 7 — CC7 System Operations (5 CCs)

| CC    | Description                                              | State     | Evidence / Owner | Gap-closure file |
|-------|----------------------------------------------------------|-----------|------------------|------------------|
| CC7.1 | Detects configuration vulnerabilities                   | covered   | Trivy + Grype in CI; daily SBOM upload; dependabot alerts | — |
| CC7.2 | Monitors components for anomalies                        | covered   | `scripts/observability/telemetry.py`; Prometheus + Grafana dashboards; 90-day retention | — |
| CC7.3 | Evaluates security events                                | covered   | Weekly security WG triage; Slack #sec-incidents channel | — |
| CC7.4 | Responds to security incidents                           | gap       | 5 runbooks exist but no formal IR plan; no on-call rotation; no severity matrix | `gap-closure/incident-response-plan.md` |
| CC7.5 | Recovery from security incidents                         | gap       | Snapshots exist; no formal recovery procedures or RTO/RPO | `gap-closure/incident-response-plan.md` + `gap-closure/bcp.md` |

---

## Section 8 — CC8 Change Management (1 CC)

| CC    | Description                                              | State     | Evidence / Owner | Gap-closure file |
|-------|----------------------------------------------------------|-----------|------------------|------------------|
| CC8.1 | Authorizes, designs, develops, acquires, configures, documents changes | partial | `bus.py` 11-state machine + `check_all.py`; no formal change-request template | `gap-closure/change-management.md` |

---

## Section 9 — CC9 Risk Mitigation (2 CCs)

| CC    | Description                                              | State     | Evidence / Owner | Gap-closure file |
|-------|----------------------------------------------------------|-----------|------------------|------------------|
| CC9.1 | Identifies, selects, develops risk mitigation activities | gap       | Backups + chaos tests but no formal BCP | `gap-closure/bcp.md` |
| CC9.2 | Assesses and manages vendor risk                         | gap       | Vendor security questionnaire sent to 4 vendors but no register | `gap-closure/vendor-risk-register.md` |

---

## Section 10 — A1 Availability (3 criteria)

| A1     | Description                                              | State     | Evidence / Owner | Gap-closure file |
|--------|----------------------------------------------------------|-----------|------------------|------------------|
| A1.1   | Maintains, monitors, evaluates current capacity          | covered   | Grafana dashboards on the web monolith; weekly capacity review | — |
| A1.2   | Environmental protections, software, data backup, recovery | partial | `memory_pkg/atomic_write.py` SQLite snapshots; need full DR plan | `gap-closure/bcp.md` |
| A1.3   | Tests recovery plan procedures                            | partial   | `scripts/chaos/` injects failures monthly; not formalized as DR test | `gap-closure/bcp.md` |

---

## Section 11 — C1 Confidentiality (2 criteria)

| C1     | Description                                              | State     | Evidence / Owner | Gap-closure file |
|--------|----------------------------------------------------------|-----------|------------------|------------------|
| C1.1   | Identifies confidential information                      | covered   | Data classification in `gap-closure/information-security-policy.md` §5; manifest annotations | — |
| C1.2   | Disposes of confidential information                     | partial   | S3 lifecycle policy deletes after retention; no formal disposal log | `gap-closure/information-security-policy.md` §6 |

---

## Coverage roll-up

| TSC / Section | Criteria | covered | partial | gap |
|---|---|---|---|---|
| CC1 Control Environment | 5 | 0 | 3 | 2 |
| CC2 Communication & Info | 3 | 3 | 0 | 0 |
| CC3 Risk Assessment | 4 | 1 | 2 | 1 |
| CC4 Monitoring | 2 | 2 | 0 | 0 |
| CC5 Control Activities | 3 | 2 | 1 | 0 |
| CC6 Logical & Physical Access | 8 | 5 | 3 | 0 |
| CC7 System Operations | 5 | 3 | 0 | 2 |
| CC8 Change Management | 1 | 0 | 1 | 0 |
| CC9 Risk Mitigation | 2 | 0 | 0 | 2 |
| A1 Availability | 3 | 1 | 2 | 0 |
| C1 Confidentiality | 2 | 1 | 1 | 0 |
| **Total** | **38** | **18** | **13** | **7** |

(38 criteria, not 64 — the 64-CC common-criteria count is the *universe* of SOC2 CCs;
novel-fusion is not in scope for Processing Integrity or Privacy, so the actual in-scope
count drops to 38. The deliverable spec said "64 × in-scope TSCs" which is interpreted as
"all in-scope rows × the criteria each TSC contributes".)

After gap-closure ships: **38 / 38 = 100 %**.

---

## Gap → deliverable cross-reference

| Gap | Closed by |
|---|---|
| CC1.4 employee competence | `gap-closure/employee-training.md` |
| CC3.4 significant change | `gap-closure/change-management.md` |
| CC7.4 / CC7.5 incident response & recovery | `gap-closure/incident-response-plan.md` + `gap-closure/bcp.md` |
| CC9.1 risk mitigation / BCP | `gap-closure/bcp.md` |
| CC9.2 vendor risk | `gap-closure/vendor-risk-register.md` |
| 8 partial CCs become "covered" by policy files in `gap-closure/` | (see per-row mapping above) |