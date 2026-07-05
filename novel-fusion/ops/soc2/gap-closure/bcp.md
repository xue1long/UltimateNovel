# Business Continuity & Disaster Recovery Plan

**Document ID:** NF-SEC-BCP-001
**Owner:** Security WG + Engineering
**Effective date:** 2026-07-15
**Review cycle:** Semi-annual (next review 2026-12-15)

Closes SOC2 A1.2, A1.3, CC7.5, CC9.1.

---

## §1. Scope

This plan covers novel-fusion production systems:

- `web-monolith` (FastAPI app on ECS Fargate, us-east-1 primary, us-west-2 standby)
- `publishing-*` workers (epub-tts, latex, cover-scheduler) on ECS Fargate
- `memory` SQLite store (per-tenant) plus shared Postgres in RDS
- `tauri-shell` desktop binaries (no live service but build pipeline is in scope)

Out of scope: marketing site (status page served from Cloudflare with origin shield).

---

## §2. Recovery objectives

| System | RTO (Recovery Time Objective) | RPO (Recovery Point Objective) | Tier |
|---|---|---|---|
| `web-monolith` | 1 hour | 5 minutes | Tier 1 (critical) |
| `publishing-*` | 4 hours | 1 hour | Tier 1 |
| `memory` (shared Postgres) | 1 hour | 5 minutes | Tier 1 |
| `memory` (per-tenant SQLite) | 24 hours | 24 hours | Tier 2 |
| `tauri-shell` build pipeline | 24 hours | N/A (rebuildable) | Tier 3 |

RTO/RPO are reviewed annually and adjusted based on incident history.

---

## §3. Backup strategy

### 3.1 RDS Postgres (shared)

- Automated daily snapshot at 03:00 UTC, 35-day retention.
- Continuous WAL archiving to S3 (`s3://nf-backups/wal/`), 35-day retention.
- Cross-region copy: daily snapshot copied to `us-west-2` within 4 hours.
- KMS-encrypted with key rotated annually.

### 3.2 S3 buckets

- Versioning enabled on every bucket containing customer data.
- Cross-region replication to `us-west-2`.
- Lifecycle: non-current versions deleted after 35 days; current versions per retention
  rules in `gap-closure/information-security-policy.md` §6.

### 3.3 Per-tenant SQLite (`memory_pkg`)

- Atomic write to local file plus mirrored copy to S3 every 5 minutes via
  `memory_pkg/atomic_write.py`.
- On tenant reconnection, mirror is the source of truth.
- 24-hour RPO means a maximum of 24 hours of unsynced writes is lost.

### 3.4 Secrets

- AWS Secrets Manager — versioned, automatic rotation where supported.
- Doppler (LLM API keys) — versioned, manual rotation 90-day cadence.

---

## §4. Failover procedures

### 4.1 us-east-1 region failure

1. Engineering on-call declares SEV-1 per `gap-closure/incident-response-plan.md`.
2. DNS failover: Route 53 health check flips to ALB in `us-west-2` within 60 seconds.
3. RDS read-replica in `us-west-2` is promoted to primary (5-10 minutes manual).
4. Workers redeployed to `us-west-2` ECS cluster via Terraform (15-20 minutes).
5. Smoke tests run; status page updated; customer comms sent.

Total RTO target: 1 hour for Tier 1.

### 4.2 Single-service failure (e.g., publishing-epub-tts)

1. ECS service restarts unhealthy tasks automatically.
2. If restart fails, on-call redeploys from latest green image.
3. Customers notified via in-app banner; non-critical jobs queue.
4. Postmortem within 5 business days.

Total RTO target: 4 hours.

### 4.3 Database corruption

1. Stop writes (web monolith returns 503).
2. Restore latest snapshot to new RDS instance.
3. Replay WAL from S3 to point-in-time.
4. Cutover via Route 53 + connection string update.
5. Validate data integrity via `scripts/check_all.py` (15/15 must pass).

Total RTO target: 1 hour; RPO 5 minutes (last WAL replay).

---

## §5. Disaster recovery testing

| Test type | Frequency | Scope | Owner | Last run | Next run |
|---|---|---|---|---|---|
| Tabletop | Quarterly | All SEV-1 scenarios | Security WG | 2026-04-15 | 2026-10-15 |
| Failover drill (us-west-2 promotion) | Semi-annual | RDS + ECS | Engineering | 2026-05-20 | 2026-11-20 |
| Restore from snapshot | Monthly | Random snapshot restored to scratch account | Engineering | 2026-06-30 | 2026-07-31 |
| Chaos engineering | Monthly | `scripts/chaos/` injects faults in staging | Engineering | Continuous | Continuous |

All test results are filed at `evidence-pack-template/A1.3/`.

---

## §6. Communication during a disaster

- **Internal:** Slack #sec-incidents (always-on). Updates every 30 minutes during SEV-1.
- **Customers:** Status page (status.novel-fusion.app) updated within 15 minutes of
  declaration. Email to all affected customers within 4 hours.
- **Regulators / auditors:** Notified within 72 hours if customer data is at risk.
- **Press:** Founder handles external press; no employee speaks without approval.

---

## §7. Plan maintenance

This plan is reviewed semi-annually. Major version history is at the bottom of this file.

After every SEV-1 incident the plan is updated within 10 business days.

---

## §8. Plan location

This plan lives at `novel-fusion/ops/soc2/gap-closure/bcp.md` and is mirrored in the
Security WG's Confluence space. The authoritative copy is the GitHub one.

---

## Version history

| Version | Date | Author | Notes |
|---|---|---|---|
| 1.0 | 2026-07-05 | Security WG + Engineering | Initial SOC2 Type 1 readiness package |