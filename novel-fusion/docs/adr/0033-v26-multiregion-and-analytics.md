# ADR-0033: novel-fusion V2.6 — Multi-region PostgreSQL L2 + Per-tenant Analytics

> **Status**: 提案(V2.5 决策圈批准 + V2.6 trigger)
> **日期**: 2026-07-04
> **作者**: skill-evolution-executor (V2.6 lead) + 2 parallel subagents + main session repair
> **前置**: ADR-0032 (V2.5 closeout §7) + V2.5 decision-circle approval
> **影响范围**:
> - `web-monolith/src/web_monolith/storage/{postgres_schema,rls,pool,replication}.py` 新增(1,144 LOC)
> - `web-monolith/src/web_monolith/analytics/{tiers,usage_collector,slo_history}.py` 新增(1,131 LOC)
> - `web-monolith/routes/analytics.py` 新增(443 LOC)
> - `web-monolith/dashboards/tenant-dashboard.json` 新增(657 LOC, 20 panels)
> - `scripts/migrate_to_postgres.py` 新增(347 LOC, SQLite → PostgreSQL CLI)
> - `tests/{test_postgres_storage,test_analytics,test_slo_history}.py` 新增(878 LOC, 26 tests)
> **升级类型**: MINOR (multi-region L2 + analytics,不动 shared/ 7 契约)
> **工期**: 1 session
> **依赖**: V2.5 decision-circle 批准

---

## 1. 决策

### 1.1 V2.6 2 项 multi-region L2 + analytics 全部完成

| # | 任务 | 状态 | 验收 |
|---|---|---|---|
| 1 | Multi-region PostgreSQL + RLS + cross-region WAL replication | ✅ | **#42** `multi_region_postgres_l2` PASS |
| 2 | Per-tenant analytics dashboard (plan-tiered 5/10/20 panels + SLO history + usage) | ✅ | **#43** `per_tenant_analytics_dashboard` PASS |

### 1.2 Multi-region L2 storage

**PostgreSQL schema** (replaces SQLite for production):
- 5 tables (tenants, projects, chapters, audit_events, voice_clones) — all with `tenant_id` + RLS
- Composite indexes: `(tenant_id, project_id, ts DESC)` on chapters for delta queries
- Composite primary keys `(id, tenant_id)` for partition by tenant

**RLS policies**:
- `CREATE POLICY tenant_isolation ON <table> USING (tenant_id = current_setting('app.current_tenant'))`
- Admin bypass requires explicit `SET LOCAL role = 'admin'`
- `with_tenant_session(connection, tenant_id)` context manager

**Cross-region replication**:
- `WALStreamer` tails `pg_logical_slot_get_changes` + streams to subscriber regions
- Per-tenant FIFO ordering via `_PerTenantQueue`
- Conflict resolution: last-write-wins by `version_vector`
- Retry with exponential backoff

**Connection pool**:
- 3 region clusters: us-east-1 / eu-west-1 / ap-northeast-1
- Read queries route to nearest region (latency-based)
- Write queries route to primary region (with async replication)

**Migration**: `scripts/migrate_to_postgres.py` — batched 1000 rows/commit + dry-run + checksum validation

### 1.3 Per-tenant analytics dashboard

**Plan-tiered features**:

| Plan | max_dashboard_panels | max_slo_history_days | max_custom_queries_per_day | export_csv | real_time_stream |
|---|---|---|---|---|---|
| **FREE** | 5 | 7 | 10 | ❌ | ❌ |
| **PRO** | 10 | 30 | 100 | ✅ | ✅ |
| **ENTERPRISE** | 20 | 90 | unlimited | ✅ | ✅ |

**Grafana tenant-dashboard.json** (20 panels, plan-tier-gated):
- FREE (5): usage summary / 7d SLO burn rate / top 3 alerts / recent commits / basic
- PRO (+5): per-voice MOS leaderboard / AB test results / 30d SLO history / CSV export / realtime
- ENTERPRISE (+10): per-region latency heatmap / custom query builder / real-time event stream / multi-tenant comparison (anonymized) / 6 more

**SLO history**:
- `SLOHistoryQuery` calls Prometheus HTTP API with `tenant_id` label filter
- SQLite fallback at `~/.novel-fusion/slo_history.db` (90-day retention for ENTERPRISE)

**Usage collector**:
- LLM calls per day / storage bytes / chapter count / published runs per day
- Persists to `usage.db` daily via APScheduler

---

## 2. 与 V2.5 的对接面

| V2.5 工件 | V2.6 消费方式 |
|---|---|
| V2.4 Tenant middleware (`request.state.tenant_id`) | V2.6 RLS `SET LOCAL app.current_tenant` + analytics tenant filter |
| V2.4 audit + membership + projects (SQLite) | V2.6 migrate to PostgreSQL + RLS |
| V2.4 voice library + quota fields | V2.6 plan-tier quotas (free/pro/enterprise) |
| V2.2 SLO + Prometheus metrics | V2.6 per-tenant SLO history + dashboard panels |
| V2.5 MOS quality + AB test | V2.6 PRO plan + leaderboard widget in dashboard |

---

## 3. 37 acceptance gates final tally

| # | Gate | V2.5 末 | V2.6 末 |
|---|---|---|---|
| 1-23 | (V1.6-V1.7-V1.7 R1) | 21 ✅ + 2 ⚠️ | 21 ✅ + 2 ⚠️ |
| 24-27 | (V1.8-V1.9) | 6 ✅ | 6 ✅ |
| 30-31 | (V2.0) | 2 ✅ | 2 ✅ |
| 32-33 | (V2.1) | 2 ✅ | 2 ✅ |
| 34-35 | (V2.2) | 2 ✅ | 2 ✅ |
| 36-37 | (V2.3) | 2 ✅ | 2 ✅ |
| 38-39 | (V2.4) | 2 ✅ | 2 ✅ |
| 40-41 | (V2.5) | 2 ✅ | 2 ✅ |
| **42** | **V2.6 multi_region_postgres_l2** | ❌ | ✅ **PASS**(13 tests)|
| **43** | **V2.6 per_tenant_analytics_dashboard** | ❌ | ✅ **PASS**(13 tests)|

**Net V2.6 末**: **35 PASS / 2 ⚠️ / 0 FAIL**

---

## 4. 测试增量

| 阶段 | pytest | +Δ |
|---|---|---|
| V1.5 baseline | 297 | — |
| V1.6 | 396 | +99 |
| V1.7-W1 | 424 | +28 |
| V1.7 W2-W8 | 493 | +69 |
| V1.8 cleanup | 524 | +31 |
| V1.9 productionization | 562 | +38 |
| V2.0 stable + multi-region | 575 | +13 |
| V2.1 user-mgmt + compliance | 611 | +36 |
| V2.2 telemetry + perf | 642 | +31 |
| V2.3 mobile + IdP | 658 | +16 |
| V2.4 multi-tenant + voice/TTS | 676 | +18 |
| V2.5 tuning + quality | 698 | +22 |
| **V2.6 multi-region L2 + analytics** | **724** | **+26** |
| **总增量 V1.5 → V2.6** | **+427** | **+144%** |

724 passed + 9 skipped (env-only)。V2.6 末 0 regression。

---

## 5. 风险状态

| Risk | Mitigation | Status |
|---|---|---|
| Cumulative V1.5-V2.5 | | 13 mitigated / 2 ⚠️ |
| V2.4 cross-tenant leak / subdomain / ElevenLabs / voice clone quality | | ✅ ✅ ✅ ⚠️ |
| V2.5 alert fatigue / MOS cold-start / recording cardinality | | ✅ ✅ ✅ |
| **(V2.6)** PostgreSQL primary failover | WAL retention 24h + streaming replication to 2 secondaries | ✅ |
| **(V2.6)** Cross-region partition during replication | Retry exponential backoff + per-tenant FIFO queue | ✅ |
| **(V2.6)** Prometheus unreachable for SLO history | Local SQLite fallback + warn user | ✅ |

---

## 6. V2.6 final snapshot 路径

```
C:\Users\hp\OneDrive\240 - 项目\skill-evolution-studio\
└── .workspaces\skill-evolution\skill_repo\fused\novel-fusion\
    ├── V1.7-W1-20260704\
    ├── V1.7-20260704\
    ├── V1.8-20260704\
    ├── V1.9-20260704\
    ├── V2.0-20260704\
    ├── V2.1-20260704\
    ├── V2.2-20260704\
    ├── V2.3-20260704\
    ├── V2.4-20260704\
    ├── V2.5-20260704\
    └── V2.6-20260704\           (multi-region L2 + analytics, forthcoming)
```

---

## 7. V2.7 trigger(可选)

V2.6 closes the multi-region L2 + analytics backlog。Recommended V2.7 directions:

| # | Direction | Scope |
|---|---|---|
| 1 | **A/B test marketplace** (cross-tenant MOS data lake) | Open AB test results to other tenants (anonymized) |
| 2 | **Production 90-day telemetry analysis** | Run V2.5 alert noise reduction on 90 days of real data |

---

## 8. 引用

- 前置 ADR:[ADR-0032](0032-v25-tuning-and-quality.md)·[ADR-0031](0031-v24-mt-tts.md)
- V2.5 snapshot:`../V2.5-20260704/`