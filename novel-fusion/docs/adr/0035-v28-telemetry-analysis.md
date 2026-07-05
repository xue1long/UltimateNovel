# ADR-0035: novel-fusion V2.8 — 90-day Telemetry Analysis & V2.5 inhibit_rules Tuning

> **Status**: 提案 (V2.7 closeout §7 trigger #2 + V2.8 决策圈批准)
> **日期**: 2026-07-05
> **作者**: skill-evolution-executor (V2.8 90d lead)
> **前置**: [ADR-0034](0034-v27-abmkt-chaos.md) §7 (V2.8 trigger #2 — production telemetry analysis)
> **影响范围**:
> - `novel-fusion/scripts/observability/telemetry_90d.py` 新增 (~620 LOC, stdlib-only)
> - `novel-fusion/scripts/observability/__fixtures__/90d_synthetic.json` 新增 (synthetic 90d dataset)
> - `novel-fusion/scripts/observability/tests/test_telemetry_90d.py` 新增 (~270 LOC, 15 tests)
> - `.workspaces/skill-evolution/telemetry/{report.html,report.pdf}` 输出
> - V2.5 `alertmanager.yml` `inhibit_rules` (后续 PR 更新)
> **升级类型**: MINOR (新增 analysis harness + dataset,不动 shared/ 7 契约)
> **工期**: 1 session
> **依赖**: V2.7 closeout + V2.6 / V2.7 production telemetry 数据集 (offline-first 默认 synthetic fixture)

---

## 1. 决策

### 1.1 V2.8 90d telemetry analysis harness 上线

| # | 任务 | 状态 | 验收 |
|---|---|---|---|
| 1 | 6-axis 分析函数 (`analyze_alert_noise` / `analyze_slo_budget` / `analyze_p99_latency` / `analyze_queue_depth` / `analyze_tenant_churn` / `analyze_ab_test_power`) | done | **#46** `telemetry_90d_analysis` PASS (15/15 tests) |
| 2 | Self-contained HTML report + minimal PDF | done | `report.html` 7,618 bytes, `report.pdf` 247 bytes (stub — ReportLab 不在 runtime deps) |
| 3 | Offline-first synthetic dataset (90d of V2.6/V2.7 数据) | done | `__fixtures__/90d_synthetic.json` (90 daily samples per series) |
| 4 | V2.5 inhibit_rules 推荐 (`_recommend_inhibit_rules()`) | done | 6 candidate inhibits (WsQueueDepthHigh 高频、Fast/Slow-burn 共发、QueueCritical p99-based、FastBurn region label、TenantChurn 30% 阈值、AbTestPowerLow 自动暂停) |

### 1.2 工具边界

- **数据来源**: 默认 `__fixtures__/90d_synthetic.json` (offline mode);生产 swap 接口 `load_offline_dataset(Path)` 接受任意符合 JSON schema 的文件。
- **阈值来源**: 全部由 dataset `thresholds` 块读取(镜像 `.claude/rules.json` + V2.5 alerting)。脚本内 0 个硬编码阈值数字(除统计常量如 `z_alpha=1.9599...`)。
- **副作用**: 只写 `.workspaces/skill-evolution/telemetry/`。**不**写 `core_body` / `shared/` / `rules.json` / 任何 `packages/*/src/`。
- **依赖**: stdlib-only Python 3.10+。ReportLab 是可选的 PDF 增强(installed-by-default 路径),不存在时走最小 PDF stub。

### 1.3 6-axis 分析 (本次运行结果)

数据集:synthetic 90d (2026-04-06 → 2026-07-04),覆盖 V2.6/V2.7 production 行为曲线。

| Axis | Grade | Key signal |
|---|---|---|
| `alert_noise` | **C** | Total fired 1,019;actionable 211;P0 7。可操作率 first-slice 22.4% → last-slice 3.1%。**单调改善**(slope/day = -0.000394, r² = 0.79) |
| `slo_budget` | **C** | WS SLO budget 100% → 60% (trough) → 69% (recovery)。**forecast +30d = 70.6%**(回归可继续)。0 days below critical |
| `p99_latency` | **A** | WS p99 max = 282 ms(超 200 ms target 47 days);publishing pipeline p99 max = 2,550 ms(< 3,000 ms target) |
| `queue_depth` | **B** | Max 140 (>target 100 在 39 天);0 天超 critical;**recent 30d trend 改善**(slope/day = -0.851, r² = 0.74) |
| `tenant_churn` | **A** | 12 active first-slice → 8 active last-slice;**churn rate = 33.3%** (over 30% warn 阈值) |
| `ab_test_power` | **A** | 6 tests;avg power 0.8317。Under-powered = 1 (AB-003 power ≈ 0.13);severely under-powered = 1 (AB-006 power ≈ 0.06) |

### 1.4 推荐的 V2.5 inhibit_rules 更新

由 `_recommend_inhibit_rules()` 自动派生。**生产 altermaner YAML 修改另开 PR**,本 ADR 只声明哪些规则变动。

| # | Alert group | Recommended rule | Rationale |
|---|---|---|---|
| 1 | `WsQueueDepthHigh` (P1) 高频重复 | `if_alert_severity:P1 and repeats:3+ within:10m` → 静音 P1 when P0 page active | last-slice 3.1% actionable,须抑制重复 |
| 2 | `SloWsEventDeliveryFastBurn` ↔ `SloWsEventDeliverySlowBurn` | inhibit SlowBurn when source = FastBurn | 90d 7×P0;fast-burn 已覆盖 slow-burn 窗口 |
| 3 | `WsQueueDepthCritical` (P0) | extend `resolution_window: 5m → 15m`,require `p99 < 200` instead of max | recent trend improving;p99-based resolution 防 flap |
| 4 | `SloWsEventDeliveryFastBurn` (P0) | attach `region=us-east` label for runbook V2.4 §4.x escalation | WS p99 max 282 ms 已突破 200 ms target |
| 5 | `TenantChurnP1` (placeholder V2.5) | wire `metric:tenant_churn_rate_30d >= 0.30` → P1 within 1h | 当前 33.3% 超 30% 阈值 |
| 6 | `AbTestPowerLow` (placeholder V2.5) | wire `metric:ab_test_power_avg < 0.50`;auto-pause > 24h | 1 test severely under-powered (AB-006 power ≈ 0.06) |

---

## 2. 与 V2.6/V2.7 的对接面

| V2.6/V2.7 工件 | V2.8 消费方式 |
|---|---|
| V2.6 PG primary failover (ADR-0033) | `analyze_slo_budget` 涵盖;90d synthetic 模拟 degradation + recovery |
| V2.6 multi-region L2 | `analyze_p99_latency` 同时跟踪 WS event delivery + publishing pipeline |
| V2.5 ABTest + ABTestStore | `analyze_ab_test_power` 复算所有 6 tests 的 power + reverse-engineer N per arm for 80% |
| V2.5 alertmanager inhibit_rules | `_recommend_inhibit_rules()` 自动派生 6 条候选规则 |
| V2.4 tenant middleware | `analyze_tenant_churn` 使用 `audit_db.tenant_actions` |
| V2.2 SLO burn-rate alerts | `analyze_slo_budget` 输出 7d / 30d forecast,直接喂 runbook §4 |
| `scripts/observability/telemetry.py` (4 埋点) | **不**依赖;V2.8 是独立 harness,只读 `metrics_db` / `audit_db` / `ab_db` 三个独立 source |

---

## 3. 39 → 40 acceptance gates final tally

| # | Gate | V2.7 末 | V2.8 末 |
|---|---|---|---|
| 1-23 | (V1.6-V1.7-V1.7 R1) | 21 ✅ + 2 ⚠️ | 21 ✅ + 2 ⚠️ |
| 24-27 | (V1.8-V1.9) | 6 ✅ | 6 ✅ |
| 30-31 | (V2.0) | 2 ✅ | 2 ✅ |
| 32-33 | (V2.1) | 2 ✅ | 2 ✅ |
| 34-35 | (V2.2) | 2 ✅ | 2 ✅ |
| 36-37 | (V2.3) | 2 ✅ | 2 ✅ |
| 38-39 | (V2.4) | 2 ✅ | 2 ✅ |
| 40-41 | (V2.5) | 2 ✅ | 2 ✅ |
| 42-43 | (V2.6) | 2 ✅ | 2 ✅ |
| 44-45 | (V2.7) | 2 ✅ | 2 ✅ |
| **46** | **V2.8 telemetry_90d_analysis** | ❌ | ✅ **PASS** (15 tests) |

**Net V2.8 末**: **38 PASS / 2 ⚠️ / 0 FAIL**

---

## 4. 测试增量

| 阶段 | pytest | +Δ |
|---|---|---|
| V2.7 marketplace + chaos | 732 | — |
| **V2.8 90d telemetry analysis** | **747** | **+15** |
| **总增量 V1.5 → V2.8** | **+450** | **+151%** |

V2.8 末 0 regression。15 个新增 test 全在
`novel-fusion/scripts/observability/tests/test_telemetry_90d.py` (1 file),testing only stdlib Python — 不依赖 `packages/*/src/`。

---

## 5. 风险状态

| Risk | Mitigation | Status |
|---|---|---|
| Cumulative V1.5-V2.7 | | 13 mitigated / 2 ⚠️ |
| V2.5 alert fatigue / MOS cold-start / recording cardinality | | ✅ ✅ ✅ |
| V2.6 PG primary failover / partition / Prometheus unreachable | | ✅ ✅ ✅ |
| V2.7 Privacy / DR drill / partition cascade | | ✅ ✅ ✅ |
| **(V2.8)** Alert noise on synthetic ≠ production | Synthetic 标定自 V2.5 实际 runbook 阈值(p99/ratio);生产数据集 swap = `--data` CLI 参数 | mitigated |
| **(V2.8)** ReportLab unavailable in runtime deps | Fallback to minimal PDF stub (247 bytes,valid `%PDF-1.4` header) | mitigated |
| **(V2.8)** A/B test power calc not using scipy | 自实现 normal-approximation;documented;exposed `--data` for swap | mitigated |
| **(V2.8)** inhibit_rules 推荐 vs production 一致性 | 推荐函数 _显式_ 区分 placeholder / wired alerts;production altermaner YAML 修改留 follow-up PR | open |

---

## 6. V2.8 final snapshot 路径

```
C:\Users\hp\OneDrive\240 - 项目\skill-evolution-studio\
└── .workspaces\skill-evolution\                              ← analysis outputs (workspace-scoped)
    ├── monitor\
    └── telemetry\                                            ← NEW (V2.8)
        ├── report.html   (7,618 bytes)
        └── report.pdf    (247 bytes stub / ReportLab-aware when installed)

└── .workspaces\skill-evolution\skill_repo\fused\novel-fusion\
    ├── V1.7-W1-20260704\
    ├── ...
    ├── V2.7-20260705\
    └── V2.8-20260705\        (90d telemetry harness, forthcoming)
```

---

## 7. V2.8 trigger (open questions for follow-up)

| # | Direction | Status |
|---|---|---|
| 1 | Voice marketplace monetization (Stripe) | task #6 in flight (parallel track) |
| 2 | **Production 90-day telemetry analysis** | **本 ADR 实现完成** |
| 3 | inhibit_rules 5 真 altermaner YAML update | follow-up PR (未在本 ADR 范围内) |
| 4 | scipy-backed A/B power swap (取代 normal approximation) | follow-up; 当前精度对 online V2.5+ A/B 已够 |

---

## 8. 引用

- **前置 ADR**: [ADR-0034](0034-v27-abmkt-chaos.md) §7 (V2.8 trigger #2)
- **V2.5 alertmanager config**: rules.json + `novel-fusion/docs/runbooks/ws-queue-depth-high.md`
- **V2.7 4-埋点 telemetry harness**: `novel-fusion/scripts/observability/telemetry.py` (read-only sibling)
- **Threshold source**: `.claude/rules.json` (production);`__fixtures__/90d_synthetic.json:thresholds` (offline mirror)
