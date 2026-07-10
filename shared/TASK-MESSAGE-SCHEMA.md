# TASK-MESSAGE-SCHEMA — 任务消息体 6 模块字段定义

> **状态**: 草案 v1.0.0 (semver 预发布)
> **生效前提**: 与 `MESSAGE-BUS.md` v1.0.0 + `JudgeResult.schema.md` v1.0.0 + `RULE-FILE-CONVENTION.md` v1.0.0 + `WORKFLOW.md` v1.0.0 一同落地。
> **本文件定位**: 消息总线中**每个 `Task` 对象**的 6 个固定模块的**逐字段数据字典**。状态机的流转顺序 / 模块清单由 `MESSAGE-BUS.md` §3 / §4 承载,本文件只规定字段类型、必填性、写入方、读取方、阈值引用。
> **本文件不覆盖**: 状态名 / 状态流转 / 接口签名 — 见 `MESSAGE-BUS.md` §3 / §6。

---

## 1. 顶层字段 (Top-Level Fields)

每个 `Task` 对象在持久化层(本地 JSON 文件或未来 KV / DB 迁移)中由 **6 个固定模块 + 6 个顶层元数据字段** 组成。本节定义顶层 6 字段;§2–§6 定义 6 模块字段。

```typescript
interface Task {
  // ========== 顶层元数据 6 件套 ==========
  task_id:      string;        // 全局唯一; 详见 §1.1
  skill_id:     string;        // 目标 Skill 标识; 详见 §1.2
  task_status:  TaskStatus;    // 当前状态; 详见 §1.3
  create_time:  string;        // ISO8601; 详见 §1.4
  update_time:  string;        // ISO8601; 详见 §1.5
  archive_time: string | null; // ISO8601; 详见 §1.6

  // ========== 6 模块(详见 §2-§7) ==========
  context:        Context;         // monitor 写入 (§2)
  change_plan:    ChangePlan;      // analyzer 写入 (§3)
  judge_result:   JudgeResultBlock;// judge 写入 (§4) — JudgeResult.schema.md §2 的超集
  execute_result: ExecuteResult;   // executor 写入 (§5)
  audit_record:   AuditRecord[];   // 全部 agent 追加 (§6)
}
```

### 1.1 `task_id`

| 属性 | 值 |
|------|---|
| 类型 | `string` |
| 必填 | 是 |
| 写入时机 | bus 内部 `MessageBus.create_task()` 生成;任何 agent 不得自填 |
| 读取方 | 全部 agent + auditor + 人工审计 |
| 格式 | `evolve-<YYYYMMDD>-<uuid6>`,与 `message_bus.py` 中 `uuid.uuid4().hex[:6]` 一致 |
| 例子 | `evolve-20260630-9f1c4a` |
| 不可变 | 是 |

### 1.2 `skill_id`

| 属性 | 值 |
|------|---|
| 类型 | `string` |
| 必填 | 是 |
| 写入时机 | monitor 在 `create_task()` 入参 `skill_id` 中提供 |
| 读取方 | 全部 agent;单 Skill 串行校验依赖此字段 |
| 约束 | 同一 `skill_id` 在 `running_status = {pending, analyzing, planned, judging, executing, observing}` 集合内只允许存在 1 条任务 |
| 例子 | `docx`, `pptx`, `pdf`, `data_cleaner` |

### 1.3 `task_status`

| 属性 | 值 |
|------|---|
| 类型 | `enum` (11 个值) |
| 必填 | 是 |
| 写入时机 | bus 内部维护;每次 `update_task_stage()` 入口校验后覆写 |
| 读取方 | 全部 agent + 人工审计 |
| 枚举值 | `pending` / `analyzing` / `planned` / `judging` / `executing` / `observing` / `pending_approve` / `finished` / `rejected` / `rollback` / `archived`(与 `MESSAGE-BUS.md` §3.1 **严格一致**;本文件不另定义) |
| 约束 | 合法转换表见 `MESSAGE-BUS.md` §3.2;违规由 bus 抛 `RuntimeError` 拦截(详见 §7) |

### 1.4 `create_time`

| 属性 | 值 |
|------|---|
| 类型 | `string` (ISO8601) |
| 必填 | 是 |
| 写入时机 | bus 内部 `create_task()` 时写入 `datetime.now().isoformat()` |
| 读取方 | 全部 agent;FIFO 排序 / 周 / 月配额统计依赖此字段 |
| 例子 | `2026-06-30T00:18:30.123456` |
| 不可变 | 是 |

### 1.5 `update_time`

| 属性 | 值 |
|------|---|
| 类型 | `string` (ISO8601) |
| 必填 | 是 |
| 写入时机 | bus 内部每次 `update_task_stage()` 成功时覆写为最新 `datetime.now().isoformat()` |
| 读取方 | 全部 agent + auditor(用于审计台账「最近一次状态变更时间」) |

### 1.6 `archive_time`

| 属性 | 值 |
|------|---|
| 类型 | `string` (ISO8601) \| `null` |
| 必填 | 是(归档前为 `null`,归档后必须填值) |
| 写入时机 | bus 内部 `archive_task()` 成功时写入 |
| 读取方 | auditor + 知识库(`linked_case_ids` 检索) |
| 约束 | `task_status = "archived"` 时此字段必非空;其他状态为 `null` |

---

## 2. `context` 模块 — Monitor 写入

```typescript
interface Context {
  // ========== Skill 身份 ==========
  skill_level:            "core" | "tool" | "archive";

  // ========== 疼痛触发三件套(monitor 统计 / judge ① 校验) ==========
  weekly_run_count:       number;        // 本周运行样本量
  weekly_fail_rate:       number;        // 0-1; 与 rules.json.pain.failure_rate_threshold 对比
  consecutive_same_error: number;        // 与 rules.json.pain.consecutive_error_threshold 对比

  // ========== 配额快照(monitor 实时拉 bus) ==========
  current_quota: {
    weekly_used:           number;       // bus.get_weekly_evolve_count()
    weekly_limit:          number;       // rules.json.quota.weekly_iteration_quota
    monthly_cross_used:    number;       // bus.get_monthly_cross_learn_count()
    monthly_cross_limit:   number;       // rules.json.quota.monthly_cross_skill_quota
  };

  // ========== Archive 唤醒专用(普通路径为 null) ==========
  archive_anomaly:        ArchiveAnomaly | null;

  // ========== 触发源标识 ==========
  trigger_source:         "scheduled" | "archive_wakeup" | "manual";

  // ========== 元数据 ==========
  author:                 "monitor";
}

interface ArchiveAnomaly {
  archive_failure_rate:   number;        // 0-1; 与 rules.json.archive_wakeup.archive_failure_rate 对比
  archive_duration_hours: number;        // 与 rules.json.archive_wakeup.archive_duration_hours 对比
  triggered_at:           string;        // ISO8601; 唤醒事件触发时刻
}
```

### 2.1 字段逐项

| 字段 | 类型 | 必填 | 写入时机 | 读取方 | 字段语义 / 阈值引用 |
|------|------|------|----------|--------|---------------------|
| `skill_level` | `enum["core", "tool", "archive"]` | 是 | monitor 投递时 | analyzer / judge / auditor | judge ② 技能权限校验依赖此字段,与 `rules.json.skill_permission.<level>.allowed_levels` 对比 |
| `weekly_run_count` | `int` | 是 | monitor 统计 | judge ① 校验 | 周样本量需 ≥ `{rules.pain.sample_size_threshold}`(由 `RULE-FILE-CONVENTION.md` §3 注入;body 内不硬编码) |
| `weekly_fail_rate` | `float` (0-1) | 是 | monitor 统计 | judge ① 校验 | 周失败率 ≥ `{rules.pain.failure_rate_threshold}` 时视为疼痛触发 |
| `consecutive_same_error` | `int` | 是 | monitor 统计 | judge ① 校验 | 连续同类报错次数 ≥ `{rules.pain.consecutive_error_threshold}` 时触发 |
| `current_quota` | `object` | 是 | monitor 调 bus 实时拉取 | judge ③ 校验 | monitor 在 `create_task` 之前调 `bus.get_weekly_evolve_count()` + `bus.get_monthly_cross_learn_count()` 写入;`weekly_limit` / `monthly_cross_limit` 由 rules.json 注入 |
| `archive_anomaly` | `object \| null` | 是(普通路径为 `null`) | monitor 仅 archive 唤醒时填 | judge ② archive 子通道 | archive 失败率 / 持续时长双阈值都来自 `rules.json.archive_wakeup.*` |
| `trigger_source` | `enum["scheduled", "archive_wakeup", "manual"]` | 是 | monitor 投递时 | judge / executor | 三选一;`archive_wakeup` 路径走 `WORKFLOW.md §4` 子通道,executor 依据此字段决定 5 步串行 vs 单步落地 |
| `author` | `"monitor"` | 是 | monitor 写入 | auditor | 审计留痕;`context` 模块固定标识 |

---

## 3. `change_plan` 模块 — Analyzer 写入

```typescript
interface ChangePlan {
  // ========== 变更路径 ==========
  modify_path:    string;            // e.g. "evolvable_section.runtime_params"
  modify_action:  ModifyAction;

  // ========== 规则清单(原子变更约束) ==========
  rule_list:      string[];          // 强关联规则列表;单区块最多 N 条

  // ========== 风险等级建议(最终以 judge 判定为准) ==========
  suggest_level:  "L1" | "L2" | "L3" | "L4";

  // ========== L3 跨技能专用字段 ==========
  is_cross_learn:    boolean;
  source_skill_id:   string | null;

  // ========== 补丁引用 ==========
  patch_ref: {
    path: string;                    // 临时目录路径
    hash: string;                    // 补丁文件 SHA-256 哈希
  };

  // ========== 知识库引用 ==========
  linked_case_ids:   string[];       // 从共享知识库引用的历史案例 ID

  // ========== 元数据 ==========
  author:            "analyzer";
}

type ModifyAction =
  | "param_update"           // L1 单点参数微调
  | "rule_append"            // L2 增量规则追加(≤ N 条)
  | "cross_skill_absorb"     // L3 跨技能能力吸收
  | "core_logic_fix";        // L4 核心逻辑缺陷(高危,最终需人工审批)
```

### 3.1 字段逐项

| 字段 | 类型 | 必填 | 写入时机 | 读取方 | 字段语义 / 阈值引用 |
|------|------|------|----------|--------|---------------------|
| `modify_path` | `string` | 是 | analyzer 起草时 | judge / executor(L3 需要) | 目标修改路径,形如 `evolvable_section.runtime_params` / `evolvable_section.input_validation`;**禁止** `core_body` 路径(executor 端硬拦截) |
| `modify_action` | `enum` | 是 | analyzer 起草时 | judge | 四选一;L3 必须选 `cross_skill_absorb`,L4 必须选 `core_logic_fix` |
| `rule_list` | `array[string]` | 是(L2);可选(其他 level) | analyzer 起草时 | judge / executor | 单区块最多 `{rules.change_plan.max_rules_per_block}` 条(由 `RULE-FILE-CONVENTION.md` §3 注入;body 内不硬编码;当前 spec 暂以 `JudgeResult.schema.md §2.1` L2「最多 5 条」为兜底,字段待补入 rules.json) |
| `suggest_level` | `enum["L1","L2","L3","L4"]` | 是 | analyzer 起草时 | judge | **建议**等级,最终以 `judge_result.level` 为准;analyzer 在 judge `status: rejected` 后可改方案重新提报 |
| `is_cross_learn` | `bool` | 是 | analyzer 起草时 | judge ⑥ / bus 配额统计 | L3 必须为 `true`;其他 level 默认 `false`;bus 通过此字段判定是否计入月跨技能配额(`bus.get_monthly_cross_learn_count()`) |
| `source_skill_id` | `string \| null` | L3 必填,其他为 `null` | analyzer 起草时 | judge ⑥ | L3 借鉴的源 Skill ID;judge 校验源技能 `success_rate` / `sample_size` / `stability` 三项门槛,详见 `rules.json.l3_admission.*` |
| `patch_ref` | `object` | 是 | analyzer 写入临时目录后 | executor apply 时 | `path` 指向临时目录(如 `~/.mavis/plans/<planId>/workspace/drafts/analyzer/<skill-id>/<ticket-id>.patch`),`hash` 为 SHA-256 |
| `linked_case_ids` | `array[string]` | 否 | analyzer 调知识库时 | judge(参考) / auditor(留痕) | 从共享知识库引用的历史案例 ID;analyzer 复用成熟方案时填写 |
| `author` | `"analyzer"` | 是 | analyzer 写入 | auditor | 审计留痕;`change_plan` 模块固定标识 |

---

## 4. `judge_result` 模块 — Judge 写入

**本模块是 `JudgeResult.schema.md §2` 12 字段的严格超集**。12 个核心字段(§4.1)以 `JudgeResult.schema.md §2` 为唯一权威,字段名 / 类型 / 必填性不得改动;§4.2 列出 4 个新增字段(L3 异步模式 + Archive 唤醒专用)。


### §3.7 change_plan.self_check 字段（Phase A3 · Back-Pressure 自检）

> Back-Pressure 自检结果，由 Analyzer 在 ChangePlan 提交 Judge 之前调用 LLM-as-judge 生成。

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `reviewer_model` | string | 是 | 评审模型（必须在 `rules.harness.compatible_models` 白名单内）|
| `rubric.novelty` | float (0-1) | 是 | 与历史方案的新颖度 |
| `rubric.specificity` | float (0-1) | 是 | 改动可执行性 |
| `rubric.regression_risk` | float (0-1) | 是 | 引入 regression 风险（越低越好）|
| `rubric.side_effect_blast` | float (0-1) | 是 | 影响面（越低越好）|
| `rubric.consistency_within_skill` | float (0-1) | 是 | 与当前 Skill 已有约定的一致性 |
| `total_score` | float (0-1) | 是 | 加权汇总（默认 0.7×novelty + 0.3×specificity − regression_risk）|
| `pass_threshold` | float | 是 | 阈值由 `.claude/rules.json:self_check.pass_threshold` 注入,低于此分判定 self_rejected |
| `llm_judge_notes` | string | 是 | 评审意见（多行）|
| `reviewer_consensus` | array<object> | 是 | 由 level 与 `self_check.*` 联合决定数组长度;每项含 `reviewer`、`verdict` ∈ {approve, approve_with_warning, reject}、可选 `warnings` |
| `decision` | enum | 是 | `self_approved` / `self_rejected` / `forced_escalation` |
| `decision_reason` | string | 是 | 决策依据 |
| `tool_calls_used` | int | 是 | 评审消耗的 LLM 调用次数（用于 cost tracking）|
| `single_user_mode` | boolean | 否(默认从 `self_check.single_user_mode` 读) | 单用户模式下,投票仅作 back-pressure(前置初筛),权威判定仍归 Judge;`true` 时 `change_plan` 顶部加单行注释 |
| `forced_escalation` | bool | 否 | true 表示跳过 back-pressure 直入 Judge，需配合 `change_plan.escalation_reason` |

**决策矩阵：**

- `decision: self_rejected` → Analyzer 必须改稿重写，或强制 escalation
- `decision: forced_escalation` → 跳过 back-pressure 直入 Judge（需 justification）
- `decision: self_approved` → 进入七重审核（不是放行，是进入下一道关）

**L1 跳过特例：** `level` 为 `L1`（纯参数调整）时 `self_check` 可缺省；`L2/L3/L4` 必须有。

**reviewer 数量规则**（与 `.claude/rules.json:self_check.*` 联动,严禁硬编码）:
- L1 / L2 / L4: `reviewer_consensus.length == self_check.default_reviewers`,成员从 `self_check.reviewer_pool` 取
- L3 (`is_cross_learn = true`): `reviewer_consensus.length == self_check.l3_reviewers`,在主选基础上追加 `self_check.l3_extra_reviewer`
- 单用户模式 (`self_check.single_user_mode = true`): 投票仅作 back-pressure,权威判定仍归 Judge 七重审核;`change_plan.self_check` 顶部加一行注释 `single_user_mode: voting is back-pressure, not authority`

**与七重审核的关系：**
- self_check = 前置初筛（quality filter）→ 七重审核 = 严格风控（safety gate）
- `self_check.pass_threshold` ≠ `l3_admission.source_success_rate`(不同度量,各自从 `.claude/rules.json` 注入)
- 总流程：`ChangePlan → self_check (LLM-as-judge) → 七重审核 → Executor`


### 4.1 12 核心字段(沿用 `JudgeResult.schema.md §2`)

```typescript
interface JudgeResultBlock {
  // --- 元数据三件套 (JudgeResult §2) ---
  version:    string;          // semver, e.g. "1.0.0"
  task_id:    string;          // 全局唯一;与 §1.1 task_id 一致
  timestamp:  string;          // ISO8601, "YYYY-MM-DDTHH:mm:ss.sssZ"

  // --- 目标三件套 (JudgeResult §2) ---
  skill_id:   string;          // 目标 Skill,与 context.skill_id 一致
  section:    Section;         // ∈ {runtime_params, evolvable_section};禁止 core_body
  level:      Level;           // ∈ {L1, L2, L3, L4};最终裁定(覆盖 analyzer.suggest_level)

  // --- 指令三件套 (JudgeResult §2) ---
  action:         ActionSpec;      // 按 level 分支;详见 JudgeResult §2.1
  patch_ref:      PatchRef;        // 补丁引用;详见 JudgeResult §2.2
  verification:   Verification;    // 验证规则;详见 JudgeResult §2.3

  // --- 回溯字段 (JudgeResult §2) ---
  judge_ref:      string;          // 指回本 JudgeResult 自身 task_id,用于审计回溯

  // --- 状态字段 (JudgeResult §2) ---
  status:         "approved" | "rejected";
  reject_reason:  RejectReason | null;  // approved 时为 null;rejected 时三件齐全

  // --- §4.2 新增字段 (TASK-MESSAGE-SCHEMA 扩展) ---
  execution_mode:    "sync" | "async_observe";
  observe_window:    ObserveWindow | null;
  is_archive_wakeup: boolean;
  wakeup_kind:       "none" | "archive" | null;

  author:            "judge";
}

type Section = "runtime_params" | "evolvable_section";   // 禁止 "core_body"
type Level   = "L1" | "L2" | "L3" | "L4";

// ActionSpec / PatchRef / Verification / RejectReason 子结构定义见
// JudgeResult.schema.md §2.1 - §2.4,本文件不二次定义。

interface ObserveWindow {
  duration_ms:         number;     // 影子观测时长
  metrics:             string[];   // 监控指标列表
  rollback_on_breach:  boolean;    // 任一指标越界是否自动回滚
  shadow_pct?:         number;     // 影子流量占比(0-1);可选
  thresholds?:         Record<string, number | string>;  // 指标 → 阈值映射
}
```

### 4.2 字段逐项

| 字段 | 类型 | 必填 | 写入时机 | 读取方 | 字段语义 / 阈值引用 |
|------|------|------|----------|--------|---------------------|
| `version` | `string` | 是 | judge 启动时读 rules.json | executor / auditor | semver,与 `JudgeResult.schema.md` 主版本对齐 |
| `task_id` | `string` | 是 | judge 签发时 | executor / auditor | 与 `task.task_id` 一致 |
| `timestamp` | `string` (ISO8601) | 是 | judge 签发时 | executor / auditor | 严格 `YYYY-MM-DDTHH:mm:ss.sssZ` |
| `skill_id` | `string` | 是 | judge 从 context 拉 | executor | 与 `context.skill_id` 一致 |
| `section` | `enum["runtime_params", "evolvable_section"]` | 是 | judge 校验后 | executor | **禁止** `core_body`;executor 接到 `core_body` 直接以 `core_body_touched` 拦截 |
| `level` | `enum["L1","L2","L3","L4"]` | 是 | judge 七重审核后 | executor | 最终裁定,覆盖 `change_plan.suggest_level` |
| `action` | `object` | 是 | judge 按 level 构造 | executor | 按 level 分支(L1=`param_update`, L2=`rule_append`, L3=`skill_absorb`, L4=`human_review`);详见 `JudgeResult.schema.md §2.1` |
| `patch_ref` | `object` | 是 | judge 从 analyzer.change_plan.patch_ref 镜像 | executor apply | `{ path, hash }`;hash 用 SHA-256 |
| `verification` | `object` | 是 | judge 审核后构造 | executor | `{ metrics, duration_ms, rollback_on_breach, thresholds? }`;详见 `JudgeResult.schema.md §2.3` |
| `judge_ref` | `string` | 是 | judge 签发时填 | auditor | 通常等于 `task_id`;JudgeResult 被二次转发/包装时此字段用于回溯 |
| `status` | `enum["approved","rejected"]` | 是 | judge 终态判定 | executor / auditor | approved 时 `reject_reason` 必须为 `null`;rejected 时必须非 null 三件齐全 |
| `reject_reason` | `object \| null` | 是 | judge 驳回时构造 | executor(回退) / auditor | 详见 `JudgeResult.schema.md §2.4`;`failed_check` ∈ `pain_trigger` / `skill_permission` / `global_quota` / `level_judgment` / `l1_param_delta` / `l3_admission` / `circuit_breaker` / `schema_violation` / `core_body_touched` / `archive_locked` |
| `execution_mode` (新增) | `enum["sync","async_observe"]` | 是 | judge 签发时 | executor | **L3 必须为 `async_observe`**;L1/L2/L4 均为 `sync` |
| `observe_window` (新增) | `object \| null` | L3 必填,其他为 `null` | judge 签发时 | executor L3 路径 | L3 异步影子观测窗口;`duration_ms` 默认 `{rules.l3_canary.canary_duration_hours * 3600 * 1000}`(由 `RULE-FILE-CONVENTION.md` §3 注入;body 内不硬编码);`metrics` 默认 `{rules.l3_canary.metrics}` |
| `is_archive_wakeup` (新增) | `bool` | 是 | judge 签发时 | executor / auditor | Archive 唤醒专用签发为 `true`;常规路径为 `false` |
| `wakeup_kind` (新增) | `enum["none","archive"] \| null` | 是(archive 唤醒路径必填) | judge 签发时 | executor 子通道 | Archive 唤醒时为 `"archive"`,带 `execute_result.lock_duration_days` 锁定窗口;常规路径为 `"none"`;`null` 仅用于历史兼容 |
| `author` | `"judge"` | 是 | judge 写入 | auditor | 审计留痕;`judge_result` 模块固定标识 |

> **字段名严格性**: §4.1 的 12 个核心字段名 / 类型 / 必填性**完全沿用** `JudgeResult.schema.md §2`,任何人 / 任何 agent 不得在消息体里临时改字段名。本文件只新增字段(§4.2 4 个),不改原字段语义。详见 §9。

---

## 5. `execute_result` 模块 — Executor 写入

```typescript
interface ExecuteResult {
  // ========== 终态标识 ==========
  status:             "success" | "failed" | "rollback" | "awaiting_human" | "blocked";

  // ========== 版本管理 ==========
  git_commit_id:      string | null;   // 落地成功的 commit ID;回滚/失败为 null
  before_hash:        string | null;   // 修改前 SHA-256(便于审计回溯)
  after_hash:         string | null;   // 修改后 SHA-256(便于审计回溯)

  // ========== L2 沙盒指标 ==========
  sandbox_metrics: {
    error_rate:             number;     // 沙盒内错误率(0-1)
    p95_latency_ms:         number;     // P95 耗时
    regression_pass_rate:   number;     // 回归套件通过率(0-1)
  } | null;

  // ========== L3 影子观测指标 ==========
  shadow_metrics: {
    error_rate:             number;
    p95_latency_ms:         number;
    shadow_match_rate:      number;     // 影子流量与主流量结果一致率(0-1)
    duration_ms:            number;     // 实际观测时长(ms)
  } | null;

  // ========== 回滚相关 ==========
  rollback_flag:       boolean;        // 是否发生过回滚
  rollback_reason:     string | null;  // 回滚原因(可机读的简短说明)

  // ========== 越权防护 ==========
  core_body_touched:   boolean;        // 必须永远为 false;executor 越权即触发 core_body_touched 拦截

  // ========== Archive 唤醒专用 ==========
  wakeup_kind:                "none" | "archive";
  lock_duration_days:         number | null;  // Archive 唤醒后锁定天数
                                                // 由 {rules.archive_wakeup.post_wakeup_lock_days} 注入

  // ========== 链路追踪 ==========
  trace_id:           string;          // 与 task_id 一致或独立追踪 ID

  // ========== 元数据 ==========
  author:             "executor";
}
```

### 5.1 字段逐项

| 字段 | 类型 | 必填 | 写入时机 | 读取方 | 字段语义 / 阈值引用 |
|------|------|------|----------|--------|---------------------|
| `status` | `enum["success","failed","rollback","awaiting_human","blocked"]` | 是 | executor 终态写入 | auditor / monitor | 五选一;`success` → 触发 `task_status` 转 `finished`;`rollback` → 转 `rollback`;`awaiting_human` 仅 L4;`blocked` 用于跨 Agent 阻塞(见 MESSAGE-BUS §7 异常流) |
| `git_commit_id` | `string \| null` | 是(成功落地必填) | executor `git commit` 后 | auditor / 人工 | 落地成功后填 commit SHA 短码;回滚/失败为 `null` |
| `before_hash` | `string \| null` | 是 | executor apply 前 | auditor | 修改前 Skill 文件 SHA-256 |
| `after_hash` | `string \| null` | 是(executor apply 后) | executor apply 后 | auditor | 修改后 Skill 文件 SHA-256 |
| `sandbox_metrics` | `object \| null` | L2 必填,其他为 `null` | L2 沙盒回归测试后 | auditor | 沙盒内 3 项指标;阈值由 judge 在 `JudgeResult.verification.thresholds` 中预先下发 |
| `shadow_metrics` | `object \| null` | L3 必填,其他为 `null` | L3 `observing → finished/rollback` 时 | auditor | 影子观测 4 项指标;`duration_ms` 实际值与 `observe_window.duration_ms` 应一致 |
| `rollback_flag` | `bool` | 是 | executor 终态 | auditor | `true` = 本任务发生过回滚(部分回滚或全量回滚) |
| `rollback_reason` | `string \| null` | 是(`rollback_flag=true` 时必填) | executor 回滚时 | auditor / 知识库 | 可机读的简短原因,如 `sandbox_regression_fail`, `l3_metric_breach:p95_latency_ms_max` |
| `core_body_touched` | `bool` | 是 | executor apply 后 | auditor | **必须永远为 `false`**;executor 越权改 `core_body` 时此字段为 `true`,由 auditor 立即触发 `core_body_touched` 强制回滚 + 告警 |
| `wakeup_kind` | `enum["none","archive"]` | 是 | executor 终态 | auditor | Archive 唤醒路径填 `"archive"`;常规路径填 `"none"` |
| `lock_duration_days` | `number \| null` | archive 唤醒路径必填 | executor 唤醒完成后 | bus / judge(后续任务拦截) | 锁定进化窗口(由 `{rules.archive_wakeup.post_wakeup_lock_days}` 注入;body 内不硬编码);`wakeup_kind="none"` 时为 `null` |
| `trace_id` | `string` | 是 | executor 启动执行时 | auditor | 链路追踪 ID;与 `task_id` 一致或单独生成 |
| `author` | `"executor"` | 是 | executor 写入 | auditor | 审计留痕;`execute_result` 模块固定标识 |

---

## 6. `audit_record` 模块 — Append-Only, 全部 Agent 追加

```typescript
interface AuditRecord {
  stage:     string;        // init / analyze / judge / execute / observe / audit / archive / freeze / ...
  time:      string;        // ISO8601
  status:    string;        // 流转到的状态(task_status 当前值)
  operator:  Operator;      // 写入方身份
  note:      string | null; // 可机读的简短说明
}

type Operator =
  | "monitor_agent"
  | "analyze_agent"     // 注: production-spec 11.3 / MESSAGE-BUS.md §6.2 / §7.1 沿用此拼写(单数 + 后缀);
  | "judge_agent"       //       与 §2-§5 各模块的 author 字段("monitor"/"analyzer"/"judge"/"executor"/"auditor")是不同维度
  | "execute_agent"     //       — author 标识"是哪个 agent 写入了此模块";operator 标识"此状态变更由谁发起"。
  | "audit_agent"       //       L4 人工通道用 "human"。
  | "human";
```

### 6.1 字段逐项

| 字段 | 类型 | 必填 | 写入时机 | 读取方 | 字段语义 |
|------|------|------|----------|--------|----------|
| `stage` | `string` | 是 | bus 内部每次 `update_task_stage()` / `archive_task()` / `freeze_all()` 时自动追加 | auditor | 状态变更事件名;典型值:`init` / `analyze` / `judge` / `execute` / `observe` / `audit` / `archive` / `freeze` |
| `time` | `string` (ISO8601) | 是 | bus 内部追加时 | auditor | 事件时刻 |
| `status` | `string` | 是 | bus 内部追加时(写入 `task_status` 当前值) | auditor | 流转到的状态名(11 个值之一,与 §1.3 一致) |
| `operator` | `enum` | 是 | 调用方在 `update_task_stage(operator=...)` 中显式提供 | auditor | 写入方身份;`human` 标识 L4 人工通道放行 / 驳回 |
| `note` | `string \| null` | 否 | 调用方在 `update_task_stage()` 中可选提供 | auditor | 可机读的简短说明,如 `quota_exceeded`, `circuit_breaker_triggered`, `l3_metric_breach:p95_latency_ms`;允许 `null`(仅时间戳留痕) |

### 6.2 追加约束

- **append-only**: bus 内部 `audit_record.append()` 仅追加,禁止覆盖 / 删除 / 改写历史记录。
- **自动追加时机**: 任何 `update_task_stage()` / `archive_task()` / `freeze_all()` 调用都会自动追加一条记录,无需调用方手动构造 — 调用方只需提供 `operator` + 可选 `note`。
- **`init` 记录**: 由 bus 在 `create_task()` 时强制写入首条 `stage="init", status="pending", operator="monitor_agent"`。

---

## 7. `task_status` 字段特殊约束

### 7.1 11 个状态值(与 `MESSAGE-BUS.md §3.1` 严格一致)

```
pending / analyzing / planned / judging / executing / observing /
pending_approve / finished / rejected / rollback / archived
```

> **本文件不二次列举字段定义或允许值集合**;一切以 `MESSAGE-BUS.md §3.1` 为唯一权威。本节仅复述枚举值,并强制约束下游使用方不得改字段名 / 拼写 / 大小写。

### 7.2 合法转换表(引用,不复制定义)

合法转换表完整内容见 `MESSAGE-BUS.md §3.2`;本文件仅列简短视图,供查阅:

| 当前 | 合法下一态 |
|------|-----------|
| `pending` | `analyzing` / `rejected` |
| `analyzing` | `planned` / `rejected` |
| `planned` | `judging` / `rejected` |
| `judging` | `executing` / `pending_approve` / `rejected` |
| `executing` | `observing` / `finished` / `rollback` |
| `observing` | `finished` / `rollback` |
| `pending_approve` | `executing` / `rejected` |
| `finished` | `archived` |
| `rejected` | `archived` |
| `rollback` | `archived` |
| `archived` | (终态,无 outbound) |

### 7.3 bus 强约束

- 任何 agent 写入模块数据时,只能把 `task_status` 转到上表允许的状态。
- **违规由 bus 抛 `RuntimeError` 拦截**(详见 `MESSAGE-BUS.md §6.1` 中 `update_task_stage` 入口校验)。
- **禁止跳步**:如 `pending` → `judging` 必须经 `analyzing` / `planned` 两步。
- **禁止反向**:如 `finished` → `executing` 必须新建任务号。
- **`archived` 是唯一终态**:本表不写出任何 outbound 转换。

---

## 8. 模块间引用关系

### 8.1 模块所有权(写入方唯一,读取方多)

| # | 模块 | 写入方(唯一) | 读取方 | 关键约束 |
|---|------|--------------|--------|----------|
| 1 | `context` | **monitor** | analyzer(必读) / judge(必读) / auditor(旁路) | monitor 在 `create_task()` 入参 `context` 中一次性写入 |
| 2 | `change_plan` | **analyzer** | judge(必读) / executor(L3 需要 `modify_path`) / auditor(旁路) | analyzer 在 `pending → analyzing → planned` 两步中增量追加 |
| 3 | `judge_result` | **judge** | executor(必读) / analyzer(驳回包回退) / auditor(旁路) | judge 在 `planned → judging` 终态时一次写入完整 16 字段(12 核心 + 4 新增) |
| 4 | `execute_result` | **executor** | auditor(必读) / monitor(`update_task_stage` 索引) | executor 在 `executing → finished/rollback/observing` 时增量追加 |
| 5 | `audit_record` | **bus 内部自动追加** | auditor(必读) / 人工审计 | bus 在每次 `update_task_stage()` / `archive_task()` / `freeze_all()` 时自动追加一条;**不允许任何 agent 直接调 `audit_record.append()`** |
| 6 | `task_status` | **bus 内部维护** | 全部 agent | bus 在 `update_task_stage()` 入口校验后覆写;agent 不得直接修改 |

### 8.2 单向数据流不变量

```
monitor ──▶ analyzer ──▶ judge ──▶ executor ──▶ (auditor 旁路留痕)
   │            │            │           │
   ▼            ▼            ▼           ▼
context    change_plan   judge_result  execute_result
                                              │
                                              ▼
                                       audit_record (bus 自动追加)
```

- **下游只能读上游 + 追加自身字段**: `update_task_stage(stage, stage_data, ...)` 用 `dict.update()` 增量合并,禁止 `dict.clear() / dict.replace()`。
- **跨模块越权即宪法违规**: executor 改 `change_plan` / judge 改 `context` / analyzer 改 `judge_result` 均视为「篡改上游历史」,bus 层不强制拦截(由审计层 + 5 Agent 系统提示词约束)。
- **历史字段一律保留**: 同一 agent 不同步数的多次写入采用增量合并;`update_task_stage` 是唯一允许的修改接口。

### 8.3 与其他文档的引用边界

| 文档 | 承载范围 | 本文件与之关系 |
|------|----------|----------------|
| `MESSAGE-BUS.md` | 状态机 / 6 模块清单 / 配额 / 接口签名 / 队列调度 | 本文件 §1-§7 字段定义与 §7 状态枚举值必须与之对齐 |
| `JudgeResult.schema.md` | `judge_result` 模块的 12 核心字段 | 本文件 §4.1 12 字段以 schema 为唯一权威,字段名 / 类型 / 必填性不得改动 |
| `RULE-FILE-CONVENTION.md` | rules.json 物理位置 + 字段清单 + 三种合法引用方式 | 本文件所有数字阈值字段必须以 `{rules.X.Y}` 形式引用,body 内不二次硬编码 |
| `WORKFLOW.md` | 5 Agent 编排流 + Archive 唤醒子通道 + 驳回流 + 冻结流 | 本文件 §2.1 `trigger_source` / §4.2 `wakeup_kind` / §5.1 `wakeup_kind` / §5.1 `lock_duration_days` 与 WORKFLOW.md §4 对齐 |

---

## 9. 与 `JudgeResult.schema.md` 的关系

### 9.1 超集 / 子集边界

**`judge_result` 模块是 `JudgeResult.schema.md §2` 12 字段的严格超集**。

- **12 核心字段**: `version` / `task_id` / `timestamp` / `skill_id` / `section` / `level` / `action` / `patch_ref` / `verification` / `judge_ref` / `status` / `reject_reason`
  - 字段名 / 字段类型 / 字段必填性 / 字段语义 **完全沿用** `JudgeResult.schema.md §2`,**任何人 / 任何 agent 不得在本工作流中临时改字段名**。
  - `ActionSpec` / `PatchRef` / `Verification` / `RejectReason` 子结构定义在 `JudgeResult.schema.md §2.1 - §2.4`,本文件不二次定义。
- **4 个新增字段**: `execution_mode` / `observe_window` / `is_archive_wakeup` / `wakeup_kind`
  - 仅在 `judge_result` 模块中存在,schema 不感知;schema 升级时无须同步。
  - 4 字段均为**可选/条件必填**语义(详见 §4.2 表):
    - `execution_mode`:**必填**;L3 必为 `async_observe`,其他 level 为 `sync`。
    - `observe_window`:**L3 必填,其他为 `null`**。
    - `is_archive_wakeup`:**必填**;Archive 唤醒路径为 `true`,常规路径为 `false`。
    - `wakeup_kind`:**必填**;Archive 唤醒路径为 `"archive"`,常规路径为 `"none"`(注:schema 子结构中无 `null` 值,但本文件允许 `null` 用于历史兼容)。

### 9.2 修改门槛

- **改 12 核心字段**: 等同于修改宪法。**必须**升级 `JudgeResult.schema.md` 的 MAJOR 版本号 + 5 Agent 同步审查 + 48h 冷静期 + ≥ 1 周灰度期(详见 `JudgeResult.schema.md §5.2` / `MESSAGE-BUS.md §10`)。
- **加新可选字段(类似本文件 §4.2 的 4 字段)**: MINOR 升级。仅本文件升级 MAJOR.MINOR.PATCH,无须触发 5 Agent 全量审查,但需在 `CHANGELOG.md` 留痕 + 给所有消费方 ≥ 1 周兼容窗口。

### 9.3 一处例外:`author` 字段

`judge_result` 模块在 12 核心字段外显式增加一个 **`author: "judge"`** 元数据字段(类似 §2-§5 各模块的 `author` 约定),与 `JudgeResult.schema.md` 不冲突 — schema 关注的是 `judge → executor` 业务契约,`author` 是 `TASK-MESSAGE-SCHEMA` 模块层元数据约定,审计层依赖它做留痕。

### 9.4 升级路径示例

假设未来需要在 `judge_result` 模块新增 `execution_trace_id: string` 字段:

1. **MAJOR / MINOR 判定**: 若为可选字段 → MINOR;若为必填字段 → MAJOR。
2. **MINOR 升级**:
   - 本文件 §4.1 + §4.2 加字段定义
   - `CHANGELOG.md` 写变更单 + 兼容窗口期 ≥ 1 周
   - executor / auditor 在窗口期内接受新旧两种 schema(老字段缺省视为 `null`)
3. **MAJOR 升级**:
   - 同步升级 `JudgeResult.schema.md` MAJOR 版本号
   - 触发 5 Agent 同步审查 + 48h 冷静期
   - 旧 `JudgeResult` 兼容窗口期 ≥ 1 周,过期后强制 `schema_violation` 驳回

---

## 10. 版本与变更流程

### 10.1 semver 规则

- **MAJOR(不兼容)**:
  - 12 核心字段重命名 / 删除 / 类型变更 / 必填性变更
  - `task_status` 11 状态枚举值新增 / 重命名 / 删除(应同步升级 `MESSAGE-BUS.md §3`)
  - 模块所有权变更(如 `context` 改由 analyzer 写入)
- **MINOR(兼容)**:
  - 6 模块任一模块新增可选字段(如本文件 §4.2 4 字段)
  - 11 状态枚举值尾部追加(不允许重新编号)
- **PATCH**: 仅文档 / 注释 / 示例修订。

### 10.2 修改流程(等同修改宪法)

1. **提起变更单**: 在 `~/.mavis/agents/skill-evolution-shared/CHANGELOG.md` 中写明变更动机、影响面、迁移路径。
2. **触发 5 Agent 同步审查**: 调用 `skill-evolution-auditor` 召集 5 Agent 同步 patch `agent.md`(替换字段名 + 替换示例值)。
3. **冻结窗口**: 变更单从起到落地,至少保留 **48 小时**冷静期,期间任何 agent 不得引用未发布的草案字段。
4. **生效发布**: 所有 5 Agent `agent.md` 更新完成 + rules.json `version` 同步升级 + 旧 `Task` 兼容窗口期 ≥ 1 周。
5. **审计留档**: `skill-evolution-auditor` 写入全链路升级报告。

### 10.3 与其他配套文档的同步

| 文档 | 触发本文件 MAJOR 升级的情形 |
|------|------------------------------|
| `MESSAGE-BUS.md` | 11 状态枚举值变更 / 6 模块所有权变更 / 接口签名变更 |
| `JudgeResult.schema.md` | `judge_result` 12 核心字段中任一字段重命名 / 删除 / 类型变更 / 必填性变更 |
| `RULE-FILE-CONVENTION.md` | rules.json 字段路径重命名(影响本文件所有 `{rules.X.Y}` 占位符) |
| `WORKFLOW.md` | 5 Agent 编排流变更 / Archive 唤醒子通道变更 / `trigger_source` / `wakeup_kind` 枚举值变更 |

---


---

## §X task_status.thread_id 字段（Phase B2 · Run/Trace/Thread 三级评测）

> 跨越单次 task 的"业务线索"概念，把多次相关 task 串联做 thread-level 评测。

### §X.0 三级评测分工

- **Run-level**：单次任务的整体成功/失败计数（Monitor 已部分实现 → `weekly_iteration_quota`）
- **Trace-level**：单次执行过程的步骤序列（Executor 已部分实现 → 结构化执行日志）
- **Thread-level**：跨 task 的上下文一致性（**本节新增**）

### §X.1 thread_id 字段

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `task_status.thread_id` | string (UUID v4) | 否 | 把多个 task 关联到同一业务线索（如「修复 SkillX 的 L1 错误」）|

`thread_id` 由 orchestrator 或发起方在 task 创建时分配。格式：标准 UUID v4，含连字符，如 `f47ac10b-58cc-4372-a567-0e02b2c3d479`。

**默认行为：** `thread_id` 缺省 → task 是独立无关联。

### §X.2 thread 生命周期

```
thread_created → task_1_start → task_1_finish → task_2_start → ... → thread_complete
   (orchestrator / 发起方)      (bus 自动归档)
```

`thread_complete` 触发条件：

1. orchestrator 显式调用 `bus.complete_thread(thread_id)`
2. **或** 距 thread 内最后一个 task 完成超过 `rules.b2.thread_idle_timeout_hours`（默认 168h = 7 天）后自动归档

### §X.3 thread 评测指标（Auditor 每周生成）

| 指标 | 计算 | 物理意义 |
|---|---|---|
| `thread_completion_rate` | `done_count / task_count` | thread 内任务通过率 |
| `thread_avg_duration_sec` | `avg(task.duration_sec)` | 单 task 平均耗时 |
| `thread_consistency_score` | 经 4-cadence 反馈飞轮加权 | 跨 task 决策一致性 |
| `thread_regression_events` | `count(archive_wakeup)` | thread 内紧急唤醒次数（异常信号）|

### §X.4 thread 与 single-Skill 串行的协同

`MESSAGE-BUS §2` 硬约束 #1：单 Skill 串行。`thread` 不打破这条——thread 内 task 默认串行。

**例外：** `thread_id` 显式声明 `parallel_within_thread=true` 时，bus 允许 thread 内 ≤ `quota.max_concurrent` 的并发 task（默认 3）。此例外仅对 L1/L2 适用，L3/L4 仍串行。

### §X.5 与 Permission Matrix 的协同

跨 thread 的 agent 通讯走 `PERMISSION_MATRIX[actor, target]`，不引入新权限路径。thread 仅作关联标识，不改变 D/S/A/N 等级。

---

> 本文件是契约层,**不是**实现层。具体 Python 实现详见 `~/.mavis/agents/skill-evolution-shared/message_bus.py`。