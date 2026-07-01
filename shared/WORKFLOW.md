# 工作流文档 — 5 Agent 编排流 / 顶层触发 / 异常流

> **状态**: 草案 v1.0.0
> **适用版本**: 与 `JudgeResult.schema.md` v1.0.0 + `RULE-FILE-CONVENTION.md` v1.0.0 配套
> **本文档目标**: 解决 5 Agent 体系当前最大的「无 orchestrator」问题——明确「谁触发 monitor」「主链路如何跑通」「异常流如何处置」。

---

## 0. 契约与权威文档

本文档与 `~/.mavis/agents/skill-evolution-shared/MESSAGE-BUS.md` 共同构成系统运行时约束。

本文档引用 `~/.mavis/agents/skill-evolution-shared/TASK-MESSAGE-SCHEMA.md` 的 6 模块字段定义。

所有阈值以 `~/.mavis/agents/skill-evolution-shared/RULE-FILE-CONVENTION.md` 指定的 rules.json 为准。

---

## 1. 顶层触发：谁来调用 `skill-evolution-monitor`？

### 1.1 现实约束

- 当前 Mavis 体系**没有**一个专门的 `skill-evolution-orchestrator` agent。
- 主链路「monitor → analyzer → judge → executor」是**串行依赖**，任意上游未完成时下游无活可干。
- monitor 又是**全流程的唯一触发起点**——没有上层调度，monitor 永远不会被唤醒，整条流水线空转。

### 1.2 当前约定（最小可用方案）

> **现阶段由 Mavis 顶层路由（`mavis` 自身）承担「orchestrator」职责，未来可拆出独立 agent。**

具体三种触发方式，**任选其一即可**：

1. **Cron 定时触发**（推荐——日常监测）
   - 通过 `mavis cron self skill-evolution-monitor --every 1d --prompt "<触发语>"` 建立周期任务。
   - 频率建议：每日 1 次（与「按自然周统计」不冲突——monitor 自身维护周累计计数器）。
   - 触发语示例：`"运行一次 skill-evolution-monitor 常规扫描, 输出 EvolveContext 或保持静默"`。

2. **显式 plan 任务触发**（推荐——故障响应）
   - 用户或 PM agent 通过 `mavis team plan` 创建一次性计划，把 monitor 作为第一阶段任务。
   - 适用场景：用户报告某 Skill 异常、希望立刻走一次完整诊断。

3. **Archive 紧急唤醒**（特殊——见 §4）
   - 不走 monitor 直接发起；而是 monitor 在常规扫描中**自检发现** archive 异常时，**主动投递** `archive_wakeup_application` 给 judge（详见 §4）。

### 1.3 未来扩展点

> **未来若要做强自治，应引入 `skill-evolution-orchestrator` agent**——专门负责：
> - 维护 5 Agent 健康度表（谁在线、谁掉线、谁卡死）
> - 串行 / 并行调度 monitor 的触发（按 Skill 错峰扫描）
> - 全局配额台账的最终归口（避免 monitor 与 judge 各持一份导致漂移）
> - 长期记忆与跨任务学习
>
> **本文档不实现 orchestrator**——只留出扩展位，标记为「未来可拆出独立 agent」。

---

## 2. 主链路：monitor → analyzer → judge → executor

### 2.1 流程图（mermaid）

```mermaid
flowchart TD
    Trigger([Mavis 顶层路由 / cron / 显式 plan]) -->|调用| Monitor
    Monitor[skill-evolution-monitor<br/>统计指标, 计算疼痛触发] -->|EvolveContext| Bus1[(消息总线)]
    Bus1 -->|拉取| Analyzer
    Analyzer[skill-evolution-analyzer<br/>四类根因分类 + 起草 ChangePlan] -->|ChangePlan + .patch + manifest| Bus2[(消息总线)]
    Bus2 -->|拉取| Judge
    Judge{skill-evolution-judge<br/>七重审核}
    Judge -->|approved: true| Bus3[(消息总线)]
    Judge -->|approved: false| BusReject[(消息总线)]
    Bus3 -->|拉取| Executor
    Executor[skill-evolution-executor<br/>L1/L2/L3/L4 分级执行] -->|执行结果| Bus4[(消息总线)]
    Bus4 --> Auditor
    BusReject --> Auditor
    Bus1 -.审计旁路.-> Auditor
    Bus2 -.审计旁路.-> Auditor
    Auditor[skill-evolution-auditor<br/>全链路留痕 / 巡检 / 止损] --> Archive[(共享知识库)]
    Auditor -->|止损时| Freeze{冻结全局?}
    Freeze -->|是| Manual[仅保留人工通道]
    Freeze -->|否| Continue[等待下一周期]
```

### 2.2 流程图（ASCII 备查）

```
[mavis / cron / plan] ──调用──▶ monitor
                                       │
                                       │ 投递 EvolveContext
                                       ▼
                                  [消息总线]
                                       │
                                       │ 拉取
                                       ▼
                                    analyzer
                                       │
                                       │ 投递 ChangePlan + .patch + manifest
                                       ▼
                                  [消息总线]
                                       │
                                       │ 拉取
                                       ▼
                                    judge (七重审核)
                                    /                \
                              全部通过                任意不通过
                                 │                      │
                                 │ JudgeResult.approved│ JudgeResult.rejected
                                 ▼                      ▼
                          [消息总线]              [消息总线]
                                 │                      │
                                 │ 拉取                │ 通知 auditor + 退回 analyzer
                                 ▼                      │
                              executor                  │
                                 │                      │
                                 │ 执行结果             │
                                 ▼                      │
                          [消息总线] ◀──────────────────┘
                                 │
                                 ▼
                              auditor (全链路留痕)
```

### 2.3 节点契约（与 schema 的对应关系）

| 节点 | 输入契约 | 输出契约 | 必读文档 |
|------|----------|----------|----------|
| monitor | 原始日志 / 历史台账 | `EvolveContext` 数据包 | RULE-FILE-CONVENTION.md §3 pain.* |
| analyzer | `EvolveContext` | `ChangePlan` + `.patch` + `manifest.md` | RULE-FILE-CONVENTION.md §3 skill_permission.* |
| judge | `ChangePlan` + `.patch` + `manifest.md` | `JudgeResult` (status: approved/rejected) | JudgeResult.schema.md + RULE-FILE-CONVENTION.md 全部 |
| executor | `JudgeResult` (status: approved) | 执行结果 + Git 快照 | JudgeResult.schema.md §4.1-4.3 + RULE-FILE-CONVENTION.md §3 l3_canary.* |
| auditor | 全部 Agent 输出 | 审计报告 / 止损指令 / 知识库更新 | RULE-FILE-CONVENTION.md §3 stop_loss.* |

---

## 3. 审计旁路：auditor 的被动归集

> **核心原则**：auditor **不发起任务、不阻塞主链路、不向上游回写**。

### 3.1 旁路归集方式

- monitor 投递 EvolveContext → auditor 镜像读，写入「本周期 ① 触发」记录
- analyzer 投递 ChangePlan → auditor 镜像读，写入「本周期 ② 分析」记录
- judge 投递 JudgeResult（approved） → auditor 镜像读，写入「本周期 ③ 判决-放行」记录
- judge 投递 JudgeResult（rejected） → auditor 镜像读，写入「本周期 ③ 判决-驳回」记录
- executor 投递执行结果 → auditor 镜像读，写入「本周期 ④ 执行」记录

### 3.2 旁路不做什么

- ❌ 不向 monitor / analyzer / judge / executor 主动派任务
- ❌ 不干涉主链路任何节点的产出
- ❌ 不修改任何 Agent 的 `EvolveContext` / `ChangePlan` / `JudgeResult`
- ❌ 不替 executor 决策「指标是否达标」（这是 executor 自己的事）
- ❌ 不替 judge 改判（这是 judge 自己的事）

> **唯一例外**：当 §6 止损流触发时，auditor 有权下发「全局冻结」指令——这是「止损」权，不是「业务干预」权。

---

## 4. Archive 紧急唤醒特例

> **适用场景**：归档级（archive）技能出现异常，需要一次性提级修复后重新归档。

### 4.1 触发

- **由 monitor 监测发现**：
  - archive 技能连续失败率 ≥ 25%（`rules.json` → `archive_wakeup.archive_failure_rate`）
  - 异常持续时长 ≥ 2 小时（`archive_wakeup.archive_duration_hours`）
  - 两项**同时**满足 → monitor 投递 `archive_wakeup_application` 给 judge。

### 4.2 流程图

```
monitor ──┐
          │ 自检发现 archive 异常
          │ (连续失败率 ≥ 25% 且 持续 ≥ 2h)
          ▼
    投递 archive_wakeup_application ──▶ judge
                                              │
                                              │ 走「特殊指令路径」签发
                                              │ JudgeResult.level = L1
                                              │ JudgeResult.action.kind = "param_update"
                                              │ JudgeResult.skill_level = "tool_temp" (临时)
                                              ▼
                                        投递 JudgeResult ──▶ executor
                                                                │
                                                                │ 走 archive_wakeup 专属通道
                                                                │ (与常规 L1 路径**隔离**)
                                                                ▼
                                                          1. 临时提级为 tool_temp
                                                          2. 一次性 L1 参数修复
                                                          3. 验证生效
                                                               (错误率回落, 连续失败率 ≤ 阈值)
                                                          4. 自动降回 archive 等级
                                                          5. 锁定进化 1 个月
                                                             (post_wakeup_lock_days = 30)
                                                                │
                                                                ▼
                                                          写入执行日志 + 通知 auditor
```

### 4.3 关键约束

- **不走常规 L1 路径**：archive 唤醒有专属通道，避免「正常 L1 修复」误改了 archive 技能的主体结构。
- **「临时提级 → 降回」必须成对出现**：executor 不得只提级不降回、也不得在锁定窗口外再次执行唤醒。
- **锁定窗口刚性**：30 天内任何针对该 Skill 的进化指令（无论 L1/L2/L3/L4）一律 `reject_reason.failed_check = "archive_locked"` 驳回。
- **judge 路径标识**：archive 唤醒的 `JudgeResult` 必须显式带 `"wakeup_kind": "archive"` 字段（非本 schema 必填字段，是本场景扩展——见 §7）。

### 4.4 与「驳回流」的区别

| 维度 | Archive 唤醒 | 驳回流 |
|------|--------------|--------|
| 触发方 | monitor 自检 | judge 七重审核任意一项不通过 |
| judge 产出 | approved + wakeup_kind=archive | rejected + reject_reason 三件套 |
| 走 executor 的路径 | 专属通道（不走常规 L1） | 不走 executor（直接退回 analyzer） |
| 锁定效应 | 唤醒后锁定 30 天 | 无 |

---

## 5. 驳回流

### 5.1 触发条件

judge 七重审核任意一项不通过：
- pain_trigger / skill_permission / global_quota / level_judgment / l1_param_delta / l3_admission / circuit_breaker
- 或 schema_violation（ChangePlan 字段缺失/类型错误）

### 5.2 流程

```
judge 审核 ──▶ 任意一项不通过
                     │
                     ├─▶ ① 写回消息总线
                     │   JudgeResult.status = "rejected"
                     │   JudgeResult.reject_reason = { failed_check, evidence, remediation }
                     │
                     ├─▶ ② 通知 auditor 留档
                     │   auditor 写入「本周期 ③ 判决-驳回」记录
                     │
                     └─▶ ③ ChangePlan 回退给 analyzer 重审
                         (同一个 .patch + manifest.md 一起退回)
                         analyzer 收到后退回第 1 步「输入校验」
```

### 5.3 关键约束

- **驳回时不再继续审剩余项**（按 judge 现有规则「严格串行」+「不部分通过」）——避免「审了又不认」的语义泄漏。
- **驳回时不得产出 `executionMode` 字段**（按 judge 现有规则）——避免下游误执行。
- **`remediation` 字段必须可机读**：例如 `wait_quota_reset:2026-06-30T00:00:00Z` / `reduce_param_delta_below_50pct` / `request_higher_skill_permission`。禁用「不符合规范」「需要再看看」这类无信息量措辞。

### 5.4 与「正常放行」的对比

| 维度 | 放行 | 驳回 |
|------|------|------|
| `JudgeResult.status` | `"approved"` | `"rejected"` |
| `JudgeResult.action` | 必填，按 level 完整 | 必填（保留原方案） |
| `JudgeResult.reject_reason` | **null** | **三件齐全** |
| 下一棒 | executor | analyzer（退回重审） + auditor（留档） |
| 配额是否消耗 | 计入（周迭代 / 月跨技能） | **不计入**（未通过不算一次迭代） |

> **配额不消耗是当前 judge 现有规则的隐含语义**——`rejected` 不是「失败」而是「未通过」，不算「进化」。本工作流文档显式声明此约定，避免 auditor 误统计。

---

## 6. 冻结流：auditor 触发的 ROI 硬止损

### 6.1 触发条件（按自然季度统计）

满足**任一**条件即触发：

1. 季度内自动进化引发 **≥ 3 次**非预期回滚
   - `rules.json.stop_loss.quarterly_rollback_threshold`
2. 出现 **1 次**持续 **5 分钟以上**的 P0 级可用性事故
   - `rules.json.stop_loss.p0_minutes_threshold`

### 6.2 流程

```
auditor 季度统计 ──▶ 任一止损条件触发
                              │
                              ├─▶ ① 立即下发「全局冻结」指令
                              │   (保留人工通道)
                              │
                              ├─▶ ② 生成止损事件报告
                              │   (含触发条件、累计指标、涉及任务清单)
                              │
                              ├─▶ ③ 推送人工通知
                              │   (Feishu / Lark / 邮件, 视用户配置)
                              │
                              └─▶ ④ 进入「冻结」状态
                                  全自动进化能力关闭
                                  人工通道保留
                                  人工复盘整改 → auditor 复审 → 解冻
```

### 6.3 冻结期间的硬约束

- ❌ monitor 不再投递 `EvolveContext`（即便疼痛触发条件满足）
- ❌ judge 不再审核 `ChangePlan`（即便已接收）
- ❌ executor 不再执行任何 `JudgeResult`（包括 archive 唤醒）
- ✅ 人工通道保留：人工可手动执行任意 level 的修复，但 executor 必须记录「人工执行」标识
- ✅ auditor 持续运行（巡检 + 告警 + 季度计数器维护）

### 6.4 解冻流程

1. 人工完成复盘整改，写入复盘报告
2. auditor 复审报告 + 检查整改项落实情况
3. auditor 下发解冻指令（写入审计报告）
4. judge 重新加载 rules.json + 重新校验 → 通过后恢复全自动能力
5. 季度计数器重置

---

## 7. 未来扩展点

> **本节内容不实现，仅文档化「未来若做强自治应往哪里走」**。

### 7.1 强自治：拆出 `skill-evolution-orchestrator` agent

- **职责**：维护 5 Agent 健康度表 + 串行/并行调度 + 配额台账归口 + 长期记忆
- **触发点**：替代 §1 描述的 cron / 显式 plan 触发
- **依赖**：需要 Mavis 提供 agent 间状态共享 + 健康度上报机制
- **本文档位置**：§1.3 已留出扩展位(本节是其详细化);§8 / §9 落地后,orchestrator 的「串行 / 并行调度」可基于 `list_running_tasks_by_skill` + `can_start_new_execute` 接口实现(详见 §8.1 / §8.2)
- skill-evolution-orchestrator agent 的强自治(参见 §1.3)

### 7.2 规则下发通道

- **现状**：4 个非 judge agent 内联常量（详见 RULE-FILE-CONVENTION.md §2.1）
- **未来**：judge → 4-agent 通过消息总线 / HTTP 推规则视图（只读）
- **依赖**：Mavis 提供「agent 间共享只读缓存」机制

### 7.3 跨 Plan 知识库

- **现状**：每个 plan 各自维护 `workspace/`，跨 plan 知识共享靠人工搬运
- **未来**：在 `~/.mavis/agents/skill-evolution-shared/knowledge/` 建立 append-only 跨 plan 知识库，analyzer 检索时优先查这里
- **依赖**：Mavis 提供「跨 plan 共享存储」机制

### 7.4 灰度规则的「黄金指标」动态化

- **现状**：`rules.json.l3_canary.metrics` 写死 3 个指标
- **未来**：支持按 Skill 类别（解析类 / 生成类 / 转换类）动态配置指标集
- **依赖**：需要 Skill 元数据（分类标签）的统一管理

### 7.5 Archive 唤醒的「白名单 vs 黑名单」

- **现状**：所有 archive 技能在异常时都可被唤醒
- **未来**：维护 archive 唤醒白名单（明确允许的 archive 技能）+ 黑名单（明确禁止唤醒的 archive 技能）
- **依赖**：需要 Skill 治理数据

---

## 8. 并发与串行约束

> **本节定义 5 Agent 体系在共享消息总线（`MESSAGE-BUS.md`）上的并发与串行硬约束**。所有约束的实现层在 `~/.mavis/agents/skill-evolution-shared/message_bus.py`，本节仅文档化「谁必须校验什么」以及「违例后果是什么」。

### 8.1 单 Skill 串行

- **约束**：同一 `skill_id` 在 `running_status = {pending, analyzing, planned, judging, executing, observing}` 集合内只允许存在 **1 条**任务。
- **bus 接口**：`MessageBus.list_running_tasks_by_skill(skill_id)` 在 `create_task()` 入口被强制调用；命中非空时直接抛 `RuntimeError`，禁止并行创建（详见 `MESSAGE-BUS.md §6.1` 接口签名 + `§2` 约束 #1）。
- **涉及 agent**：
  - **monitor** — `create_task()` 之前由 bus 入口强制校验；monitor 端在 `context.current_quota` 写入后**不得**主动绕过；违例由 bus 抛 `RuntimeError`，monitor 必须等该 skill 当前任务推进到终态后再发起（不得自旋重试）。
  - **judge** — 间接校验（bus 入口）；同 skill 已有任务时，违规任务根本不会进入 `judging` 状态，judge 端无需额外处理。
- **引用**：`MESSAGE-BUS.md §2` 约束 #1 + `§6.1` `list_running_tasks_by_skill` 接口 + `TASK-MESSAGE-SCHEMA.md §1.2` `skill_id` 字段的串行约束。

### 8.2 全局并发限流

- **约束**：全局同时进入 `executing` 或 `observing` 状态的任务数 ≤ `max_concurrent`（默认取 `{rules.quota.weekly_iteration_quota}`，**body 内不得二次硬编码**）。
- **bus 接口**：`MessageBus.can_start_new_execute()` 在 judge 签发 `JudgeResult.status = "approved"` 转换 `task_status = "executing"` 前一刻被调用；返回 `False` 时 judge 端以 `failed_check = "global_quota"` 驳回（详见 `MESSAGE-BUS.md §6.1` 接口签名 + `§2` 约束 #2）。
- **数值注入**：`MessageBus(max_concurrent={rules.quota.weekly_iteration_quota})` 由 `MESSAGE-BUS.md §2` 注释 + `§6.1` 默认值说明强制约束；投产时必须从 `rules.json.quota.weekly_iteration_quota` 注入。
- **涉及 agent**：
  - **judge** — L1 / L2 / L3 放行前一刻必校验；`can_start_new_execute()` 返回 `False` 时，以 `rejected` + `reject_reason.failed_check = "global_quota"` 驳回，`remediation` 填 `wait_quota_reset:<ISO8601>`（详见 `RULE-FILE-CONVENTION.md §3` 配额字段）。
- **引用**：`MESSAGE-BUS.md §2` 约束 #2 + `§6.1` `can_start_new_execute` + `§6.1` `get_current_concurrent`。

### 8.3 FIFO 排队

- **约束**：新任务按 `create_time` 升序进入队列，先入先出；FIFO 是周 / 月配额统计正确的物理前提（顺序破坏将导致 `get_weekly_evolve_count()` / `get_monthly_cross_learn_count()` 错位）。
- **bus 实现**：`list_running_tasks()` 按 `create_time` 排序产出（详见 `MESSAGE-BUS.md §2` 约束 #3 + `§6.1` 接口语义）。
- **涉及 agent**：
  - **monitor** — 投递时无需额外操作；bus 内部按 `create_time` 排序。
  - **judge / executor** — 拉取任务时按 bus 排序结果顺序消费，**不得**私自调换顺序（顺序倒换等价于绕过 bus 强约束，审计层将标记为异常事件）。
- **引用**：`MESSAGE-BUS.md §2` 约束 #3 + `§6.1` `list_running_tasks` + `TASK-MESSAGE-SCHEMA.md §1.4` `create_time` 字段（不可变，FIFO 排序键）。

---

## 9. 异步观测模式

> **本节定义 L3 异步灰度的状态机扩展与并发语义**。L1 / L2 走同步串行模式（详见 `MESSAGE-BUS.md §8.1`）；L4 走人工审批模式（`MESSAGE-BUS.md §8.3`）；**L3 走异步观测模式，核心特征是「executing → observing 期间不阻塞主队列」**。

### 9.1 与同步模式的区别

- **同步模式（L1 / L2）**：全流程同步完成，`pending → analyzing → planned → judging → executing → finished`，中间不插入等待状态；并发槽占用时长 = L1 / L2 `apply` 实际秒数（典型秒级；body 内不硬编码具体秒数）。
- **异步观测模式（L3）**：judge 签发后，executor 启动影子流量后立即切到 `observing` 状态，期间**不阻塞主队列**，其他 monitor / analyzer / judge 任务可继续推进；并发槽占用时长 = `observe_window.duration_ms`（典型小时级，**body 内不硬编码**，由 `{rules.l3_canary.canary_duration_hours}` 决定）。
- **关键语义差异**：
  - 同步模式：`executing → finished` 单步切换；并发槽窗口极短。
  - 异步模式：`executing → observing → finished` 两步切换；并发槽窗口由「小时级」占满。
- **引用**：`MESSAGE-BUS.md §8.1` 同步串行模式 + `MESSAGE-BUS.md §8.2` 异步观测模式 + `RULE-FILE-CONVENTION.md §3` `l3_canary.*` 阈值字段。

### 9.2 异步模式下的状态机

- **完整路径**：`pending → analyzing → planned → judging → executing → observing → finished`（指标全部达标） / `observing → rollback`（任一指标越界）。
- **关键字段**（`TASK-MESSAGE-SCHEMA.md §4.2`）：
  - `judge_result.execution_mode = "async_observe"`（L3 必填；L1 / L2 / L4 均为 `"sync"`，详见 `TASK-MESSAGE-SCHEMA.md §4.2` `execution_mode` 字段）。
  - `judge_result.observe_window` 必填（L3 路径），`duration_ms` 默认 `{rules.l3_canary.canary_duration_hours * 3600 * 1000}`，`metrics` 默认 `{rules.l3_canary.metrics}`（详见 `TASK-MESSAGE-SCHEMA.md §4.2` `observe_window` 字段）。
- **终态判定**：
  - `observing → finished`：`execute_result.shadow_metrics` 中 4 项指标（`error_rate` / `p95_latency_ms` / `shadow_match_rate` / `duration_ms`，详见 `TASK-MESSAGE-SCHEMA.md §5.1` `shadow_metrics`）全部在 `verification.thresholds` 阈值内。
  - `observing → rollback`：任一指标越界；`execute_result.rollback_flag = true` + `execute_result.rollback_reason` 填可机读标签（如 `l3_metric_breach:p95_latency_ms_max`，详见 `TASK-MESSAGE-SCHEMA.md §5.1` `rollback_reason` 字段语义）。
- **引用**：`TASK-MESSAGE-SCHEMA.md §4.2` `execution_mode` / `observe_window` 字段 + `MESSAGE-BUS.md §3.2` 状态转换表 `executing → observing` + `observing → finished / rollback` 两行。

### 9.3 异步模式下的并发

- **关键约束**：`observing` 状态的任务**计入** `max_concurrent` 计数（`get_current_concurrent()` 同时累加 `executing` + `observing`）。
- **物理含义**：从 MESSAGE-BUS 角度，异步观测任务在整个观察窗口内持续占用并发槽。这意味着周 3 次配额（`{rules.quota.weekly_iteration_quota}`）中，**L3 任务占满时需等其完成**才能放行新任务。
- **调度建议**（不强制，仅为 orchestrator 实现时的参考）：
  - L3 任务应在周内靠后时段集中启动（避免占用大量并发槽拖慢 L1 / L2 同步迭代）。
  - judge 端在 `can_start_new_execute()` 返回 `False` 时，优先选择将 L1 / L2 放行、L3 排队等候（由 judge 端业务策略决定，bus 不强制）。
- **与 L1 / L2 的并发对比**：
  - L1 / L2：占用并发槽时长 = `apply` 实际秒数。
  - L3：占用并发槽时长 = `observe_window.duration_ms`，由 `{rules.l3_canary.canary_duration_hours}` 决定（body 内不硬编码）。
- **引用**：`MESSAGE-BUS.md §6.1` `get_current_concurrent` 返回值定义（同时含 `executing` + `observing`）+ `MESSAGE-BUS.md §2` 约束 #2 计数口径 + `MESSAGE-BUS.md §8.2` 异步模式「不阻塞主队列」表述的精确边界澄清。
