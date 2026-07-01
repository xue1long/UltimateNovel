# MESSAGE-BUS — 中心化消息总线契约

> **状态**: 草案 v1.0.0
> **生效前提**: 与 `JudgeResult.schema.md` v1.0.0 + `RULE-FILE-CONVENTION.md` v1.0.0 + `WORKFLOW.md` v1.0.0 一同落地。
> **本文件定义范围**: 消息总线对外**契约**（状态机 / 接口 / 配额 / 边界）。
> **物理字段细节**: 任务结构 6 模块的逐字段定义由 `TASK-MESSAGE-SCHEMA.md` 承载；本文件只规定模块清单 + 流转顺序。
> **参考实现**: 详见同目录 `message_bus.py`。

---

## 1. 定位（Why this document exists）

消息总线是 **5 个 Agent 之间唯一的通信载体**，是 `Skill Evolution Studio` 的核心中枢：

- **任务全生命周期管理** — 创建、状态更新、查询、归档
- **状态机调度** — 11 个状态的严格正向流转 / 队列推进
- **数据持久化** — 所有 Agent 产生的中间产物都落到总线
- **配额与限流** — 全局并发上限 / 周迭代配额 / 月跨技能配额 / 单技能熔断
- **异常重试与审计留痕** — 所有状态变更附带 `operator` + 时间戳 + 状态名

> **三权分立 + 单向数据流**架构的物理基础正是这条总线。没有总线，"monitor → analyzer → judge → executor → auditor" 五棒之间必然会出现点对点私通和反向篡改，所有宪法级约束会立即失守。

### 1.1 与既有文档的关系

| 文档 | 作用范围 | 与本文件关系 |
|------|---------|--------------|
| `JudgeResult.schema.md` | judge → executor 字段契约 | 本文件 §4 任务结构 6 模块中 `judge_result` 模块的字段定义详见 schema |
| `RULE-FILE-CONVENTION.md` | rules.json 物理位置 + 字段清单 | 本文件 §5 所有配额 / 熔断 / 阈值数字一律引用 rules.json，body 内不二次硬编码 |
| `WORKFLOW.md` | 5 Agent 编排流 + 异常流 | 本文件 §3 状态机的「谁发起转换」列与 §8 双模式流水线对齐 |
| `TASK-MESSAGE-SCHEMA.md` (待建) | 任务结构 6 模块的逐字段定义 | 本文件 §4 只列模块清单，详细字段由其承载 |

---

## 2. 核心约束（不可突破）

下列 6 条为宪法级硬约束，任何 Agent / 任何外部调用方均不得突破；总线的接口方法已在代码层面强制实现（详见 `message_bus.py`）：

| # | 约束 | 代码层强制点 | 违反后果 |
|---|------|-------------|----------|
| 1 | **单 Skill 串行** — 同一 skill 同一时间仅允许 1 条进行中任务 | `MessageBus.create_task()` 入口调 `list_running_tasks_by_skill()` 校验 | 抛 `RuntimeError`，禁止并行创建 |
| 2 | **全局并发限流** — `max_concurrent` 同时仅允许 `{max_concurrent}` 条任务进入 `executing / observing` 状态 | `MessageBus.can_start_new_execute()` 依据 `{max_concurrent}` | 返回 `False`，judge 端以配额拒绝驳回 |
| 3 | **FIFO 排队** — 新任务按 `create_time` 升序消费 | `list_running_tasks()` 按文件名 / `create_time` 排序产出 | 顺序破坏 = 配额统计错位 |
| 4 | **状态机严格正向流转** — 禁止跳步、禁止反向回退 | `MessageBus.allowed_status_flow` 表 + `update_task_stage` 入口校验 | 抛 `RuntimeError`，状态变更回滚 |
| 5 | **数据只读追加** — 下游只能读上游数据 + 追加自身字段，禁止覆盖上游历史 | `update_task_stage()` 用 `task[stage].update(stage_data)` 仅增量 | 任何覆盖行为必须显式声明新字段名 |
| 6 | **全局唯一 task_id** — 不允许 ID 重复 | `task_id = "evolve-<YYYYMMDD>-<uuid6>"` （bus 内部生成） | 持久化层自动覆盖冲突文件 = 数据丢失 |

> **`max_concurrent` 数值说明**：默认值为 `3`，与 `RULE-FILE-CONVENTION.md §3` 中 `quota.weekly_iteration_quota` 周迭代上限（示例值 `3`）匹配；**body 内不得硬编码具体数字**，由构造参数 `MessageBus(max_concurrent={rules.quota.weekly_iteration_quota})` 注入（详见 §6）。

---

## 3. 状态机

### 3.1 11 个状态

`pending` / `analyzing` / `planned` / `judging` / `executing` / `observing` / `pending_approve` / `finished` / `rejected` / `rollback` / `archived`

### 3.2 合法转换表（正向流转严格守此表）

| 当前状态 | 合法下一状态 | 谁发起转换 | 何时进入 | 何时退出 |
|----------|--------------|------------|----------|----------|
| `pending` | `analyzing` / `rejected` | analyzer / judge | monitor 投递 `EvolveContext` 后由 bus 创建任务（初始态） | analyzer 开始起草 ChangePlan；或 judge 在疼痛触发校验失败时驳回 |
| `analyzing` | `planned` / `rejected` | analyzer / judge | analyzer 从总线拉取任务进入解析 | analyzer 产出 `ChangePlan` 后写入总线；或 judge 在技能权限 / 风险等级预审时驳回 |
| `planned` | `judging` / `rejected` | judge | analyzer 完成 `planned` 状态写入 | judge 从总线拉取任务开始七重审核；或在归档锁定 / schema 违规时驳回 |
| `judging` | `executing` / `pending_approve` / `rejected` | judge | 任务被 judge 拉取进入审核 | 七重审核通过 → `executing`（L1/L2/L3 直发）；判 L4 → `pending_approve` 等待人工通道；任意一项不通过 → `rejected` |
| `executing` | `observing` / `finished` / `rollback` | executor | judge 签发 `JudgeResult.status = "approved"` 后 executor 从总线拉取 | L3 启动影子流量 → `observing`；L1/L2 落地成功 → `finished`；L1/L2 沙盒退化或 L2 测试失败 → `rollback` |
| `observing` | `finished` / `rollback` | executor | L3 进入 24h 灰度窗口 | 24h 后 verification 指标全部达标 → `finished`；任意指标越界 → `rollback` |
| `pending_approve` | `executing` / `rejected` | auditor / judge | judge 判 L4 后等待人工审批 | 人工通道确认 → executor 写 `executing`；人工驳回或长期未决 → `rejected` |
| `finished` | `archived` | bus 内部 | executor 完成落地 + 版本快照 + 指标回填 | bus 在配置周期内自动归档（如每日凌晨），或 auditor 触发归档 |
| `rejected` | `archived` | bus 内部 | judge 签发驳回，任务标记为未通过 | bus 在配置周期内自动归档 |
| `rollback` | `archived` | bus 内部 | executor 完成回滚 + 版本快照写入 | bus 在配置周期内自动归档 |
| `archived` | （终态） | — | — | 写入归档目录即结束，进入知识库供 analyzer 检索复用 |

> **状态机严格不变量**：
> - 禁止跳步（如 `pending` → `judging`，必须经 `analyzing` / `planned` 两步）
> - 禁止反向（如 `finished` → `executing`，必须新建任务号）
> - `archived` 是唯一终态，本表不写出任何 outbound 转换
> - 转换合法性由 `message_bus.py` 中 `self.allowed_status_flow` 表强制，转换触发由对应 Agent 通过 `update_task_stage(task_id, stage, stage_data, new_status, operator)` 入口发起

### 3.3 状态机流转（mermaid）

```mermaid
stateDiagram-v2
    [*] --> pending: monitor 投递 EvolveContext
    pending --> analyzing: analyzer
    pending --> rejected: judge
    analyzing --> planned: analyzer
    analyzing --> rejected: judge
    planned --> judging: judge
    planned --> rejected: judge
    judging --> executing: judge (L1/L2/L3)
    judging --> pending_approve: judge (L4)
    judging --> rejected: judge
    pending_approve --> executing: 人工通道放行
    pending_approve --> rejected: 人工驳回 / 长期未决
    executing --> observing: executor (L3 影子启动)
    executing --> finished: executor (L1/L2 落地)
    executing --> rollback: executor (L1/L2 沙盒退化)
    observing --> finished: executor (24h 指标达标)
    observing --> rollback: executor (指标越界)
    finished --> archived: bus 内部
    rejected --> archived: bus 内部
    rollback --> archived: bus 内部
    archived --> [*]
```

---

## 4. 任务结构 6 模块

每个 `Task` 在总线内由 **6 个固定模块** 组成，模块清单与流转顺序固定不变。每条状态变更只允许操作对应模块，禁止越权。

### 4.1 模块清单 + 写入方 + 读取方 + 必填性

| # | 模块名 | 写入方（唯一） | 读取方 | 必填 / 可选 | 关键字段含义 |
|---|--------|----------------|--------|-------------|---------------|
| 1 | `context` | monitor | analyzer（必读） / judge（必读） / auditor（旁路） | **必填** | `EvolveContext` 数据包：技能运行指标、疼痛触发证据、archive 唤醒证据、配额快照 |
| 2 | `change_plan` | analyzer | judge（必读） / executor（仅 L3 需要 `modify_path`） / auditor（旁路） | 由 analyzer 在 `analyzing → planned` 时填充 | `modify_path` / `modify_action` / `rule_list` / `suggest_level` / `is_cross_learn` |
| 3 | `judge_result` | judge | executor（必读） / analyzer（驳回包回退） / auditor（旁路） | 由 judge 在 `planned → judging` 终态时填充 | **9 个核心字段 + status** — 详见 `JudgeResult.schema.md` §2 |
| 4 | `execute_result` | executor | auditor（必读） / monitor（仅供 `update_task_stage` 索引） | 由 executor 在 `executing → finished/rollback/observing` 时填充 | `status` / `git_commit_id` / `sandbox_metrics` / `shadow_metrics` / `rollback_flag` / `wakeup_kind`（archive 子通道） |
| 5 | `audit_record` | bus 内部追加 + auditor 全量镜像 | auditor（必读） / 人工审计 | **必填**（每次状态变更自动追加一条） | 每次状态变更一条记录：`{ stage, time, status, operator }` |
| 6 | `task_status` | bus 内部维护 | 全部 Agent（公开字段） | **必填**，本字段不写入 module，是顶层 enum | 当前状态名（见 §3.1 11 个状态之一） |

### 4.2 流转顺序与写入时机

```
monitor create_task(...)
  └─ 写入 context
  └─ 初始化 audit_record (stage = "init", operator = "monitor_agent")
  └─ task_status = "pending"

analyzer update_task_stage(stage="context" 或 "change_plan")
  └─ 追加 context 中的元数据 (skill_level / quota snapshot)
  └─ 追加 change_plan
  └─ task_status: pending → analyzing → planned

judge update_task_stage(stage="judge_result")
  └─ 追加 judge_result (status: approved | rejected)
  └─ task_status: planned → judging → executing | pending_approve | rejected

executor update_task_stage(stage="execute_result")
  └─ 追加 execute_result (含 git_commit_id / metrics / rollback_flag)
  └─ task_status: executing → observing | finished | rollback
                  observing → finished | rollback

bus archive_task(task_id)
  └─ 移动文件到 archive/
  └─ task_status: finished | rejected | rollback → archived
```

### 4.3 模块间只读追加不变量

- 下游 Agent 只能对自己负责的 `stage` 字段调 `update_task_stage`，禁止跨越到上游模块（如 executor 不得改 `change_plan`）
- 同一 Agent 不同步数的多次写入采用 `dict.update()` 增量合并，**禁止** `dict.clear() / dict.replace()` 之类的覆盖式调用——历史字段一律保留
- 任何字段被覆盖等同于「篡改上游历史」，是宪法级违规，参考实现通过 `update_task_stage` 的实现天然只追加

> 详细字段定义（TASK-MESSAGE-SCHEMA 6 模块的完整 JSON Schema）由 `TASK-MESSAGE-SCHEMA.md` 承载，本文件不重复定义。

---

## 5. 配额与熔断

总线层负责**执行**配额 / 熔断 / 止损，但不负责**定义**——所有阈值数字一律从 `RULE-FILE-CONVENTION.md` 第 3 节中引用的 `~/.mavis/agents/skill-evolution-shared/rules.json` 读取。

> **本节 body 内不出现任何具体数字**（示例值另有标识；详见 `RULE-FILE-CONVENTION.md` §5 第 5.2 节"三种合法引用方式"）。当 rules.json 字段值变更时，本节无需同步修改。

### 5.1 配额与熔断清单

| 项 | rules.json 字段路径 | 读取方 | 触发动作（bus 行为） |
|----|---------------------|--------|----------------------|
| 周迭代配额 | `quota.weekly_iteration_quota` | judge 在审核阶段 + monitor 写入台账 | judge 校验；当周已用次数 ≥ 阈值时，新任务以 `global_quota` 驳回 |
| 月跨技能配额 | `quota.monthly_cross_skill_quota` | judge 在审核阶段 | judge 校验；当月跨技能已用次数 ≥ 阈值时，L3 任务以 `global_quota` 驳回 |
| 单 Skill 失败熔断 | `circuit_breaker_consecutive_failures` | judge 在审核阶段 | judge 校验；同一 skill 连续失败次数 ≥ 阈值时，以 `circuit_breaker` 驳回 |
| 全局并发上限 | （构造参数，无独立字段） | judge 在签发 `executing` 前 | `can_start_new_execute()` 返回 `False` 时拒绝签发；bus 构造时 `max_concurrent` 默认取 `rules.json.quota.weekly_iteration_quota`（语义对齐 — 周内允许同时段执行的任务数） |
| Archive 唤醒阈值 | `archive_wakeup.archive_failure_rate` / `archive_wakeup.archive_duration_hours` | monitor 监测 + judge 子通道 | monitor 满足双阈值时投递 `archive_wakeup_application`（bus 不直接消费此事件；详见 `WORKFLOW.md` §4） |
| Archive 唤醒后锁定 | `archive_wakeup.post_wakeup_lock_days` | executor 子通道 | executor 唤醒完成后写入 `execute_result.lock_duration_days`，由 bus 配合 judge 做后续任务的 `archive_locked` 拦截 |
| L3 影子流量配置 | `l3_canary.*` | executor L3 路径 | 通过 `JudgeResult.verification.thresholds` 间接注入 executor；bus 不直接消费 |
| 季度 ROI 硬止损 | `stop_loss.quarterly_rollback_threshold` / `stop_loss.p0_minutes_threshold` | auditor 季度统计 | auditor 触发 `freeze_all(reason, operator)`；bus 立即停止接受新 `create_task` 调用（详见 §6 接口） |

### 5.2 配额统计的归属

- **总线的**：`get_weekly_evolve_count()` 与 `get_monthly_cross_learn_count()` 是**唯一权威**的周 / 月计数实现，详见 `message_bus.py`。
- **Agent 不重复统计**：4 个非 judge agent 禁止在本地累计配额数字，必须通过本总线方法实时拉取——这是 `RULE-FILE-CONVENTION.md §2.1` 中「4 个非 judge agent 不得绕过 judge 直接读 rules.json」的同源约束。
- **judge 在审核时**读取 `JudgeResult.change_plan.is_cross_learn` 字段判定是否为跨技能任务，再调 `bus.get_monthly_cross_learn_count()` 校验当月已用次数。

### 5.3 季度 ROI 硬止损的执行通道

> 季度止损是 auditor 的职责，总线只负责**执行**冻结指令：

```
auditor 季度统计
       │
       ├─ 满足 {rules.stop_loss.quarterly_rollback_threshold} 次非预期回滚
       │     或
       └─ 满足 {rules.stop_loss.p0_minutes_threshold} 分钟 P0 事故
                   │
                   ▼
              auditor 调用 bus.freeze_all(reason, operator)
                   │
                   ├─▶ bus 立即停止接受 create_task
                   ├─▶ bus 标记已存在的 executing / observing 任务进入「冻结观察」状态
                   ├─▶ bus 写一条 audit_record: stage="freeze", operator="auditor"
                   └─▶ 解冻流程由 auditor 发起（详见 WORKFLOW.md §6.4）
```

---

## 6. 接口规范

### 6.1 公开方法签名（pythonic — 与 `message_bus.py` 完全对齐）

```python
class MessageBus:
    def __init__(self, store_path: str = "./task_store",
                 max_concurrent: int = 3): ...   # max_concurrent 默认值见 §2 注释

    # 任务创建
    def create_task(self, skill_id: str, context: Dict) -> str
        """创建新进化任务; 自动校验单 Skill 串行;
           返回唯一 task_id。
           若同 skill 已有进行中任务, 抛 RuntimeError。
        """

    # 状态更新 + 模块追加
    def update_task_stage(self, task_id: str, stage: str,
                          stage_data: Dict, new_status: str,
                          operator: str) -> bool
        """仅允许 stage ∈ {'context','change_plan','judge_result','execute_result'};
           new_status 必须落在 allowed_status_flow 当前态的 outbound 集合中,
           否则抛 RuntimeError。
           stage_data 通过 dict.update() 增量合并, 不覆盖历史字段。
        """

    # 查询
    def get_task(self, task_id: str) -> Optional[Dict]
    def list_running_tasks(self) -> List[Dict]                 # 进行中 = {pending, analyzing, planned, judging, executing, observing}
    def list_running_tasks_by_skill(self, skill_id: str) -> List[Dict]

    # 配额 / 限流
    def get_current_concurrent(self) -> int                    # 当前 executing + observing 数
    def can_start_new_execute(self) -> bool                    # True iff get_current_concurrent() < max_concurrent
    def get_weekly_evolve_count(self) -> int                   # 自然周内 finished + rollback 数
    def get_monthly_cross_learn_count(self) -> int             # 自然月内 change_plan.is_cross_learn=True 且 finished 数

    # 归档 / 冻结
    def archive_task(self, task_id: str) -> bool               # finished/rejected/rollback → archive/
    def freeze_all(self, reason: str, operator: str) -> None   # auditor 触发; 立即停止 create_task 接受
```

> **`max_concurrent` 默认值说明**：参考实现默认值（`3`）仅为投产版 chapter 11.2 文档化数值；生产部署时**必须**从 `rules.json.quota.weekly_iteration_quota` 注入（`MessageBus(max_concurrent=RULE_FILE['quota']['weekly_iteration_quota'])`）。body 内不二次硬编码。

### 6.2 方法用途与调用方对照表

| 方法 | 唯一调用方 | 何时调用 | 关键返回 |
|------|-----------|---------|----------|
| `create_task` | monitor | monitor 决定发起疼痛触发迭代 / archive 唤醒 | `task_id` |
| `update_task_stage` | analyzer / judge / executor / auditor | 各自在对应状态转换点 | `True` 或 `False` |
| `get_task` | 任意 | 拉取任务详情前 | 任务字典或 `None` |
| `list_running_tasks` | monitor / judge | 启动 / 审核前查全局队列 | list of task |
| `list_running_tasks_by_skill` | monitor（创任务前）/ auditor | 同 skill 串行校验 | list of task |
| `can_start_new_execute` | judge（签发 executing 前） | L1/L2/L3 放行前一刻 | bool |
| `get_weekly_evolve_count` | judge（审核前） / monitor（写入台账） | 配额校验 | int |
| `get_monthly_cross_learn_count` | judge（L3 审核前） | 跨技能配额校验 | int |
| `archive_task` | bus 内部 / auditor | 终态后任意时刻 | bool |
| `freeze_all` | auditor | 季度止损触发 | None（side-effect: 全局冻结标志置位） |

---

---

## §6.5 Permission Matrix（跨 Agent 行动许可）

### 总则

每个 Agent 想做"对外动作"（读 / 写 / 调 / 改 / 启）时，必须先查本表确认对应 (目标Agent, 动作类型) 的许可等级。许可等级沿用 Proactivity 个体边界的四级：

- **DO (D)**: 可直接执行
- **SUGGEST (S)**: 可提议，需对方 Agent 或人工确认
- **ASK (A)**: 必须先调用 `bus.permission_check(actor, target, action_type)` 拿到批准才能继续
- **NEVER (N)**: 禁止；如被检测到，bus 自动写审计 + 拒绝执行

### 主体 = Actor，客体 = Target Agent

"我要对 X 做 Y 类动作" → 查 `(Actor, Target=X, ActionType=Y)` 的等级

### 5 × 5 × N 矩阵定义

| Actor \ Action→     | execute_action | judge_action | audit_action | spawn_subagent | modify_rules | read_state |
|---------------------|----------------|---------------|--------------|----------------|--------------|------------|
| **Monitor** → Analyzer | S | N | S | N | N | D |
| **Monitor** → Judge | S | N | S | N | N | D |
| **Monitor** → Executor | N | N | S | N | N | D |
| **Monitor** → Auditor | S | N | S | N | N | D |
| **Analyzer** → Monitor | S | N | S | N | N | D |
| **Analyzer** → Judge | **D** | S | S | N | N | D |
| **Analyzer** → Executor | N | N | S | N | N | D |
| **Analyzer** → Auditor | S | N | **D** | N | N | D |
| **Judge** → Monitor | S | N | S | N | **N** | D |
| **Judge** → Analyzer | **D** (一票否决权) | N | S | N | N | D |
| **Judge** → Executor | **D** (唯一指令源) | N | S | N | N | D |
| **Judge** → Auditor | S | N | S | N | N | D |
| **Executor** → Monitor | S | N | S | N | **N** | D |
| **Executor** → Analyzer | N (不回写) | N | S | N | N | D |
| **Executor** → Judge | S (回报结果) | N | S | N | N | D |
| **Executor** → Auditor | S | N | **D** (留痕) | N | **N** | D |
| **Auditor** → Monitor | S | N | S | N | **N** | D |
| **Auditor** → Analyzer | S | N | S | N | **N** | D |
| **Auditor** → Judge | S | S (复审) | S | N | **N** | D |
| **Auditor** → Executor | S (复盘) | N | S | N | **N** | D |

### 说明

- **D** 单元格大部分是"读状态"，因为读是安全的。
- **粗体 D** 是核心权力：Judge→Analyzer 的"一票否决权"、Judge→Executor 的"唯一指令源"、Analyzer→Judge 的"投递审核"、Executor→Auditor 的"留痕交付"、Analyzer→Auditor 的"知识归档"。
- **N** 单元格大部分涉及"modify_rules"——所有 Agent 都不能修改 rules.json（规则唯一源铁律）。
- **N** 单元格也涉及"spawn_subagent"——本架构不允许动态 spawn（5 个 agent 是固定清单）。
- 跨 Agent 投递/咨询默认 S（SUGGEST），即"提议而非强制"。

### 与个体 Proactivity 边界的关系

| 维度 | Proactivity（个体内部） | Permission Matrix（跨 Agent） |
|------|-----------------------|---------------------------|
| 边界对象 | 一个 agent 自己的 action 边界 | agent 对另一个 agent 的 action 边界 |
| 等级 | D / S / A / N | D / S / A / N（同四级，便于记忆） |
| 决策时机 | agent 计划做某事时自查 | agent 准备越界调下家时自查 |
| 执行入口 | agent 自身逻辑 | bus.permission_check() 中间件 |
| 失败兜底 | 静默 / 自杀 | 拒收 + 写审计 + 通知 Auditor |

### Permission Check 接口

```python
# bus 提供的统一接口
def permission_check(actor: str, target: str, action_type: str) -> Literal["D", "S", "A", "N"]:
    # 查询 Permission Matrix
    matrix_row = PERMISSION_MATRIX[(actor, target)][action_type]
    if matrix_row == "N":
        raise PermissionDeniedError(f"{actor}→{target}.{action_type} is NEVER")
    elif matrix_row == "A":
        approval = bus.request_approval(actor, target, action_type)
        if not approval:
            raise PermissionDeniedError(f"approval denied for {actor}→{target}.{action_type}")
    return matrix_row
```

### 决策落地：bus 在 update_task_stage 时强制检查

每次 `bus.update_task_stage(stage=X, ..., operator=Y)` 调用前，bus 必须自动查一次 `(operator=Y, target=task_owner, action_type=stage)`：
- N → 拒绝执行 + 写审计 + 通知 Auditor
- A → 走 `bus.request_approval()` 流程
- S / D → 直接放行

### 添加新 agent 时

如果未来扩展到 6+ agent，新增 (Actor, Target) 行，遵循同样四级体系。建议每季度 review 一次矩阵，重定义"粗体 D"列。

---

## 7. 与 Agent 的边界


### 7.1 Agent 行为约束

1. **唯一通信通道**：5 个 Agent 之间的全部通信都通过本总线接口；Agent 之间无任何直接调用权限。
2. **模块所有权**：每个 Agent 仅允许调用 `update_task_stage` 写入自己负责的 `stage`，禁止越权修改其他 Agent 的模块。判断 "是否越权" 的依据是模块清单（§4.1 第 2 列 "写入方（唯一）"）：
   - `context` ← 只能由 monitor 写入
   - `change_plan` ← 只能由 analyzer 写入
   - `judge_result` ← 只能由 judge 写入
   - `execute_result` ← 只能由 executor 写入
   - `audit_record` ← 由 bus 在每次 `update_task_stage` 时自动追加（不允许外部 Agent 写入）
3. **operator 身份标识**：所有 `update_task_stage` / `freeze_all` 调用必须标注 `operator` 身份——可枚举值：`monitor_agent` / `analyze_agent` / `judge_agent` / `execute_agent` / `audit_agent`（详见 `message_bus.py` 中示例用法）。
4. **配额不重复统计**：Agent 不得在本地维护周 / 月配额计数器；配额校验一律调 `bus.get_*_count()` 实时拉取。
5. **状态机不可越权**：Agent 不得在 `update_task_stage` 中传入不在 `allowed_status_flow` 当前态的 outbound 集合中的 `new_status` ——总线会抛 `RuntimeError`。

### 7.2 总线不允许做的事

- ❌ 不替 judge 裁决风险等级（这是 judge 的事）
- ❌ 不替 executor 执行任何文件操作（这是 executor 的事）
- ❌ 不替 monitor 判定疼痛触发条件（这是 monitor 的事）
- ❌ 不持有"任务成功 / 失败"的语义判断 ——状态名只是流转标签，指标判断由各 Agent 各自负责
- ❌ 不修改 `RULE-FILE-CONVENTION.md §2.1` 中"直接读 rules.json"的白名单成员清单（仅 judge + auditor 完整规则视图的镜像）

---

## 8. 双模式流水线

消息总线自身**不做**任何业务流转决策，只承载状态写入；但状态机的设计直接由 §3 流转表约束，使得以下三种主链路在 bus 上自然成形。

### 8.1 同步串行模式（L1 / L2 常规迭代）

```
pending ──▶ analyzing ──▶ planned ──▶ judging ──▶ executing ──▶ finished
                                          │
                                          └─ 任意审核项不通过 ──▶ rejected ──▶ archived
```

**特征**：
- 全流程同步触发、无人工干预、无空闲等待
- 主路径 6 步，无分支等待
- 配额消耗：计入周迭代配额（**rejected 不计入**，见 `WORKFLOW.md §5.4`）

### 8.2 异步观测模式（L3 灰度）

```
pending ──▶ analyzing ──▶ planned ──▶ judging ──▶ executing ──▶ observing ──▶ finished
                                          │                       │
                                          │                       └─ 指标越界 ──▶ rollback ──▶ archived
                                          └─ 任意审核项不通过 ──▶ rejected ──▶ archived
```

**特征**：
- `executing` 阶段启动 1% 影子流量后立即切到 `observing`，**不阻塞主队列**
- `observing` 持续 `rules.json.l3_canary.canary_duration_hours`（示例值 `24` 小时）
- 观察窗口结束自动校验指标：
  - 全部达标 → `finished`
  - 任意越界（`verification.thresholds` 任一项）→ `rollback`
- 配额消耗：计入周迭代配额 + 月跨技能配额（如 `change_plan.is_cross_learn == True`）

### 8.3 人工审批模式（L4 高危）

```
pending ──▶ analyzing ──▶ planned ──▶ judging ──▶ pending_approve ──▶ (人工通道)
                                          │           │                  │
                                          │           │                  ├─ 人工放行 ──▶ executing ──▶ finished
                                          │           │                  │
                                          │           │                  └─ 人工驳回 ──▶ rejected ──▶ archived
                                          │
                                          └─ 任意审核项不通过 ──▶ rejected ──▶ archived
```

**特征**：
- `pending_approve` 是人工审批网关，全自动进化能力**暂停**该任务的进一步推进
- 人工通道由用户通过 `Mavis` 顶层路由或 `mavis team plan` 显式触发 executor（executor 必须记录 `operator = "human_*"` 的人工执行标识）
- 配额消耗：周迭代配额**计入**（人工放行即视为迭代开始）；驳回 / 长期未决后 `rejected` 不计入

### 8.4 Archive 唤醒子通道

> Archive 唤醒是上述三种主路径之外的**独立子通道**，完整流程详见 `WORKFLOW.md §4`。本节仅描述其在 bus 上的状态表达差异：

| 维度 | 常规 L1 路径 | Archive 唤醒路径 |
|------|--------------|------------------|
| monitor 投递 | `EvolveContext` 走 `create_task` | `archive_wakeup_application`（**不走 create_task**，单独触发机制；详见 WORKFLOW.md §4.2） |
| judge 签发 | `JudgeResult`（标准 9 字段） | `JudgeResult` + 扩展字段 `wakeup_kind = "archive"` + `lock_duration_days` |
| bus 表达 | 同一 `executing` 状态 | 同一 `executing` 状态，扩展字段落到 `execute_result` |
| executor 行为 | 单步 L1 落地 + 快照 | 5 步串行：临时提级 tool_temp → L1 修复 → 验证 → 回落 archive → 锁定 1 个月 |
| Archive 锁定窗口 | 无 | 锁定 `rules.json.archive_wakeup.post_wakeup_lock_days`（示例值 `30`）天内任何针对该 Skill 的进化指令以 `archive_locked` 驳回 |

> **关键约束**：archive 唤醒走子通道但**不新增**任何 bus 顶层状态；这是 `allowed_status_flow` 不需要为 archive 唤醒扩展新状态的根本原因——executor 通过读 `execute_result.wakeup_kind` 字段判定走哪条子流程。

### 8.5 统一视图

```
                                ┌─────────────────────────────────────┐
                                │         消息总线 (本文件)              │
                                │    11 状态 + 6 模块 + FIFO + 限流     │
                                └─────────────────────────────────────┘
                                          ▲    ▲    ▲    ▲
                                          │    │    │    │
        ┌──────────┐  ┌──────────┐  ┌─────┴┐ ┌─┴───┐ ┌┴────┐ ┌─────────┐
        │ monitor  │  │ analyzer │  │judge│ │exec │ │auditor│
        │ (投递)    │  │ (起草)   │  │ (裁决)│ │(落地)│ │ (留痕)
        └──────────┘  └──────────┘  └─────┘ └─────┘ └──────┘
```

---

## 9. 与其他配套文档的引用关系

| 引用文档 | 本文件中出现位置 |
|----------|-----------------|
| `RULE-FILE-CONVENTION.md §3`（字段清单） | §5 配额与熔断所有数字 |
| `RULE-FILE-CONVENTION.md §5.2`（三种引用方式） | §5 末段不硬编码注释 |
| `WORKFLOW.md §2.2`（主流程） | §8 同步串行模式 |
| `WORKFLOW.md §4`（Archive 唤醒） | §8.4 Archive 唤醒子通道 |
| `WORKFLOW.md §5`（驳回流） | §3 状态机的 "rejected 归档" |
| `WORKFLOW.md §6`（冻结流） | §5.3 季度 ROI 硬止损 |
| `JudgeResult.schema.md §2`（字段定义） | §4 任务结构 judge_result 模块 |
| `JudgeResult.schema.md §4`（示例） | §4.2 流转顺序示例 |
| `TASK-MESSAGE-SCHEMA.md`（待建） | §4 任务结构 6 模块字段细节 |

> **本文档落地后,所有 `message_bus.py` 的注释 / docstring / 单元测试中出现的具体数字均应按上述引用表归位**——本文档是 body, 代码是 reference impl, 数字一律不二次硬编码。

---

## 10. 版本与变更流程

- 与 `RULE-FILE-CONVENTION.md §4`、`JudgeResult.schema.md §5` 同源：MAJOR 变更必须升级 5 Agent 同步审查 + 48h 冷静期 + 至少 1 周灰度期。
- 修改本文件等同于修改宪法：状态机新增 / 修改 outbound 集合 / 删除现有状态都属于 MAJOR 级别。
- 具体补丁流程见 `RULE-FILE-CONVENTION.md §4.3`（不兼容时如何冻结全局）和 `JudgeResult.schema.md §5.2`（修改流程 5 步）。

---

> 本文件是契约层，**不是**实现层。具体 Python 实现详见同目录 `message_bus.py`。
