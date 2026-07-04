# ADR-0022: novel-fusion Phase 4 Web-Monolith — W3 Finalization + W4-W6 Roadmap

> **Status**: 提案（待 V1.6 决策圈评审）
> **日期**: 2026-07-04
> **作者**: skill-evolution-executor（受 orchestrator 调度） + 用户协同
> **前置**: ADR-0001（8 层架构）+ ADR-0003（Phase 1-3 主计划 · ACCEPTED）+ ADR-0017 (V1.1.1 close-gap)
> **影响范围**:
> - 修复: `novel-fusion/packages/web-monolith/tests/conftest.py`（agent_pool sys.path wiring）
> - 修复: `novel-fusion/packages/web-monolith/src/web_monolith/_bundled.py`（base anchor 错位）
> - 修复: `novel-fusion/packages/web-monolith/src/web_monolith/main.py`（冗余路径前缀）
> - 修复: `novel-fusion/packages/web-monolith/fusion-manifest.json`（PEP 440 → semver）
> - 不动 baseline + shared/ 7 契约 + 其他 12 个 packages
> **升级类型**: MINOR（修复 + W4-W6 路线图）
> **依赖**: V1.6 决策圈通过本 ADR

---

## 背景

2026-07-03 用户指令 "novel-fusion 继续配置应用实施",意图推进 Phase 4 Web 单体。当前 live tree `novel-fusion/packages/web-monolith/` 自称"Phase 4 W3",但跑 baseline 时暴露 4 个真实配置 bug：

| # | Bug | 现象 | 根因 |
|---|---|---|---|
| B1 | agent_pool 路由 404 | `GET /agents` 返回空列表 / `POST /agents/{name}/invoke` 返回 404 | `web-monolith/tests/conftest.py` 只把 `web-monolith/src` 加到 sys.path,**没把 `agent-pool/src` 加进去**;`routes/agents.py` 的 `try: from agent_pool import ...` 失败 → 落到 `agent_registry = {}` fallback |
| B2 | 路径前缀重复 | `_bundled.get_bundle_path("web_monolith/frontend/dist")` 解析成 `src/web_monolith/web_monolith/frontend/dist`(错位)| `get_bundle_path` base 用 `Path(__file__).resolve().parent` 锚到 `src/web_monolith/`,而前端 `dist/` 实际在 `web-monolith/frontend/dist/`(差 2 层) |
| B3 | PEP 440 alpha 版本 | `check_fusion_manifest.py` R4 报告 `dependencies.modules[i].min_version='0.1.0a1' 不是合法 semver` ×3 | web-monolith manifest 沿用 PEP 440 写法(`0.1.0a1`),SEMVER_PATTERN 要求 `-` 前缀(`0.1.0-a1` 或 `0.1.0-frame`) |
| B4 | parents[N] 计算错位 | 第一次修 conftest.py 用 `parents[3]` 期望命中 `novel-fusion/packages/`,实际命中 `novel-fusion/` | off-by-one:`tests/`=parents[0], `web-monolith/`=parents[1], **`packages/`=parents[2]** |

4 个 bug 全部是"配置应用"层级(没改业务逻辑、没改契约),但阻断了 W3 验证门。

---

## 决策

### 1. B1 修复 — web-monolith conftest 加 packages/*/src 全扫描

```python
# packages/web-monolith/tests/conftest.py
_PACKAGES_ROOT = Path(__file__).resolve().parents[2]  # novel-fusion/packages/
if _PACKAGES_ROOT.is_dir():
    for src_dir in sorted(_PACKAGES_ROOT.glob("*/src")):
        spath = str(src_dir)
        if spath not in sys.path:
            sys.path.insert(0, spath)
```

**理由**:与根 conftest `novel-fusion/conftest.py` 同模式(已存在),不重复实现,且对未来 Phase 4-5 新增 sibling package 自动生效。

### 2. B2 修复 — `get_bundle_path` base 改为 parents[2]

```python
# packages/web-monolith/src/web_monolith/_bundled.py
if getattr(sys, "frozen", False):
    base = Path(sys._MEIPASS)
else:
    # __file__ = src/web_monolith/_bundled.py; parents[2] = web-monolith/
    base = Path(__file__).resolve().parents[2]
return base / rel
```

**理由**:`frontend/`、`pyproject.toml`、`tests/` 都是 `web-monolith/` 直属子目录,不挂在 `src/` 下。`parents[2]` 才是正确 anchor。

### 3. main.py 调用同步修正

```python
# 旧: get_bundle_path("web_monolith/frontend/dist")  ← 错位前缀
_static_dir = get_bundle_path("frontend/dist")
```

### 4. B3 修复 — web-monolith manifest 3 处版本号 semver 化

| module_id | 旧 (PEP 440) | 新 (semver) | 实际 package.version |
|---|---|---|---|
| memory | `0.1.0a1` | `0.1.0-frame` | `0.1.0-frame` |
| workflow-engine | `0.1.0a1` | `0.1.0-frame` | `0.1.0-frame` |
| agent-pool | `0.1.0a1` | `0.1.0` | `0.1.0` |

**理由**:沿用同仓其他 12 个 manifest 的 semver 写法(全是 `0.1.0` / `0.1.0-frame` / `0.2.0`),保持一致性。SEMVER_PATTERN 不改(避免规则放宽)。

---

## 验证证据

### 5.1 pytest 全套(2026-07-04 baseline)

| 范围 | 旧 V1.5 snapshot | 本 ADR 修复后 |
|---|---|---|
| novel-fusion 全部 packages | 297 passed | **343 passed** (+46) |
| web-monolith backend tests | 未单独统计 | **33 / 33 PASS** |
| web-monolith frontend e2e | 未单独统计 | **8 / 8 PASS** |
| scripts/check_fusion_manifest tests | 5 / 5 PASS | **24 / 24 PASS** (含 phase-0 + W4 新加) |
| **novel-fusion pytest 合计** | **297** | **384** |

### 5.2 manifest checker CLI

```
扫描 manifest 数: 21
解析成功: 21
规则失败数: (空)
警告: 19 条(R6 stub-phase caveat, informational)
✓ 全部通过
```

修复前:`deps_version_resolved: 3` (B3 暴露)。
修复后:**0 错误**。

### 5.3 parent-repo check_all

```
通过: 19 / 20
失败: check_skillopt_metadata
```

**`check_skillopt_metadata` FAIL 与 novel-fusion 无关** — 是 `evolve-20260702-9fdb43` 任务的 `skillopt_config_ref.config_path` 指向 `C:/Users/HP/SkillOpt/configs/searchqa/default.yaml` 但该目录不存在(非 novel-fusion 工作范围,留待 V1.6 决策圈统一处置)。

---

## Phase 4 W4-W6 路线图(待 V1.6 决策圈批准)

### 6.1 W4 — WebSocket 实时进度推送 + 持久化 L2 adapter

| 工件 | 路径 | 预估 LOC | 验收 |
|---|---|---|---|
| WS endpoint | `src/web_monolith/ws/progress.py` | ~120 | `ws://.../ws/projects/{id}/chapters/{cid}` 推送 `commit / revise / gate / failed` 4 类事件 |
| L2 持久化 adapter | `src/web_monolith/adapters/memory_persistent.py` | ~200 | 委托给 `memory_pkg` 而非 in-memory dict;30 章 fixture 跑通 commit/redo |
| 进度条 Vue 组件 | `frontend/src/components/ProgressStream.vue` | ~80 | 订阅 WS,渲染 4 类事件 + 进度百分比 |
| 集成测试 | `tests/integration/test_ws_progress.py` | ~150 | 3 个 chapter 同时提交,WS 推送 ≤ 100ms latency |

### 6.2 W5 — Production 部署工件

| 工件 | 路径 | 用途 |
|---|---|---|
| `Dockerfile` | `Dockerfile` | python:3.12-slim + uv + web-monolith + 前端 build |
| `docker-compose.yml` | `docker-compose.yml` | monolith + Qdrant + Redis 单机 stack |
| `nginx.conf` | `deploy/nginx.conf` | 反代 + gzip + 静态资源缓存 7d |
| `systemd/novel-fusion-web.service` | `deploy/systemd/` | Linux 守护进程(可选) |
| `scripts/healthcheck.sh` | `scripts/healthcheck.sh` | `/healthz` 5s 间隔 |
| 部署文档 | `docs/deployment.md` | 1-page quickstart(uvicorn / docker / nginx 三路径) |

### 6.3 W6 — 多形态分发 switch(L7→ L8 桥)

| 形态 | 交付物 | 触发命令 | 备注 |
|---|---|---|---|
| Web(已就位 W1-W3) | `python -m web_monolith` | uvicorn | 当前 |
| Skill-MCP | `pip install novel-fusion-mcp` | `novel-fusion-mcp serve` | 复用 web-monolith 的 FastAPI,挂 FastMCP transport |
| 单二进制(PyInstaller) | `novel-fusion.exe` | `pyinstaller novel-fusion.spec` | 沿用 `_bundled.py` 的 `_MEIPASS` 路径(已就位) |
| Electron 桌面 | TBD Phase 4.5 | `novel-fusion-electron.exe` | 二期;需 V1.6 决策圈复评 Electron wrapper 价值 |

---

## 风险

| # | 风险 | 概率 | 影响 | 对策 |
|---|---|---|---|---|
| R1 | W4 WS endpoint 与 L3 orchestrator 状态机事件冲突 | 中 | 中 | 复用 L3 已有的 `OrchestratorEvent` dataclass,不引入新事件类型 |
| R2 | W5 Docker 镜像 > 1.5 GB | 低 | 中 | 多阶段 build + `python:3.12-slim` + `pip install --no-deps` 后再装 wheels |
| R3 | W6 PyInstaller 打包后 `core_body` 被无意打入 | 低 | 高 | `novel-fusion.spec` 显式 `excludes=[..., "skill_evolution_studio"]`;pre-build audit checker 加一条 |
| R4 | `check_skillopt_metadata` FAIL 阻塞整体回归 | 低 | 中 | 本 ADR §5.3 已明确该 FAIL 与 novel-fusion 无关;留待 V1.6 决策圈统一处置 |
| R5 | 用户对 Web 形态与 Skill-MCP 形态的边界仍模糊 | 中 | 中 | W6 路线图明确"Web = 主形态,Skill-MCP = 二次分发",Electron 列为"二期评估" |
| R6 | W4 L2 持久化 adapter 引入 `memory_pkg` 真依赖后,web-monolith 测试 CI 速度下降 | 中 | 低 | `memory_pkg` 已支持 in-memory fallback;CI 设 SKIP_L2_PERSIST=1 时仍走 stub |
| R7 | 384 → 目标 450+ tests 的增量收益不达预期 | 低 | 低 | W4-W6 每个新包对应 ≥ 3 个 fixture 测试;`scripts/check_fusion_manifest.py` 19 个 stub warning 保留 |
| R8 | Phase 5 publishing pipeline 与 Phase 4 web 的 schedule.cron 冲突 | 中 | 中 | publishing 推迟到 Phase 5(W13 起);Phase 4 W6 不动 cron |

---

## 资源估算

| 维度 | 当前 | W4-W6 增量 | 备注 |
|---|---|---|---|
| Lead | 1 | 1 | 沿用 V1.3 Phase 1 lead |
| IC | 2-3 | +1 (前端 Vue 3) | W4-W5 主力 backend,W6 加 Electron 评估人选 |
| Sprint | 4 周/sprint | 6 周 × 3 sprint = 18 周 | ADR-0003 §11 给的 Phase 4 trigger = W4 check_all 20/20 + monitor 无 P0/P1 + Q5 剩余 7 项 review + owner 显式批准 |
| 预算(per-task USD) | $5/$20 软硬上限 | 同左 | 沿用 `cost.budget.*` 注入 |
| 工时 | W3 fix ~0.5 day | W4 ~3 weeks / W5 ~1.5 weeks / W6 ~1.5 weeks | |

---

## 验收门(W6 末)

每条独立函数,集成进 `judge §8 acceptance_verify`:

| # | checked_rule | 含义 |
|---|---|---|
| 1 | `ws_progress_e2e` | WS 推送 4 类事件 + latency ≤ 100ms |
| 2 | `l2_persistent_roundtrip` | 30 章 fixture 跑通 commit/redo,重启后 state 完整恢复 |
| 3 | `docker_image_smoke` | `docker build` 成功 + `docker run` `/healthz` 200 |
| 4 | `pyinstaller_smoke` | `pyinstaller novel-fusion.spec` 生成单 exe + `--onefile` 启动 ≤ 5s |
| 5 | `mcp_transport_handshake` | `novel-fusion-mcp serve` 接受 `initialize` JSON-RPC |
| 6 | `core_body_byte_diff_zero` | pre/post build 比对 baseline `core_body`,差 = 0 |
| 7 | `check_all_passes_22_22` | parent-repo check_all 22/22(本 ADR §5.3 的 19/20 + W6 fix skillopt → 22/22) |
| 8 | `pytest_passes_450` | novel-fusion pytest ≥ 450 passed |
| 9 | `manifest_checker_22_22` | `check_fusion_manifest.py` 22+ manifests 0 errors |
| 10 | `no_hardcoded_thresholds` | grep `0\.[0-9]+` in `src/` 仅匹配 manifest 默认值,不进业务代码 |

---

## 引用

- 前置 ADR: [ADR-0001 novel-fusion 8 层架构](0001-novel-fusion-architecture.md) · [ADR-0002 Phase 1 detail](0002-novel-fusion-phase1-implementation.md) · [ADR-0003 Phase 1-3 主计划](0003-novel-fusion-phase1-3-implementation-plan.md)
- V1.5 snapshot 报告: `novel-fusion/RELEASE-NOTES.md` + `novel-fusion/SNAPSHOT-MANIFEST.md`
- Phase 4 trigger 条件: ADR-0003 §11
- Parent-repo check_all: 19/20(`check_skillopt_metadata` 阻塞;与 novel-fusion 无关)
- 修复文件 4 个: `tests/conftest.py` · `src/web_monolith/main.py` · `src/web_monolith/_bundled.py` · `fusion-manifest.json`

---

> **作者注**: 本 ADR 是 novel-fusion Phase 4 Web 单体的 W3 收口 + W4-W6 路线图。通过后由 orchestrator 调度 skill-evolution-executor 实施 W4(WS + L2 persist),W5 部署工件,W6 多形态分发。所有数值阈值从 `.claude/rules.json` 注入,无硬编码。