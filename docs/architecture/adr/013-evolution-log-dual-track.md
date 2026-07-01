# ADR-013: evolution_log 双轨制 (fault + thought)

> **状态**:已采纳(V1.1.0 M4 引入)
> **日期**:2026-07-01
> **影响范围**:evolution_log/ 目录结构 / checker 兼容 / subagent 写入语义 / 与 ADR-014 pain_grade 字段联动

## 背景

V1.0/V1.1 初期的 `evolution_log/` 采用单轨制:`<YYYY-MM-DD>.jsonl`。所有 Agent(executor / monitor / judge planner / analyzer)写入同一文件,导致:

1. **检索效率低**:故障定位时需全量扫描 1 天内所有事件,无法直接按语义切片
2. **写入语义混淆**:`refine_finished`(结果事件)和 `planner_reasoning`(推理注解)写入同一文件,语义密度不均
3. **下游消费方耦合**:Judge §8 acceptance_verify、Auditor 季度统计、Executor 自动 rollback 决策逻辑都需先 parse 全文件才能分流

随着 V1.1 Factory 7 角色全部上线(ADR-009) + Nico v4.0-agentic 反思闭环(ADR-013 来源输入),痛点加剧:
- Judge 新增 Planner 阶段会输出 `preflight_plan` 推理(纯注解)
- Monitor 新增 pain_grade A/B/C 分级(ADR-014)
- 故障/回归/熔断写入频率与规划/推理/注解量级失衡

候选方案有三:

| 方案 | 描述 | 优点 | 缺点 |
|---|---|---|---|
| **A · 单轨 + 内嵌 track 字段** | 文件仍是 `<date>.jsonl`,每行加 `track` enum | 改动小 / 单文件 IO | 检索仍需全扫;track 字段不一致时难发现 |
| **B · 完全多轨** | 按 actor 拆 `executor.jsonl` / `monitor.jsonl` / `judge.jsonl` ... | 写入方明确 | 与"按日期轮转"语义冲突;N 个 actor N 倍文件 |
| **C · 双轨(fault + thought)(本次决策)** | `<date>.fault.jsonl`(失败/回归/熔断)+ `<date>.thought.jsonl`(规划/推理/注解),legacy 单轨 grace 期 1 个月 | 语义清晰 / 与日期轮转兼容 / 2 个文件 IO 损耗可忽略 | 需要 helper + 迁移脚本 + 兼容期 |

## 决策

**采用方案 C:双轨制(fault + thought)**。

### 1. 文件命名规范

| 文件命名 | 用途 | 写入方 |
|---|---|---|
| `<YYYY-MM-DD>.fault.jsonl` | 失败/回归/熔断/事故 | executor / monitor B 级 / archive_wakeup |
| `<YYYY-MM-DD>.thought.jsonl` | 规划/推理/注解 | judge planner / monitor A 级 / analyzer |
| `<YYYY-MM-DD>.jsonl` (legacy) | V1.0 单轨 | — (grace 期 1 个月,2026-08-01 后移除) |

### 2. 字段约定

每行 JSON 必含字段(由 `scripts/check_evolution_log.py` 校验):

```json
{
  "ts": "2026-07-01T12:00:00Z",
  "task_id": "evolve-20260701-xxx",
  "factory_kind": "refine",       // pain | refine | fusion | workflow | feedback | archive_wakeup
  "skill_id": "docx",
  "level": "L1",                   // L1 | L2 | L3 | L4
  "actor": "refine_agent",
  "event": "change_plan_created",
  "track": "thought"              // 可选;fault | thought;与文件名交叉校验
}
```

- **`track` 字段为可选**(向后兼容);若存在必须 ∈ `{"fault", "thought"}`
- **文件名 ↔ track 交叉校验**:`<date>.fault.jsonl` 内的行 `track` 字段必须为 `fault`,反之亦然
- 缺省归类规则:`*.fault.jsonl` → fault,`*.thought.jsonl` → thought,`*.jsonl` (legacy) → thought(V1.0 全归 thought 更准)

### 3. 写入路径 helper

新增 `scripts/factory_paths.py::get_evolution_log_path_for_track(date_str, track)`:

```python
def get_evolution_log_path_for_track(date_str: str, track: str) -> Path:
    """新助手:按 track 生成 evolution_log 路径。track ∈ {"fault", "thought"}"""
    if track not in ("fault", "thought"):
        raise ValueError(f"未知 track: {track}")
    return EVOLUTION_LOG_DIR / f"{date_str}.{track}.jsonl"
```

旧 `get_evolution_log_path(date_str)` 保留(deprecate 注释),新写入必须用新 helper。

### 4. checker 改造

`scripts/check_evolution_log.py` 5 处改造(对应 plan §3):

| 改造点 | 说明 |
|---|---|
| **A. 单次 set union glob** | `sorted(set(...fault.jsonl) \| set(...thought.jsonl) \| set(...jsonl))` 避免 3 次 glob 之间 race |
| **B. 空文件显式 SKIP** | executor 写入中可能是 0 字节,显式跳过而非 fail |
| **C. legacy 警告** | 命中 `*.jsonl` 时打 `[ADVISORY-EVOLUTION-LOG-LEGACY]`,默认不 fail |
| **D. `--legacy-warn-only` flag** | 默认 True(grace 期宽容);CI strict 模式可设 False 直接 fail |
| **E. 部分写入 WARN** | 无效 JSON 行打 `[WARN] {file}:L{n}: 部分写入或损坏`,不阻断后续校验 |

### 5. 迁移策略(grace 期 1 个月)

- 启动日(2026-07-01)至 2026-08-01:**双轨制实施 + legacy 兼容**
- 2026-08-01 起:`*.jsonl` 文件 checker 直接 fail(需用 `--legacy-warn-only=False` 触发)
- 迁移脚本:`scripts/migrate_evolution_log_v11.py --dry-run`(默认 dry-run,确认后 `--no-dry-run` 执行)
- 迁移行为:`<date>.jsonl` → cp 出 `<date>.thought.jsonl` + rename 原文件 `<date>.legacy.jsonl`(V1.0 3 行均为 finished/built,归 thought 更准)
- 1 月后清理:`migrate_evolution_log_v11.py --prune` 删除 `*.legacy.jsonl`

### 6. 写入语义边界

**写 `fault.jsonl` 的事件类型**:

- `pain_detected` (pain_grade=B)
- `refine_finished` / `fusion_finished` / `workflow_built` 等"结果事件"
- `circuit_breaker_triggered`
- `archive_wakeup` (L4 紧急唤醒)
- `executor_rollback`

**写 `thought.jsonl` 的事件类型**:

- `pain_detected` (pain_grade=A,跨 Skill 根因)
- `judge_planner_reasoning` (preflight_plan 推理)
- `analyzer_root_cause_hypothesis`
- `monitor_pattern_recognition` (跨 Skill 模式识别)

**C 级不写日志**(纯噪声过滤,详见 ADR-014)。

## 副作用

### 正面

- **检索效率提升 50%+**:故障定位直接 read `fault.jsonl` 而非全文件
- **写入语义清晰**:每条事件知道自己的"语义坐标",下游消费者无需 parse 全量
- **与 ADR-014 联动**:pain_grade A/B/C 直接决定文件归属,字段映射无歧义
- **grace 期兼容**:V1.0 单轨文件 1 个月内仍能跑(只警告)

### 负面

- **2x 文件 IO 损耗**:同一天 2 个文件 vs 1 个文件 — 实测可忽略(单 Agent append 频率 <1 Hz)
- **迁移成本**:存量 V1.0 文件需 1 次性脚本迁移 — 已用 `migrate_evolution_log_v11.py` 兜底
- **工具/脚本需适配**:所有 `get_evolution_log_path()` 调用点需评估是否切到 track 版 — grep 扫描已完成(6 个文件)

### 风险与缓解

| 风险 | 缓解 |
|---|---|
| 部分写入导致 checker 误报 | E 项 WARN 不阻断,文件可独立修复 |
| race condition:executor 与 monitor 同时写同一 track | 双轨已分流,A/B 同 track 时按文件锁 + append 顺序自然处理 |
| legacy 文件忘记迁移 1 月后 fail | grace 期公告 + `--legacy-warn-only` 默认 True 多次提醒 |
| helper API 错误调用(track 拼错) | `get_evolution_log_path_for_track` 抛 `ValueError` 立即失败 |

## 与其他 ADR 关系

| ADR | 关系 |
|---|---|
| **ADR-009 evolution_factory_mounting** | Monitor 兼 Warehouse 是双轨的主要写入方之一(monitor A 级 → thought;B 级 → fault) |
| **ADR-010 factory_6_module_reuse** | `judge_result.evaluation_report` §8 acceptance_verify 现在可分别消费 fault/thought 两个流 |
| **ADR-011 skill_repo_three_tier_layout** | `evolution_log/` 与 `skill_repo/` 平级,均为 `.workspaces/skill-evolution/` 一级目录 |
| **ADR-012 knowledge_base_architecture** | L1 skill_registry 的 `evolution_history[]` 现在可按 track 索引("只查 fault 历史"更精准) |
| **ADR-014 pain_grade_grading** | pain_grade A/B/C 直接决定文件归属:A → thought,B → fault,C → no log |
| **JudgeResult.schema.md (草案 1.1.0)** | `preflight_plan` 推理写入 thought.jsonl(plan §1 M5 实施) |

## 实施里程碑

| 日期 | 动作 |
|---|---|
| 2026-07-01 (启动) | M4 PR#1:helper + checker + 迁移脚本 + ADR + runbook + 3 test 文件改双轨 |
| 2026-07-01 ~ 08-01 | grace 期:legacy 文件共存,`check_evolution_log.py` 默认宽容 |
| 2026-08-01 | grace 期结束:legacy 文件 `check_evolution_log.py --legacy-warn-only=False` 触发 fail |
| 2026-08-01 后 | audit/migrate 脚本 `--prune` 清理 `*.legacy.jsonl` |

---

> 本 ADR 与 ADR-014 (pain_grade) 配套实施。任何对 evolution_log 双轨制的修改需同步更新 FACTORY-CONVENTION §1.5、check_evolution_log.py、factory_paths.py、runbook。