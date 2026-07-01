# 投产验收清单（ACCEPTANCE-CRITERIA）— Skill Evolution Studio V2 Go-Live Gate

> **状态**: 草案 v1.0.0
> **适用范围**: 技能进化工作室 V2（含 5 Agent + 中心化消息总线 + 任务结构契约 + 规则唯一源）
> **用法**: 本清单是 **go-live gate**——所有 §1-§9 章节中的可勾选项**全部通过**方可正式投产运行。
> 任一项不通过即视为「未达到投产条件」，必须先修复、复验，再走本清单逐条勾选。
>
> **引用关系**:
> - 上游契约：`~/.mavis/agents/skill-evolution-shared/JudgeResult.schema.md` / `RULE-FILE-CONVENTION.md` / `WORKFLOW.md`
> - 本轮新增契约：`~/.mavis/agents/skill-evolution-shared/MESSAGE-BUS.md` / `TASK-MESSAGE-SCHEMA.md`
> - 阈值唯一源：`~/.mavis/agents/skill-evolution-shared/rules.json`（详见 `RULE-FILE-CONVENTION.md` §3）
> - Agent 实现：`~/.mavis/agents/skill-evolution-{monitor,analyzer,judge,executor,auditor}/agent.md`
>
> **清单硬约束**：
> 1. 本清单本身不写「具体阈值数字」——所有阈值判定以 `rules.json` 为准。
> 2. 凡涉及 5 份 `agent.md` 的可勾选项，必须以该 agent 当前落地的 `agent.md` 内容为准（不允许以「计划中」状态勾选）。
> 3. 任何勾选必须能给出**可复现的证据**（文件路径、命令输出、SHA-256、日志片段）。无证据的勾选视同未通过。

---

## §1 五 Agent 权责边界（三权分立 + core_body 硬墙）

> **验收目标**：5 个 agent 权责严格隔离，决策 / 执行 / 监督权不集中在任何单一 agent；`core_body` 硬墙对所有非 executor agent 显式禁碰。

- [ ] **1.1** 5 份 `agent.md`（`skill-evolution-monitor` / `skill-evolution-analyzer` / `skill-evolution-judge` / `skill-evolution-executor` / `skill-evolution-auditor`）均包含 `### Own` 与 `### Don't own`（或语义对等）两段，且段落命名在 5 份文件中保持一致。
- [ ] **1.2** 权限边界互不重叠——无任何 agent 同时拥有「决策 + 执行 + 审计」中的两项。可用「职责 × Agent」交叉矩阵验证：monitor 只采集、analyzer 只起草、judge 只裁决、executor 只落地、auditor 只监督。
- [ ] **1.3** `core_body` 硬墙**仅** executor 在「禁区拦截」语义下提及（命中即 `reject_reason.failed_check = "core_body_touched"`）；`monitor` / `analyzer` / `judge` / `auditor` 均显式声明「禁止触碰 / 禁止起草 / 禁止修改 / 禁止写入」`core_body`。
- [ ] **1.4** 5 个 agent 已在 `mavis agent list --human | Select-String skill-evolution-` 输出中显示 `source = global`，且 `mavis agent info <name>` 命令对每个 agent 均能成功返回 `systemPrompt` 字段。
- [ ] **1.5** 5 份 `agent.md` 描述中均显式声明「通过 MESSAGE-BUS 接口交互 / 不与其他 agent 点对点通信」（语义对等即可，措辞可不同）。

## §2 消息总线流转（中心化通信载体）

> **验收目标**：所有 5 个 agent 间的通信 100% 经由中心化消息总线，无点对点私通；总线状态机、6 模块字段、Python 参考实现全部就位。

- [ ] **2.1** `~/.mavis/agents/skill-evolution-shared/MESSAGE-BUS.md` 文件存在，且包含 §1（定位）/ §2（核心约束）/ §3（状态机）/ §4（6 模块）/ §5（配额与熔断）/ §6（接口规范）/ §7（Agent 边界）/ §8（双模式流水线）共 8 章节。
- [ ] **2.2** `~/.mavis/agents/skill-evolution-shared/message_bus.py` 文件存在且可被 Python 解析（`python -c "import ast; ast.parse(open(r'<path>','r',encoding='utf-8').read())"` 无异常）。
- [ ] **2.3** MESSAGE-BUS.md §3 状态机包含 11 个状态 + 合法转换表，状态名集合 = `{pending, analyzing, planned, judging, executing, observing, pending_approve, finished, rejected, rollback, archived}`，与 `TASK-MESSAGE-SCHEMA.md` §7 状态枚举完全一致。
- [ ] **2.4** `TASK-MESSAGE-SCHEMA.md` 存在并定义 6 模块字段（`context` / `change_plan` / `judge_result` / `execute_result` / `audit_record` / `task_status`），每模块标注「写入方 / 读取方 / 必填 vs 可选 / 关键字段语义」。
- [ ] **2.5** `judge_result` 模块严格沿用 `JudgeResult.schema.md` §2 定义的 12 字段名（不重命名），且新增 4 个异步 / Archive 唤醒扩展字段（`execution_mode` / `observe_window` / `is_archive_wakeup` / `wakeup_kind`）按 `TASK-MESSAGE-SCHEMA.md` §4 落地。
- [ ] **2.6** 5 份 `agent.md` 描述中均显式声明「通过 MESSAGE-BUS 接口交互 / 所有数据只读追加 / 禁止直接读写任务文件」（语义对等即可）。

## §3 规则唯一源（JSON 机器规则，零硬编码）

> **验收目标**：所有数值阈值（失败率 / 样本量 / 配额 / 时长 / 突变阈值 / 灰度参数 / 止损阈值）**唯一源**为 `rules.json`；5 份 `agent.md` body 内不硬编码任何「裸数字」。

- [ ] **3.1** `RULE-FILE-CONVENTION.md` 存在且包含 §1（文件位置）/ §2（加载）/ §3（必备字段）/ §4（版本约定）/ §5（agent body 数字处理原则）共 5 章节。
- [ ] **3.2** `rules.json` 物理位置明确为 `~/.mavis/agents/skill-evolution-shared/rules.json`，且为合法 JSON（`json.load(open(...))` 无异常）；`RULE-FILE-CONVENTION.md` §1 与本清单引用一致。
- [ ] **3.3** 5 份 `agent.md` 跑 `grep` 扫典型硬编码模式（数字后缀 `15%` / `30` / `3` / `25%` / `2h` / `50%` / `24h` / `1%` / `5min` / `72h` / `100` / `0.95` / `0.80`），所有命中**必须**满足以下其一：
  - 已替换为 `{rules.<section>.<field>}` 占位符；或
  - 紧邻处有 `<!-- 示例值, 以 rules.json 为准 -->` HTML 注释；或
  - 出现在「详见 `RULE-FILE-CONVENTION.md` § N」引用句中。
- [ ] **3.4** 5 份 `agent.md` 均引用 `RULE-FILE-CONVENTION.md`（frontmatter description 或 body 均可）；其中 `judge` 与 `auditor` 显式声明「直接读取 `rules.json` / 与另一方并列」（见 `RULE-FILE-CONVENTION.md` §2.1 白名单）。
- [ ] **3.5** `judge` 与 `auditor` 启动 / 重载时对 `rules.json` 做 SHA-256 比对，漂移触发告警（按 `RULE-FILE-CONVENTION.md` §2.3 实现）。

## §4 队列与并发（单 Skill 串行 + 全局限流 3 + FIFO）

> **验收目标**：消息总线正确实施单 Skill 串行、全局并发限流（与周迭代配额匹配）、FIFO 排队；judge 不会启动超过 `max_concurrent` 的执行任务。

- [ ] **4.1** 单 Skill 串行约束：`MESSAGE-BUS.md` §2 明确「同一 skill 同一时间只允许 1 条进行中任务」，违例由 `create_task` 抛 `RuntimeError` 拦截。
- [ ] **4.2** 全局并发限流：`MESSAGE-BUS.md` §2 明确 `max_concurrent = 3`（与周迭代配额匹配，引用 `RULE-FILE-CONVENTION.md` §3 `quota.weekly_iteration_quota`），由 `can_start_new_execute()` 校验。
- [ ] **4.3** FIFO 排队：`MESSAGE-BUS.md` §2 明确「新任务按 `create_time` 进入队列，有序执行」。
- [ ] **4.4** `skill-evolution-judge/agent.md` 在签发 L1/L2/L3 执行指令前**必须**调用 `can_start_new_execute()`；返回 `false` 时等待，不下发新指令（与 `WORKFLOW.md` §8.2 一致）。
- [ ] **4.5** `skill-evolution-judge/agent.md` 在收到 analyzer 投递的 ChangePlan 后**必须**调用 `list_running_tasks_by_skill(skill_id)` 校验该 skill 无进行中任务；否则直接驳回（避免版本冲突，与 `WORKFLOW.md` §8.1 一致）。

## §5 双模式流水线（同步 / 异步 / 人工审批）

> **验收目标**：L1/L2 全程同步、L3 进入 24h 异步观测不阻塞主队列、L4 进入 `pending_approve` 等人工通道——三套模式均能端到端跑通。

- [ ] **5.1** **同步串行模式**：L1 / L2 路径的状态流转 = `pending → analyzing → planned → judging → executing → finished`，全程同步完成不阻塞主队列（见 `MESSAGE-BUS.md` §8 + `WORKFLOW.md` §9.1）。
- [ ] **5.2** **异步观测模式**：L3 路径 = `judging → executing → observing（24h 异步） → finished / rollback`；`judge_result.execution_mode = "async_observe"`（引用 `TASK-MESSAGE-SCHEMA.md` §4）；observing 任务不阻塞 monitor / analyzer / judge 后续任务。
- [ ] **5.3** **人工审批模式**：L4 路径 = `judging → pending_approve → （人工通道）→ executing / rejected`；executor 在 `L4` 状态下进入「永久等待」状态，只有人工显式回执「已审批」才能重新进入 L1/L2/L3 路径。
- [ ] **5.4** 异步模式下 `observing` 任务**计入** `max_concurrent` 计数（占并发槽），由 `MESSAGE-BUS` 角度持续占用（见 `WORKFLOW.md` §9.3）；审计与配额统计口径与同步模式一致。

## §6 Archive 紧急唤醒特例（专属通道，与常规 L1 隔离）

> **验收目标**：monitor 监测到 archive 异常时，链路完整串通「monitor → judge → executor 专属通道」，5 步动作依次闭环；锁定窗口刚性生效。

- [ ] **6.1** `skill-evolution-monitor/agent.md` 显式投递 `archive_wakeup_application` 事件到 `skill-evolution-judge`（不绕过 judge 直发 executor）；事件至少含 Skill ID、过去时间窗口的失败率曲线、命中的 `rules.archive_wakeup.*` 路径值、当前 `archive` 等级戳记（按 `WORKFLOW.md` §4.1）。
- [ ] **6.2** `skill-evolution-judge/agent.md` 签发 `JudgeResult` 携带 `level = "L1_ARCHIVE_WAKEUP"` + 扩展字段 `wakeup_kind: "archive"`，走「Archive 唤醒审核分支」（与常规 L1 通道隔离，按 `WORKFLOW.md` §4.3）。
- [ ] **6.3** `skill-evolution-executor/agent.md` 走 **5 步专属通道**（顺序不可调换、不得并行）：① 临时提级 `archive → tool_temp` → ② 一次性 L1 参数修复 → ③ 验证生效（连续失败率回落至 `rules.archive_wakeup.archive_failure_rate` 阈值内） → ④ 自动降回 `tool_temp → archive` → ⑤ 锁定进化窗口（`rules.archive_wakeup.post_wakeup_lock_days`）。
- [ ] **6.4** `WORKFLOW.md` §4「Archive 紧急唤醒特例」链路完整串通（含触发条件 / 流程图 / 5 步关键约束 / 与驳回流的区别表，按 `WORKFLOW.md` §4.1-§4.4）。
- [ ] **6.5** 锁定窗口**刚性生效**：30 天内（数值以 `rules.json` 为准）任何针对该 Skill 的进化指令（无论 L1/L2/L3/L4）一律 `reject_reason.failed_check = "archive_locked"` 驳回。

## §7 审计与 ROI 止损（auditor 五件套 + 干预红线）

> **验收目标**：auditor 五件套完整齐备、季度 ROI 阈值由 `rules.json` 注入、auditor 不干预正常迭代流程。

- [ ] **7.1** `skill-evolution-auditor/agent.md` 「Own」段**五件套**完整：① 全链路审计留痕 / ② ROI 硬止损执行 / ③ core_body 哈希巡检 / ④ 历史知识沉淀（append-only）/ ⑤ 系统异常告警。
- [ ] **7.2** 季度 ROI 阈值引用 `RULE-FILE-CONVENTION.md` §3 `stop_loss.*` 字段，**不**硬编码具体数值；body 内出现的「3 次 / 5 分钟」等数字必须以 `{rules.stop_loss.quarterly_rollback_threshold}` / `{rules.stop_loss.p0_minutes_threshold}` 占位符 + `<!-- 示例值, 以 rules.json 为准 -->` 标注。
- [ ] **7.3** auditor 「Don't own」段**显式声明**无业务干预权（不能干涉正常迭代流程 / 修改变更方案 / 调整风险等级 / 替 judge 改判 / 替 executor 加速或跳过灰度）。
- [ ] **7.4** core_body 哈希巡检：按计划节奏（建议每日 + 每次进化任务完成后）扫描所有 Skill `core_body`，发现篡改**立即**告警 + 回滚到基线版本。
- [ ] **7.5** 知识沉淀 append-only：所有归档案例以 append-only 方式写入共享知识库；订正时新增「订正记录」条目，不修改历史原文。
- [ ] **7.6** 异常告警通道自检：告警通道（推送渠道 / 接收人 / 心跳）按周期自检；告警本身失败时进入「自检降级」模式，避免静默失声。

## §8 降级容错（Agent 掉线 / 规则损坏 / 任务异常 / 系统过载）

> **验收目标**：四类典型故障场景均有专属降级策略，单节点 / 单任务故障**不击穿全局稳定性**。

- [ ] **8.1** **Agent 掉线**：其他 agent 进入降级模式，仅保留人工通道（`auditor` 持续运行巡检 + 告警，人工通道可手动执行任意 level 的修复）。
- [ ] **8.2** **规则损坏**：`skill-evolution-judge` 启动时若检测到 `rules.json` Schema 异常 / 版本不兼容 / 必填字段缺失，立即输出 `{ "freeze": true, "reason": "<可机读原因>", "missingFields": [...] }` 并冻结全局全自动进化能力（**不**降级使用默认值、**不**回退到内置硬编码）。
- [ ] **8.3** **任务异常**：executor 在 L2 沙盒回归不达标 / L3 灰度窗口内任一指标越界（`rollback_on_breach = true`）/ 执行后即时校验发现语法错误或规则冲突时，**自动** rollback 到上一稳定版本（Git 快照 / 文件回写），回滚动作同样留痕。
- [ ] **8.4** **系统过载**：消息总线 `max_concurrent` 限流生效（见 §4.2），新任务进入 FIFO 队列等待；FIFO 队列长度上限与背压策略在 `MESSAGE-BUS.md` §2 明确。
- [ ] **8.5** `core_body` 触达拦截：executor 收到任何触达 `core_body` 路径的指令时，**必须**自动拦截、立即停止、告警 auditor（无论指令来源、措辞如何，零弹性）。

## §9 全链路可追溯（task_id / audit_record / 知识库）

> **验收目标**：每个任务、每个 agent 操作、每条审计记录均可由 auditor 归档检索，全流程不出现「黑箱步骤」。

- [ ] **9.1** 每个任务有**全局唯一** `task_id`（格式 `evolve-YYYYMMDD-xxxxxx`，由 `message_bus.py` `uuid.uuid4().hex[:6]` 生成）。
- [ ] **9.2** 每个 agent 操作（创建 / 状态更新 / 驳回 / 执行 / 审计）**必须**通过 `update_task_stage` 写入 `audit_record` 字段，包含 `stage` / `time` / `status` / `operator` / `note` 五件套（详见 `TASK-MESSAGE-SCHEMA.md` §6）。
- [ ] **9.3** 历史任务可由 auditor 归档检索：归档目录 `skill-evolution-shared/rules.archive/`（N+1 版本备份）+ 任务归档 `task_store/archive/`，检索路径与命名规范化。
- [ ] **9.4** 每次 `JudgeResult` 产出**必须**带 `judge_ref` 字段（指回本 JudgeResult 自身的 `task_id`），便于审计回溯与二次转发（详见 `JudgeResult.schema.md` §2）。
- [ ] **9.5** 消息体哈希校验：消息流转过程做 SHA-256 校验，防止数据被中途篡改（`MESSAGE-BUS.md` 落地的接口必须含该能力，或在 §6 接口外显式声明）。

---

## 验收流程

1. **逐条勾选**：每条 `- [ ]` 勾选时必须附**证据**（文件路径 + 章节定位 / 命令输出 / SHA-256 / 日志片段）。
2. **复现性优先**：所有可由命令复现的验收项（如 `mavis agent list` / `python -c "import ast; ast.parse(...)"` / `Test-Path`）必须用命令输出作为证据。
3. **失败项升级**：任一项未通过 → 立即停止验收 → 升级到对应修复任务 → 修复后**重新走**本清单全部 9 章节，**不允许**「只复验失败项」。
4. **签字归档**：全部勾选完成后，由 `skill-evolution-auditor` 写入「投产签字报告」（包含 9 章节全部勾选状态 + 证据索引 + 签字时间戳），归档至 `~/.mavis/agents/skill-evolution-shared/ACCEPTANCE-REPORT-<date>.md`。
5. **解冻 / 启动**：签字报告归档后，方可由 `skill-evolution-judge` 解除「投产前冻结」状态（若存在），系统进入正式投产运行模式。

---

> **本清单维护说明**:
> - 任何对 `MESSAGE-BUS.md` / `TASK-MESSAGE-SCHEMA.md` / `RULE-FILE-CONVENTION.md` / `JudgeResult.schema.md` / `WORKFLOW.md` 的修改都**必须**同步审视本清单——若新增约束或契约字段，应在本清单对应章节追加可勾选项；若删除 / 废弃某项约束，应同步删除本清单对应可勾选项。
> - 5 份 `agent.md` 的字段名 / 硬编码 / 接口引用若发生变更（典型触发：去硬编码 retrofit、字段对齐修复、Archive 唤醒签发路径补充），本清单对应章节的可勾选项**必须**同步重检——不允许「清单已过时但生产已运行」。

---

## V4.0 · Phase A+B 验收清单（2026-06-30）

### A1 · Atomic Test Patterns ✅
- [x] `scripts/check_all.py` 全部通过（7/7）
- [x] `scripts/check_change_plan.py` 支持 fixture 自测
- [x] `scripts/check_rules_json.py` 校验 live Mavis rules.json ✓ version=1.0.0
- [x] `scripts/check_agents_consistency.py` 校验 5 agent.md 都含 Proactivity 段
- [x] `scripts/check_state_machine_legality.py` 识别 MESSAGE-BUS 11 状态

### A2+B3 · Cost 监控 + Multi-model ✅
- [x] rules.json `cost` 块存在（月预算 $50 默认、soft cap $5、hard cap $20）
- [x] rules.json `harness.compatible_models` 含 5 个 model（含 MiniMax-M3 / opus-4-6 / gpt-4.1）
- [x] 5 agent.md 含 Cost 监控层段
- [x] Monitor agent.md 含 Multi-model 适配子段

### A3+B2 · Back-Pressure + Thread 三级评测 ✅
- [x] TASK-MESSAGE-SCHEMA.md §3.7 self_check 字段定义齐全
- [x] TASK-MESSAGE-SCHEMA.md §X thread_id 字段定义齐全
- [x] Analyzer agent.md Back-Pressure 自检层段
- [x] Judge agent.md Back-Pressure 字段校验段
- [x] Auditor agent.md Run/Trace/Thread 三级评测层段

### B1 · Permission Matrix ✅
- [x] MESSAGE-BUS.md §6.5 节存在
- [x] 矩阵表 5 actor × 4 target = 20 数据行（不含表头）✓
- [x] 5 agent.md Permission Matrix 落点段

### 验证命令

```powershell
cd "C:\Users\HP\OneDrive\240 - 项目\skill-evolution-studio"
python scripts\check_all.py
```

### 已知问题（不阻断）

- `Operator` 枚举：MESSAGE-BUS §7.1 漏 `human`，TASK-MESSAGE-SCHEMA §6 含 6 值（含 `human`）。§V4.1 对齐修复。
- `JudgeResult.level` 枚举：schema §2 仅 4 值（缺 `L1_ARCHIVE_WAKEUP`），agent.md 与 WORKFLOW 用 5 值。§V4.1 收紧。
- `wakeup_kind` 字段：`null` 语义双标（§4.1 允许 null，§4.2 表说必填）。§V4.2 收紧。

