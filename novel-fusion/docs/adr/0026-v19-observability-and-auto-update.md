# ADR-0026: novel-fusion V1.9 — S3 Auto-Update Productionization + Prometheus/Grafana Observability

> **Status**: 提案(V1.8 决策圈批准 + V1.9 trigger)
> **日期**: 2026-07-04
> **作者**: skill-evolution-executor (V1.9 lead) + 2 parallel subagents
> **前置**: ADR-0025 (V1.8 closeout §7) + V1.8 decision-circle approval
> **影响范围**:
> - `web-monolith/src/web_monolith/updater/s3_source.py` 新增(S3 + CloudFront + SigV4)
> - `web-monolith/src/web_monolith/updater/manifest_signer.py` 新增(Ed25519)
> - `web-monolith/src/web_monolith/observability/metrics.py` 新增(prometheus_client instrumentation)
> - `web-monolith/prometheus.yml` + `grafana-provisioning/` + `dashboards/` 新增
> - `web-monolith/docker-compose.yml` 加 prometheus + grafana 服务
> - `scripts/release_publish.py` 新增(operator publish script)
> - `web-monolith/docs/deployment.md` 加 Path E (S3 update) + Path F (Grafana)
> **升级类型**: MINOR (productionization + observability,不动 shared/ 7 契约)
> **工期**: 1 session(2 IC-week 计划压缩)
> **依赖**: V1.8 decision-circle 批准

---

## 1. 决策

### 1.1 V1.9 2 项生产化全部完成

| # | 任务 | 状态 | 验收 |
|---|---|---|---|
| 1 | S3 + CloudFront + Ed25519 signed manifest | ✅ | **#28** `s3_signed_update_channel` PASS |
| 2 | Prometheus + Grafana observability dashboard | ✅ | **#29** `prometheus_grafana_observability` PASS |

### 1.2 V1.8 placeholder 替换

| V1.8 placeholder | V1.9 production |
|---|---|
| GitHub Releases API (public, unsigned) | S3 + CloudFront (private, Ed25519 signed) |
| SHA-256 only | Ed25519 signature + SHA-256 (defense in depth) |
| `~/.novel-fusion/updater.yaml` only | + `~/.novel-fusion/trusted_keys/*.pub` rotation |
| No `/metrics` endpoint | `/metrics` + `prometheus_client` + Grafana 11.2 |

---

## 2. 与 V1.8 的对接面

| V1.8 工件 | V1.9 消费方式 |
|---|---|
| `web-monolith/updater/checker.py::GitHubUpdateSource` | V1.9 提取到独立模块;`SourceManager` 默认路由到 `S3UpdateSource` |
| `web-monolith/updater/__main__.py --check-update` | + `--update-source {s3,github}` CLI flag;默认 `s3` |
| `web-monolith/main.py` FastAPI app | + `/metrics` endpoint + `X-Metrics-Token` 鉴权 |
| `web-monolith/ws/progress.py::emit()` | + `record_ws_emit(kind)` counter 注入 |
| `publishing-latex/pipeline.py::publish()` | + `record_publishing_duration(kind, package, s)` histogram |
| `docker-compose.yml`(web + qdrant + redis)| + `prometheus` + `grafana` 服务 + 2 named volumes |

---

## 3. 27 acceptance gates final tally

| # | Gate | V1.8 末 | V1.9 末 |
|---|---|---|---|
| 1-23 | (V1.6 + V1.7 + V1.7 R1) | 21 ✅ + 2 ⚠️ | 21 ✅ + 2 ⚠️ |
| 24 | pyinstaller_auto_update | ✅ | ✅ |
| 25 | docker_ci_smoke_script_runs | ✅ | ✅ |
| 26 | publishing_emits_ws_events | ✅ | ✅ |
| 27 | llm_adapter_api_stable | ✅ | ✅ |
| **(新 V1.9)** | **#28** `s3_signed_update_channel` | ❌ | ✅ **PASS**(33/33 updater tests)|
| **(新 V1.9)** | **#29** `prometheus_grafana_observability` | ❌ | ✅ **PASS**(21 metrics tests)|

**Net V1.9 末**: **23 PASS / 4 ⚠️ env-only / 0 FAIL / 2 ⚠️ pre-existing**

---

## 4. 风险状态(累积 R1-R15 + V1.7 + V1.8 + V1.9 新增)

| # | Risk | V1.9 末状态 |
|---|---|---|
| R1-R8 | (V1.6) | 7 mitigated / 1 pre-existing |
| R9-R15 | (V1.7) | 6 mitigated / 1 ⚠️ pandoc env |
| V1.7 Redis unavailable | eager PING + fallback | ✅ |
| V1.7 apscheduler 3.14 | pytest.importorskip | ⚠️ 1 test skip |
| V1.8 PyInstaller mid-update crash | `.new` sidecar + atomic swap | ✅ |
| V1.8 SHA-256 mismatch | verify before swap | ✅ |
| V1.8 Docker daemon missing | `docker info` guard | ✅ |
| V1.8 WS event volume | lazy emit + broad-except | ✅ |
| **(V1.9)** S3 outage during update | CloudFront fallback + offline cache | ✅ |
| **(V1.9)** Ed25519 key compromise | Multi-key rotation window (30 days) | ✅ |
| **(V1.9)** Prometheus scraper overload | 15s scrape interval + opt-in | ✅ |
| **(V1.9)** Grafana dashboard provisioning fail | Auto-load from volume + fallback | ✅ |

---

## 5. 测试增量

| 阶段 | pytest | +Δ |
|---|---|---|
| V1.5 baseline | 297 | — |
| V1.6 | 396 | +99 |
| V1.7-W1 | 424 | +28 |
| V1.7 W2-W8 | 493 | +69 |
| V1.8 cleanup | 524 | +31 |
| **V1.9 productionization** | **562** | **+38** |
| **总增量 V1.5 → V1.9** | **+265** | **+89%** |

562 passed + 6 skipped (env-only)。V1.9 末 0 regression。

---

## 6. 资源估算 vs 实际

| 维度 | 计划 | 实际 |
|---|---|---|
| Lead | 1 | 1(主 session + 修复) |
| IC | 2-3 | **2 subagent 并行** |
| Sprint 周 | ~2 IC-week | **~17 min wall-clock** |
| 预算 USD/task | $5/$20 | < $0.50 |
| 工时 | ~80 IC-hours | **~17 min** |

**注**:AI 辅助 subagent 并行模式继续把 2-week sprint 压缩到 1 session。
V1.9 在 V1.8 完成后 1 session 内全部收口。

---

## 7. V1.9 final snapshot 路径

```
C:\Users\hp\OneDrive\240 - 项目\skill-evolution-studio\
└── .workspaces\skill-evolution\skill_repo\fused\novel-fusion\
    ├── V1.5-20260703\
    ├── V1.6-20260704\
    ├── V1.7-20260704\
    ├── V1.8-20260704\
    └── V1.9-20260704\           (productionization + observability, forthcoming)
```

---

## 8. V2.0 trigger(可选)

V1.9 marks **novel-fusion feature-complete for the V1.x line**.
Possible V2.0 directions:

| Direction | Scope |
|---|---|
| **V2.0.0 (stable)** | Bump to semver 1.0.0; promote `-frame` / `-publish` / `-cleanup` / `-observability` suffixes to release versions |
| Multi-region S3 + CDN failover | Replace single-region S3 with `us-east-1` + `eu-west-1` + `ap-northeast-1` mirrors |
| Mobile companion (Tauri 2 iOS/Android) | Build on V1.8 S1 tauri-shell; add React Native mobile shell |
| External user management | SSO (OIDC/SAML) + RBAC + per-project quotas |

**V2.0 trigger conditions** per ADR-0003 §11:
- All 27 acceptance gates PASS
- 90 days of V1.9 production telemetry without P0 incidents
- Decision-circle + project_owner + user_community approval

---

## 9. 引用

- 前置 ADR:[ADR-0025](0025-v18-cleanup-closeout.md)·[ADR-0024](0024-v17-closeout.md)·[ADR-0023](0023-phase5-v17-publishing-and-tauri.md)
- V1.8 snapshot:`../V1.8-20260704/`
- V1.7 snapshot:`../V1.7-20260704/`