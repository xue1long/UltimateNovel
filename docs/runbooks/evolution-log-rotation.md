# Runbook · evolution_log 轮转与迁移

> **适用范围**:V1.1 evolution_log 双轨制(ADR-013)
> **配套**:`docs/architecture/adr/013-evolution-log-dual-track.md` + `scripts/migrate_evolution_log_v11.py` + `scripts/check_evolution_log.py`
> **生效日**:2026-07-01,grace 期 1 个月(至 2026-08-01)

## §1 概述

`evolution_log/` 从 V1.0 单轨(`<date>.jsonl`)迁到 V1.1 双轨(`<date>.fault.jsonl` + `<date>.thought.jsonl`)。本 runbook 描述:

1. **日常轮转规则**(每天 0 点自动开新文件)
2. **legacy 迁移步骤**(grace 期内一次性完成)
3. **故障排查**(`check_evolution_log.py` 报错的常见原因)

## §2 日常轮转规则

### 2.1 文件命名

| 文件命名 | 用途 | 写入方 |
|---|---|---|
| `<YYYY-MM-DD>.fault.jsonl` | 失败/回归/熔断 | executor / monitor B 级 / archive_wakeup |
| `<YYYY-MM-DD>.thought.jsonl` | 规划/推理/注解 | judge planner / monitor A 级 / analyzer |
| `<YYYY-MM-DD>.jsonl` (legacy) | V1.0 单轨 | — (grace 期 1 个月,2026-08-01 后移除) |

### 2.2 自动轮转

- **触发**:第一次 append 当天任何 track 的文件时,自动用 `<YYYY-MM-DD>.<track>.jsonl`
- **Helper**:`scripts/factory_paths.py::get_evolution_log_path_for_track(date_str, track)`(V1.1+)
- **旧 Helper**:`scripts/factory_paths.py::get_evolution_log_path(date_str)`(V1.0, deprecate)
- **跨日切换**:00:00 (本地时区) 后第一次写入,自动开新一天的文件。无 cron 干预。

### 2.3 写入语义边界

**写 `fault.jsonl`** 的事件:

| event | factory_kind | actor |
|---|---|---|
| `pain_detected` (pain_grade=B) | pain | monitor_agent |
| `refine_finished` / `fusion_finished` / `workflow_built` | refine/fusion/workflow | execute_agent |
| `circuit_breaker_triggered` | (任意) | executor |
| `archive_wakeup` | archive_wakeup | archive_wakeup_runner |
| `executor_rollback` | (任意) | execute_agent |

**写 `thought.jsonl`** 的事件:

| event | factory_kind | actor |
|---|---|---|
| `pain_detected` (pain_grade=A) | pain | monitor_agent |
| `judge_planner_reasoning` | (任意) | judge_agent |
| `analyzer_root_cause_hypothesis` | pain | analyze_agent |
| `monitor_pattern_recognition` | pain | monitor_agent |

**C 级 pain 不写日志**(详见 ADR-014)。

### 2.4 track 字段交叉校验

每条记录**可选**带 `track` 字段:

```json
{"ts": "...", "task_id": "...", ..., "track": "fault"}
```

`scripts/check_evolution_log.py` 校验规则:

- 若 `track` 存在,必须 ∈ `{"fault", "thought"}`
- 若文件是 `<date>.fault.jsonl`,每行 `track` 必须 = `fault`
- 若文件是 `<date>.thought.jsonl`,每行 `track` 必须 = `thought`
- legacy `<date>.jsonl` 不校验 track(grace 期宽容)

## §3 legacy 迁移步骤(grace 期 2026-07-01 ~ 2026-08-01)

### 3.1 迁移原则

- V1.0 单轨 `<date>.jsonl` 全归 `thought.jsonl`(因 V1.0 现有 3 行均为 `refine_finished` / `fusion_finished` / `workflow_built`,实际是结果事件,按 ADR-013 故障流定义归 fault 也合理;但考虑 V1.0 时代 monitor 与 executor 概念未完全分离,统一归 thought 更稳)
- 原文件 **不删除**,改名 `<date>.legacy.jsonl` 保留 1 月供审计
- 迁移 **不可逆**(cp 先 → rename 后;若 cp 失败,rename 不执行)
- 1 个月后用 `--prune` 清理

### 3.2 一次性迁移 SOP

```bash
# Step 1: dry-run 模式预览(默认)
python scripts/migrate_evolution_log_v11.py
# 预期输出:列出每个 legacy 文件将 cp 到哪个 thought.jsonl,原文件将 rename 到哪个 legacy.jsonl

# Step 2: 确认无误后正式执行
python scripts/migrate_evolution_log_v11.py --no-dry-run
# 行为:cp 出 <date>.thought.jsonl,然后 rename 原文件 <date>.legacy.jsonl

# Step 3: 验证
python scripts/check_evolution_log.py
# 预期:PASS(legacy 文件会打 [ADVISORY-EVOLUTION-LOG-LEGACY] 警告但默认不 fail)

# Step 4: 1 月后清理(2026-08-01 起)
python scripts/migrate_evolution_log_v11.py --prune
# 行为:删除所有 *.legacy.jsonl
```

### 3.3 幂等性保证

- 重复执行 `--no-dry-run` 是安全的(若 `<date>.thought.jsonl` 已存在会**覆盖**;若 `<date>.legacy.jsonl` 已存在则跳过 rename)
- 实际上脚本会直接 `shutil.copy2(src, dst)` 覆盖 — 如需保留多版本,迁移前先 cp 一份到 `_archive/v10_<date>.jsonl`

## §4 故障排查

### 4.1 `[ADVISORY-EVOLUTION-LOG-LEGACY]` 警告

**原因**:存在 V1.0 单轨 `<date>.jsonl` 文件。

**处置**:

- grace 期(2026-07-01 ~ 2026-08-01):警告,无需操作
- grace 期后:CI strict mode 会 fail,需先 `migrate_evolution_log_v11.py --no-dry-run` 迁移

### 4.2 `[SKIP] <file> 为空文件(executor 写入中?)`

**原因**:executor 写入中,文件创建但尚未 append。

**处置**:

- 通常 1 秒内自动恢复,下次 checker 跑就能 PASS
- 若持续告警超过 5 分钟:检查 executor 是否卡死,或 executor 写入权限

### 4.3 `[WARN] <file>:L<n>: 部分写入或损坏`

**原因**:executor 写入过程中断电/被 kill,留半行 JSON。

**处置**:

- 不阻断校验,文件继续累计
- 当日文件归档时手动 truncate 半行(找最后一条合法 JSON 即可)
- 半行不影响 `<date+1>.jsonl` 写入

### 4.4 track 字段不匹配

```
2026-07-01.fault.jsonl: track='thought' 与文件名(双轨:fault)不匹配
```

**原因**:写入了错误 track 字段。

**处置**:

- 若是 monitor 写错:检查 `monitor.md §Own` L18-29 的写入语义边界
- 若是 executor 写错:检查 `factory_paths.get_evolution_log_path_for_track(date, track)` 是否传对

### 4.5 CI strict mode fail

```bash
python scripts/check_evolution_log.py --legacy-warn-only=False
# FAIL: legacy 文件需迁移(CI strict mode)
```

**原因**:CI 触发 strict 校验,legacy 文件不通过。

**处置**:跑 `migrate_evolution_log_v11.py --no-dry-run` 迁移。

## §5 容量规划

### 5.1 文件大小估算

- **平均每行**:~200 bytes(JSON 对象)
- **每日事件量**:估算 50-200 条(fault + thought)
- **每日文件大小**:~10-40 KB
- **年累计**(~365 天 × 30 KB 平均):~11 MB
- **保留期**:默认 1 年(超过 1 年的可手动 archive 到 `_archive/evolution_log_<year>/`)

### 5.2 性能基准

- 读 1 天文件(2 个 track,共 ~100 行):<10 ms
- grep 1 周文件(14 个):<50 ms
- 全量 check_evolution_log.py 跑 1 月(60 个文件,6000 行):<500 ms

## §6 与其他 runbook 的关系

| runbook | 关系 |
|---|---|
| `evolution-factory-onboarding.md` | 首次部署时用 `factory_paths.py ensure-dirs` 创建 `evolution_log/` |
| `pain-grade-triage.md` (ADR-014) | pain_grade A/B/C 决定文件归属 |
| `fusion-task-lifecycle.md` | fusion_finished 写入 fault.jsonl |
| `refine-task-lifecycle.md` | refine_finished 写入 fault.jsonl |
| `workflow-builder-lifecycle.md` | workflow_built 写入 fault.jsonl |
| `test-and-evaluate-failure.md` | circuit_breaker_triggered 写入 fault.jsonl |

---

> 本 runbook 配合 ADR-013 + 迁移脚本使用。任何字段语义调整请同步更新 ADR-013。