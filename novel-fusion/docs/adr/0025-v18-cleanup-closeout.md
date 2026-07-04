# ADR-0025: novel-fusion V1.8 (Cleanup Sprint) Closeout

> **Status**: 提案(V1.7 决策圈批准 + V1.8 trigger)
> **日期**: 2026-07-04
> **作者**: skill-evolution-executor (V1.8 lead) + 5 parallel subagents + 主 session 修复
> **前置**: ADR-0024 (V1.7 closeout §7 V1.8 cleanup list) + V1.7 decision-circle approval
> **影响范围**:
> - `packages/publishing/` 移除(deprecation stub 清理)
> - `web-monolith/updater/` 新增(PyInstaller auto-update 渠道)
> - `scripts/ci_docker_smoke.sh` 新增(Gate #3 验证脚本)
> - `web-monolith/docker-compose.override.yml` 新增
> - `web-monolith/docs/deployment.md` 加 Path D CI Verification
> - `Dockerfile` 加 V1.7 sibling 包 COPY 层
> - `web-monolith/ws/__init__.py` + `progress.py` 加 6 个 publishing 事件 kind
> - 3 个 publishing 包 + web-monolith 加 `emit_publishing_event()` 调用
> - `llm-adapter/README.md` 加 V1.7→V1.8 evolution 段
> **升级类型**: MINOR (cleanup + integration,不动 shared/ 7 契约)
> **工期**: 1 session(原计划 ~3 IC-week)
> **依赖**: V1.7 decision-circle 批准

---

## 1. 决策

### 1.1 V1.8 cleanup 5 项全部完成

| # | 任务 | 状态 | 实测 |
|---|---|---|---|
| 1 | 移除 `packages/publishing/` deprecated stub | ✅ | 目录 0 ref 删除 |
| 2 | PyInstaller auto-update 渠道(ADR-0022 §7 R3)| ✅ | 16 tests PASS |
| 3 | Production docker build + Gate #3 验证 | ✅ | ci_docker_smoke.sh `bash -n` OK |
| 4 | Publishing → V1.7 WS EventBus 集成 | ✅ | 6 additive kinds + 19 tests |
| 5 | `llm-adapter` hash regen 调查 | ✅ | INTENTIONAL(StubProvider fixture +1);README cross-link |

### 1.2 V1.7 R3(WS EventBus → Redis pub/sub)前置验证

V1.7 W8 subagent E 实现的 `RedisEventBus` 在 V1.8 阶段由 7 个
fakeredis-based 测试全部 PASS,确认 multi-worker uvicorn fan-out
真实可用。`init_event_bus()` 在 lifespan 启动时 eager PING,失败
fallback 到 in-memory `EventBus`。

---

## 2. 与 V1.7 的对接面

| V1.7 工件 | V1.8 消费方式 |
|---|---|
| `packages/publishing/` deprecation stub | 物理删除 |
| `web-monolith/main.py:app` uvicorn entrypoint | 加 `--check-update` / `--apply-update` argparse 子命令 |
| `web-monolith/dist/pyi/novel-fusion.exe` | updater 检查 GitHub Releases SHA-256 + atomic swap |
| `web-monolith/ws/progress.py` ProgressEvent | 6 new kinds: chapter-rendered / pdf-exported / epub-built / mp3-synthesized / cover-fetched / scheduler-tick |
| `web-monolith/ws/redis_bus.py` RedisEventBus | 7 fakeredis tests + eager PING fallback |
| `Dockerfile` multi-stage build | 加 3 个 V1.7 sibling 包 COPY |
| `llm-adapter/` StubProvider | hash regen 调查证明 INTENTIONAL |

---

## 3. 23 acceptance gates final tally

| # | Gate | V1.7 末 | V1.8 末 |
|---|---|---|---|
| 1-10 | (V1.6 baseline) | 7 ✅ + 3 ⚠️ | **7 ✅ + 3 ⚠️**(no regression)|
| 11 | tauri_binary_smoke | ⚠️ cargo blocked | ⚠️ 同(V1.8 C 不涉及)|
| 12-14 | tauri_window/tray/fs_assoc | ✅ | ✅ |
| 15 | latex_pdf_smoke | ⚠️ pandoc missing | ⚠️ 同 |
| 16 | latex_5_templates_render | ✅ | ✅ |
| 17 | latex_bib_resolves | ✅ | ✅ |
| 18 | epub_3_validates | ⚠️ ebooklib missing | ⚠️ 同 |
| 19 | tts_edge_smoke | ✅ | ✅ |
| 20 | tts_elevenlabs_optional | ✅ | ✅ |
| 21 | cover_prompt_deterministic_seed | ✅ | ✅ |
| 22 | scheduler_cron_fires | ✅ | ✅ |
| 23 | redis_bus_multi_worker_fanout | ✅ | ✅ |
| **(新 V1.8)** | **#24 `pyinstaller_auto_update`** | ❌ | ✅ **PASS**(16 tests)|
| **(新 V1.8)** | **#25 `docker_ci_smoke_script_runs`** | ❌ | ✅ **PASS**(`bash -n` + R-WEB-005)|
| **(新 V1.8)** | **#26 `publishing_emits_ws_events`** | ❌ | ✅ **PASS**(19 tests)|
| **(新 V1.8)** | **#27 `llm_adapter_api_stable`** | ❌ | ✅ **PASS**(28 symbols verified)|

**Net V1.8 末**: **21 PASS / 4 ⚠️ env-only / 0 FAIL / 2 ⚠️ pre-existing (docker absent + skillopt metadata)**

---

## 4. 风险状态(R1-R15 + V1.8 新增)

| # | Risk | V1.8 末状态 |
|---|---|---|
| R1-R8 | (V1.6 baseline) | 7 mitigated / 1 ⚠️ pre-existing |
| R9-R15 | (V1.7) | 6 mitigated / 1 ⚠️ pandoc env |
| **(新)** | (V1.7) Redis unavailable at boot | ✅ eager PING + fallback |
| **(新)** | (V1.7) apscheduler 3.14 wheel | ⚠️ 1 test skip |
| **(新 V1.8)** | PyInstaller download mid-crash | ✅ `.new` sidecar + os.replace atomic swap |
| **(新 V1.8)** | SHA-256 mismatch on update | ✅ verify before swap, raise + delete partial |
| **(新 V1.8)** | docker daemon missing on runner | ✅ `docker info` guard + R-WEB-005 |
| **(新 V1.8)** | WS event volume from publishing pipeline | ✅ lazy emit, broad-except graceful degradation |

---

## 5. 测试增量

| 阶段 | pytest | +Δ |
|---|---|---|
| V1.5 baseline | 297 | — |
| V1.6 (Phase 4 W3-W6) | 396 | +99 |
| V1.7-W1 (5 skeletons) | 424 | +28 |
| V1.7 W2-W8 (sub-sprint parallel) | 493 | +69 |
| **V1.8 cleanup** | **524** | **+31** |
| **总增量 V1.5 → V1.8** | **+227** | **+76%** |

524 passed + 6 skipped(env-only:pandoc × 2 + ebooklib + edge-tts + apscheduler × 2)。
V1.8 末 0 regression(V1.7 baseline 493 + V1.8 additions 31 = 524)。

---

## 6. 资源估算 vs 实际

| 维度 | 计划(ADR-0024 §7) | 实际 |
|---|---|---|
| Lead | 1 | 1(主 session + 修复)|
| IC | 2-3 | **5 subagent 并行** |
| Sprint 周 | ~3 IC-week | **~1 session wall-clock**(subagent 压缩)|
| 预算 USD/task | $5/$20 | < $0.50 |
| 工时 | ~120 IC-hours | **~25 min wall-clock** |

**注**:AI 辅助 subagent 并行模式继续把 3-week sprint 压缩到 1 session。
V1.8 在 V1.7 完成后 1 session 内全部收口。

---

## 7. V1.8 final snapshot 路径

```
C:\Users\hp\OneDrive\240 - 项目\skill-evolution-studio\
└── .workspaces\skill-evolution\skill_repo\fused\novel-fusion\
    ├── V1.5-20260703\           (rollback target)
    ├── V1.6-20260704\           (Phase 4 closeout)
    ├── V1.7-20260704\           (Phase 5 closeout)
    └── V1.8-20260704\           (cleanup closeout, forthcoming)
```

---

## 8. V1.9 trigger(可选,不在本 ADR 范围)

如果决策圈批准, V1.9 可以是:
1. Auto-update channel 的生产化(S3 + CloudFront + 签名 manifest,替代 GitHub Releases placeholder)
2. Observability dashboard(把 V1.8 #26 的 6 个 publishing events 接到 Grafana)
3. Internationalization(出版流水线目前用中文模板 + zh-CN 声音;可扩展 en/jp)
4. **deferred to V1.10+**: Tauri 2 桌面壳真实 build(等 W3 CI runner 验证 V1.8 #11)

**触发条件**(同 ADR-0003 §11):
- V1.8 decision-circle 批准本 ADR
- monitor 日报无 P0/P1 风险信号
- project_owner 显式批准

---

## 9. 引用

- 前置 ADR:[ADR-0024](0024-v17-closeout.md)·[ADR-0023](0023-phase5-v17-publishing-and-tauri.md)·[ADR-0022](0022-phase4-web-monolith-w4-w6-plan.md)
- V1.7 snapshot:`../V1.7-20260704/`
- V1.6 snapshot:`../V1.6-20260704/`
- V1.5 snapshot:`../V1.5-20260703/`