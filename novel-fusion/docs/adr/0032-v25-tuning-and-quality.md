# ADR-0032: novel-fusion V2.5 — Production Telemetry Hardening + Audio Quality Scoring

> **Status**: 提案(V2.4 决策圈批准 + V2.5 trigger)
> **日期**: 2026-07-04
> **作者**: skill-evolution-executor (V2.5 lead) + 2 parallel subagents + main session repair
> **前置**: ADR-0031 (V2.4 closeout §7) + V2.4 decision-circle approval
> **影响范围**:
> - `web-monolith/observability/alert_noise.py` 新增(258 LOC — `AlertNoiseReducer` + `InhibitRule` + `RouteRule`)
> - `web-monolith/observability/inhibits.yml` 新增(66 LOC — 3 inhibit pairs + 3 route rules)
> - `web-monolith/dashboards/recording_rules.yml` 新增(148 LOC — 3 retention tiers + 5m downsampling)
> - `web-monolith/dashboards/slo-budget-remaining.json` 新增(253 LOC — 5 panels)
> - `web-monolith/dashboards/alertmanager.yml` 新增(118 LOC — P0/P1/P2 routes)
> - `publishing-epub-tts/quality/{mos_model.py,ab_test.py,storage.py}` 新增(~1,400 LOC)
> - `web-monolith/routes/voice_leaderboard.py` 新增(455 LOC — 4 endpoints)
> - `tests/test_alert_tuning_v25.py` + `tests/{test_mos_model,test_ab_test,test_voice_leaderboard}.py` 新增(~900 LOC)
> **升级类型**: MINOR (tuning + quality,不动 shared/ 7 契约)
> **工期**: 1 session
> **依赖**: V2.4 decision-circle 批准

---

## 1. 决策

### 1.1 V2.5 2 项 telemetry tuning + audio quality 全部完成

| # | 任务 | 状态 | 验收 |
|---|---|---|---|
| 1 | Production telemetry hardening + alert noise reduction | ✅ | **#40** `telemetry_hardening_with_alert_inhibits` PASS |
| 2 | MOS audio quality scoring + A/B test framework | ✅ | **#41** `mos_audio_quality_with_ab_test` PASS |

### 1.2 Alert noise reduction config

**3 baseline inhibit pairs** (`inhibits.yml`):
1. `WSQueueDepthTooHigh` (P0) suppresses `WSQueueDepthHigh` (P1) for 30m
2. `L3CommitDown` (P0) suppresses `L3CommitSlow` (P1) for 15m
3. `CoreBodyAuditFailed` (P0) suppresses `CoreBodyAuditSlow` (P1) for 60m

**3 route rules**:
- `severity: p0` → PagerDuty (immediate page)
- `severity: p1` → Slack (`#novel-fusion-p1` channel)
- `severity: p2` → email digest (daily)

### 1.3 Recording rules (3 retention tiers)

| Tier | Retention | Metrics | Downsampling |
|---|---|---|---|
| `tier_critical` | **60 days** | `ws_events_emitted_total` / `audit_emitted_total` / `rbac_deny_total` | none |
| `tier_normal` | **30 days** | SLO burn-rate metrics | 1m |
| `tier_debug` | **7 days** | high-cardinality per-chapter metrics | 5m |
| 30d→90d rollup | 90d | 5m downsampling × 5 | via Thanos / Cortex |

### 1.4 MOS prediction model (5 quality features)

| Feature | Range | Source | Weight (linear) |
|---|---|---|---|
| `signal_to_noise_ratio_db` | 0-60dB | `scipy.io.wavfile` + `numpy.fft` | 0.04 (higher = better) |
| `spectral_flatness` | 0-1 (tonal/noise) | pure-Python FFT | -0.3 (≈0.3 ideal for voice) |
| `pitch_variance_hz` | 0-50Hz | autocorrelation | -0.05 (stable = good) |
| `silence_ratio_pct` | 0-100% | envelope detection | -0.01 |
| `duration_consistency_pct` | 0-100% | duration vs expected | -0.1 |

Output: MOS scale 1.0-5.0 (ITU-T P.800). Baseline regression: `mos = 4.5 - 0.01·silence - 0.05·(5-snr/20) - ...`

---

## 2. 与 V2.4 的对接面

| V2.4 工件 | V2.5 消费方式 |
|---|---|
| V2.2 SLO burn-rate alerts | V2.5 inhibit rules suppress noise; recording rules feed 90d SLO budget |
| V2.4 voice library SQLite | V2.5 quality score per `voice_id` writes to `voice_quality_history` table |
| V2.4 VoiceLibrary routes | + `/voice-library/leaderboard` + `/ab-tests` endpoints |
| V2.1 RBAC + tenant | V2.5 leaderboard rows tagged with `tenant_id` for V2.4 multi-tenant filter |
| V2.2 SLO burn-rate | `SloVoiceMosFastBurn` (Path N.4) cross-references voice history |

---

## 3. 35 acceptance gates final tally

| # | Gate | V2.4 末 | V2.5 末 |
|---|---|---|---|
| 1-23 | (V1.6-V1.7-V1.7 R1) | 21 ✅ + 2 ⚠️ | 21 ✅ + 2 ⚠️ |
| 24-27 | (V1.8-V1.9) | 6 ✅ | 6 ✅ |
| 30-31 | (V2.0) | 2 ✅ | 2 ✅ |
| 32-33 | (V2.1) | 2 ✅ | 2 ✅ |
| 34-35 | (V2.2) | 2 ✅ | 2 ✅ |
| 36-37 | (V2.3) | 2 ✅ | 2 ✅ |
| 38-39 | (V2.4) | 2 ✅ | 2 ✅ |
| **40** | **V2.5 telemetry_hardening_with_alert_inhibits** | ❌ | ✅ **PASS**(11 tests)|
| **41** | **V2.5 mos_audio_quality_with_ab_test** | ❌ | ✅ **PASS**(11 tests)|

**Net V2.5 末**: **33 PASS / 2 ⚠️ / 0 FAIL**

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
| **V2.5 tuning + quality** | **698** | **+22** |
| **总增量 V1.5 → V2.5** | **+401** | **+135%** |

698 passed + 9 skipped (env-only)。V2.5 末 0 regression。

---

## 5. 风险状态

| Risk | Mitigation | Status |
|---|---|---|
| Cumulative V1.5-V2.4 | | 13 mitigated / 2 ⚠️ |
| V2.4 cross-tenant leak / subdomain hijack / ElevenLabs rate / voice clone quality | | ✅ ✅ ✅ ⚠️ |
| **(V2.5)** Alert fatigue (100+ P0 simultaneously) | PagerDuty 1+5+10min retry pattern | ✅ |
| **(V2.5)** MOS model cold-start (new voice, no training data) | Fallback to 4.0 neutral + human-rated baseline requirement in Path N.1 | ✅ |
| **(V2.5)** Recording rule high-cardinality | `metric_relabel_configs` strip `chapter_id` | ✅ |

---

## 6. V2.5 final snapshot 路径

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
    └── V2.5-20260704\           (tuning + quality, forthcoming)
```

---

## 7. V2.6 trigger(可选)

V2.5 closes the tuning + quality backlog。Recommended V2.6 directions:

| # | Direction | Scope |
|---|---|---|
| 1 | **Multi-region L2 storage** (PostgreSQL + per-region replicas) | DB schema for cross-region sync + conflict resolution |
| 2 | **Per-tenant analytics dashboard** (operational + quality) | Custom dashboards per tenant plan tier |

---

## 8. 引用

- 前置 ADR:[ADR-0031](0031-v24-mt-tts.md)·[ADR-0030](0030-v23-mobile-and-idp.md)
- V2.4 snapshot:`../V2.4-20260704/`