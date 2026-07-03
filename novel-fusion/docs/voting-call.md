# novel-fusion Phase 0 · V1.2 决策圈投票召集令

> **任务 ID**: `phase-0-design`
> **配套材料**: `decision-handoff.md`（3 分钟）/ `decision-package.md`（5-7 分钟）/ `decision-meeting-script.md`（5 分钟主持稿）
> **决策权**: V1.2 决策圈 5 名成员（沿用三权分立）
> **召集人**: orchestrator

---

## §1 群发邮件模板（异步投票 / 5-7 天）

**Subject**: `[V1.2 决策圈投票] novel-fusion Phase 0 决议包 · 截止 [日期]`

**Body**:

```
各位 V1.2 决策圈成员：

novel-fusion Phase 0 设计已交付 6/6 工件：22 项目全量 LICENSE 核实、AI-tic 规则合并（67 → 59 行 / 26 HARD / 31 SOFT / 2 INFO / 8 类）、Fusion Manifest JSON Schema、5 张 8 层时序图、ADR-020 决策骨架、rules.json patch 实测闭环（apply 20/20 + rollback 20/20）。现进入 V1.2 决策圈投票环节。本次结果将决定是否启动 Phase 1（4 周 / L1 Provider + L2 Memory + L3 Workflow），以及后续 22 周 / 5 阶段（V1.3-V1.7）的整体排期。

【3 句话摘要】
- 提案：把 9 个外部项目 + 12 个本地 novel-tools 克隆 + KoboldAI-Client（仅参考层）融合为 sibling skill `novel-fusion`，8 层栈 + 4 适配面（Web / 单二进制 / Electron / Skill-MCP），注册为 sibling skill，**不破坏既有 baseline**。
- 关键证据：LICENSE 风险 **12 HIGH / 3 MEDIUM / 7 LOW**；AI-tic 统一规则 **67 → 59 行**；3 个不可替代遗产（novelforge-agent 8 维接受门 / autonovel Opus 双人格 / claude-novel-workflow Canon 文件族）。
- 决策成本：5 分钟精读 decision-package.md 即可；11 个开放问题逐项表态；3 条决议路径（全额通过 / 缩范围通过 / 否决暂缓）。

【5 分钟读完】从 `decision-package.md` 开始，只看 §1（提案）/ §3（3 个不可替代遗产）/ §7（11 个开放问题）/ §8（3 种决策路径）即可。

【11 个开放问题预览】Q1 进入 Phase 1 / Q2 NovelForge + AI-NWA 商业授权谈判预算 / Q3 AGPL/GPL/BSL 零代码复用硬规则落 rules.json / Q4 AI-tic 59 行 patch 本 sprint 落地 / Q5 10 项覆盖缺口是否进 V1.3 首批 / Q6 KoboldAI-Client 仅留底模 demo / Q7 Go 单二进制 vs Rust+Tauri / Q8 双形态编译策略 / Q9 Neo4j 默认开关 / Q10 22 周排期 / Q11 sibling skill 注册。

【3 条决议路径】
- **路径 A · 全额通过（推荐）**：11 项全部按推荐项处理；投入 1 lead + 2-3 IC × 22 周；5 个月后拿到全形态生产版。
- **路径 B · 缩范围通过**：仅 Q1+Q3+Q4+Q11 最低启动包；投入 1 lead + 1-2 IC × 12 周；12 周后拿到 L1-L5 核心骨架 + 3 形态。
- **路径 C · 否决 / 暂缓**：不投入 Phase 1；22 项目继续各自为战；novel-fusion 概念封存。

【投票截止】[日期] 23:59（自本文发出起 7 天）。届时未提交视为弃权（abstain），不影响整体判定。

【提交方式】复制 `decision-package.md` §10 的 YAML 模板，11 项逐项回答，整体决议填 full_pass / partial_pass / reject / abstain；发送至 [orchestrator 邮箱] 或在 [群频道] 内 @[你的名字] 提交；亦可写入 `.workspaces/skill-evolution/skill_repo/fused/novel-fusion/phase-0-design/decision-result.md` §1 后 git commit。

请在投票前完成 5 分钟精读。如对 11 题中任一项有保留意见，可在 YAML 的 `notes` 字段写明，不影响其它项判定。

[你的名字]
V1.2 决策召集人 · skill-evolution-orchestrator
[联系电话] · [你的邮箱]
```

---

## §2 异步快速回复模板（微信 / Slack / QQ）

### §2.1 微信群简短版（≤200 字，适合群发）

```
【novel-fusion V1.2 投票召集】Phase 0 6/6 工件已交，22 项目 LICENSE（12H/3M/7L）+ AI-tic 67→59 行 + rules.json patch 20/20 闭环。11 票决定是否启动 Phase 1（22 周 / 5 阶段）。完整材料：.workspaces/skill-evolution/skill_repo/fused/novel-fusion/phase-0-design/decision-package.md。3 路径：A 全额（推荐，22 周全形态）/ B 缩范围（12 周 L1-L5）/ C 否决。5 分钟精读 §1/§3/§7/§8。截止 [日期] 23:59，YAML 模板见 §10，发至 [orchestrator 邮箱] 或群内 @[你的名字]。
```

### §2.2 Slack DM 版（≤100 字，私聊 1 个 IC）

```
novel-fusion V1.2 决策投票：11 票决定是否启动 Phase 1（22 周）。材料：decision-package.md §1/§3/§7/§8（5 分钟）。3 路径：A 全额 / B 缩范围 / C 否决。截止 [日期] 23:59。YAML 模板见 §10，发我即可。
```

### §2.3 Telegram / Email subject + 1-line pitch（最短）

**Subject**: `[V1.2] novel-fusion 11 题投票 · 截止 [日期]`
**Body（1 行）**: 5 分钟读 `decision-package.md` §1/§3/§7/§8，11 票决定 Phase 1 启动与否；YAML 见 §10，截止 [日期]。

---

## §3 同步会议召集模板

### 会议邀请正文

```
会议主题：[V1.2 决策圈同步会] novel-fusion Phase 0 投票
时长：严格 5 分钟（300 秒）
主持：[你的名字]

【候选时间窗】（请在 [回复截止日期] 前回复偏好，5 票同选自动确认）
1. [时间选项 A] · [日期] · 线上（[会议链接]，主选）
2. [时间选项 B] · [日期] · 线下（[会议室地址]）
3. [时间选项 C] · [日期] · 线上（[备用会议链接]）

【议程 · 5 分钟严格计时】（直接引用 decision-meeting-script.md）
- 0:00–0:30 · 开场 + 一句话提案（模板 A/B/C 选 1）
- 0:30–1:00 · 状态确认（5 个数字 + 校验）
- 1:00–3:30 · 11 题快速投票（每题 13.6 秒，节奏铁律）
- 3:30–4:30 · 反对意见（最多 3 人，每人 30 秒）
- 4:30–5:00 · 整体决议（A / B / C）+ 派 action

【参与人 · V1.2 决策圈 5 名】
1. [决策者 1 名字] <[角色，如 judge]>
2. [决策者 2 名字] <[角色，如 monitor]>
3. [决策者 3 名字] <[角色，如 orchestrator]>
4. [决策者 4 名字] <[角色，如 executor]>
5. [决策者 5 名字] <[角色，如 analyzer]>

【会前准备 · 每位投票者应读完的 1 页 onboarding】
- **必读 1 页**: `decision-handoff.md`（3 分钟版） — 含 11 题简表 + 3 路径 + 3 步决策法
- **选读 1 页**: `decision-package.md` §7 — 11 个开放问题表格（带默认推荐 + 影响）
- **选读 1 页**: `decision-meeting-script.md` — 主持稿速查表（会前 1 分钟扫一眼计时节点）

未完成 `decision-handoff.md` 预读的成员请在会议开始前 30 分钟补读，否则按弃权计。
```

---

## §4 投票截止时间建议

| 模式 | 推荐截止 | 计算方式 | 例（假设群发日期 = [发出日期]） |
|---|---|---|---|
| **异步模式** | 文档群发后 **7 天** | T+7 23:59 | 群发 [发出日期] → 截止 [截止日期] 23:59 |
| **同步模式** | 会议开始前 **30 分钟**预读 | 会议 T - 30 min | 会议 [会议时间] → 预读截止 [会议前 30 分钟] |
| 紧急复议（仅异常） | 收到反对意见后 **24 小时** | T+24h 内重启 | 不进入常规投票，仅路径 C / 部分弃权场景触发 |

**说明**：

- **异步 7 天** = 5 个工作日 + 2 天周末缓冲，决策者可分散精读；
- **同步 30 分钟预读** = 仅适用于已完成 `decision-handoff.md` 预读的成员，否则强制降级为异步；
- **紧急复议 24 小时** = 仅 orchestrator 触发，不在常规排期窗口内；
- **超时未提交** = 默认 `abstain`，计入 quorum 但不参与多数决。

---

## §5 投票结果提交流程

### Step 1 · orchestrator 收集投票（截止后 1 小时内）

- 收集 5+ 份 YAML 投票原文（来源：邮件 / Slack / 飞书 / 直写 `decision-result.md`）
- 原文逐字写入 `decision-result.md` §1「投票原文区」，按提交时间排序
- 缺失项标记为 `abstain`；超时未提交视为 `abstain`

### Step 2 · orchestrator 汇总决议（24 小时内）

- 读 §1 投票原文，按 simple-majority 规则汇总 11 题结果
- 按以下判定规则生成整体决议：

| 整体决议规则 | 触发条件 | 路径 |
|---|---|---|
| 11 题 ≥ 9 题按推荐项通过 | strong consensus | **A · 全额通过** |
| Q1+Q3+Q4+Q11 全过 + Q10 = partial_12week | minimum viable | **B · 缩范围通过** |
| Q1 = no | hard veto | **C · 否决 / 暂缓** |
| 其他组合（弃权过多 / 矛盾票） | indeterminable | 1 周内走 orchestrator 复议（**不写入 decision-result.md**） |

- 写入 `decision-result.md` §2「决议汇总区」

### Step 3 · orchestrator 切 task 状态（48 小时内）

- 更新 `task.json`：

| 路径 | `task_status` |
|---|---|
| A 全额 | `passed_v12_decision` |
| B 缩范围 | `partial_pass` |
| C 否决 | `rejected` |
| 复议 | `v12_reconsideration` |

- `git commit decision-result.md` + 更新后的 `task.json`（commit message: `[V1.2] novel-fusion Phase 0 决议 = <路径 A/B/C>`）

### Step 4 · orchestrator 通知 4 个 subagent（72 小时内）

| 路径 | executor | judge | analyzer | monitor |
|---|---|---|---|---|
| **A 全额** | 启动 Phase 1 `task_create`（4 周 L1+L2+L3） | 签发 JudgeResult `pass` | 启动 Phase 1 风险归档 | 重置观测窗口至 Phase 1 sprint |
| **B 缩范围** | 启动 Phase 1-3 `task_create`，跳过 Phase 4-5 | 签发 JudgeResult `partial_pass` | 启动 Phase 1-3 风险归档 | 重置观测窗口至 Phase 1 sprint |
| **C 否决** | 归档全部 Phase 0 工件至 `archived/` | 签发 JudgeResult `rejected` | 封存 novel-fusion 概念 | 保持现状观测（不动规则） |

**30 天复议窗口**：所有与会者可在决议公示后 30 天内通过 orchestrator 通道提 override，超期则决议归档封存。

---

> **本召集令由 skill-evolution-orchestrator 起草于 2026-07-03，归档至 `novel-fusion/docs/voting-call.md`**。
> **截止日期、决策圈成员名单、会议链接**：均由发起人在发出前用 `Ctrl+H` 替换 `[BRACKET]` 占位符。