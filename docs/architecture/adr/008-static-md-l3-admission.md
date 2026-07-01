# ADR-008: 静态 Markdown 资源的 L3 跨技能吸收——必须先包装为可调用 Skill

> 状态:已采纳
> 日期:2026-06-30
> 影响范围:团队协作层(数据层 + 跨层)

## 背景

L3 cross_skill_absorb 的准入闸门(`rules.json.l3_admission`)有 4 项检查(`shared/RULE-FILE-CONVENTION.md` §3):

| 字段 | 阈值 | 性质 |
|---|---|---|
| `source_success_rate` | ≥ 0.95 | **运行时成功率** |
| `min_sample_size` | ≥ 100 | **运行时调用样本** |
| `stability_hours` | ≥ 72 | **运行时稳定时长** |
| `similarity_threshold` | ≥ 0.80 | 静态可计算 |

前 3 项是**运行时指标**,只对「被 Mavis 调用的 Skill」有意义。

**痛点**:`test_l3_a1b2c3`(2026-06-30)证明——很多有价值的源资产是**纯静态 Markdown 资源**,它有方法论、有 wiki、有 SSOT,但**没有任何运行时调用记录**。例如 `ai-video-pipeline/SKILL.md`:

- 684 行方法论 SSOT
- 23 个 A 级 wiki 条目
- 8 章节结构化知识
- 14 个触发关键词
- **但 `bus` 配额统计显示 `min_sample_size = 0/100`、`stability_hours = 0/72`**

按现行闸门规则,这类源**永远过不了 Judge ⑥ l3_admission**,即便它内容质量比某些已注册 Skill 更高。

**不决策的后果**:
1. L3 跨技能吸收被锁死在「只能从已有 Skill 池里挑」,知识沉淀单向流失
2. 看似权威的 Markdown 资源无法进入自动进化流水线,只能走人工抄写
3. 「看起来权威」的死文档可能绕过 review 直接被吸收(若人工豁免口子开太大)

## 决策

**「静态 Markdown 资源」不能直接作为 L3 cross_skill_absorb 的 `source_skill_id`**。必须先满足以下任一前提:

### 路径 A:包装为可调用 Skill(推荐)

把 Markdown 资源包装成 `~/.mavis/agents/<name>/agent.md`,让 Mavis 能 `query("§A")` 之类的形式调用它。

- **优点**:累积真实运行指标,过闸门是自然的(满足 source_success_rate / min_sample_size / stability_hours 三项)
- **代价**:需要写最小可执行 stub(预估 30-60 分钟工作量)
- **适用**:有耐心等 72 小时自然冷启动的编排者

### 路径 B:人工证据豁免(折中)

通过 `remediation` 通道提交 `manual_evidence`:

- `sample_size_provenance` — 引用 23 个 wiki / 684 行 SSOT / 14 触发关键词等静态证据
- `stability_observation_log` — 引用 commit history + review history 证明稳定性
- Judge 在 ⑥ l3_admission 接受 `manual_evidence` 时,**显式升级为 approved 并打上 `[MANUAL_EVIDENCE]` 标签**
- **优点**:保留强制 L3 触发能力(force_trigger + 人工证据双通道)
- **代价**:每次跨技能吸收都要走人工通道,不可重复
- **适用**:急需立即吸收、但源质量已被人工审计过的情况

### 路径 C:降级 L4 core_logic_fix(最稳)

不通过 L3 路径,把内容当 L4 `core_logic_fix` 走人工审批:

- **优点**:完全绕开 L3 数据门槛,直接人工 review
- **代价**:失去 L3 影子灰度的安全网(ADR-006)
- **适用**:接受人工审批作为质量门、不需要自动灰度的情形

## 理由

### 为什么不允许「直接当 source_skill_id」?

| 问题 | 严重性 |
|---|---|
| 无法验证源是「好源」 | **高** — L3 的核心假设是源已经证明稳定 |
| 配额语义被破坏 | 中 — 静态资源无法被 bus 统计调用次数 |
| 知识沉淀可追溯性差 | 中 — 不知道谁在用、用了多久 |
| 容易让「看似权威」的死文档污染 L3 流水线 | **高** |

### 路径对比表

| 维度 | A(包装) | B(人工) | C(L4) |
|---|---|---|---|
| 真实性 | 真实运行数据 | 人工声明 | 不需要运行数据 |
| 可重复性 | 自动累积 | 每次人工 | 每次人工 |
| 影子灰度 | 完整(ADR-006) | 完整(ADR-006) | 无(人工审批替代) |
| 长期可维护 | Skill 持续维护 | 文档易过期 | 一次性 |

### 证据:test_l3_a1b2c3

- **源 ai-video-pipeline**:684 行 SSOT / 23 wiki / 14 触发关键词 / 8 章节
- **Mavis 注册 wrapper**:已写好(`~/.mavis/agents/ai-video-pipeline/agent.md`),理论上可被 query
- **但 bus 配额统计显示**:`min_sample_size=0/100`、`stability_hours=0/72`
- **Judge ⑥ 拦截**;rejected 不消耗配额;可重试(00-TEST-SUMMARY.md §5)

**结论**:测试证明当前架构对「有价值的静态资源」过于严苛——本 ADR 通过路径 A/B/C 给出 3 种工程解。

### 与 ADR-007(force_trigger 边界)的衔接

ADR-007 已经明确:**`force_trigger` 是「流程启动豁免」而非「数据门槛豁免」**——准入硬数据必须由真实运行累积(00-TEST-SUMMARY.md §4.3,⑦ 项不能豁免)。本 ADR 在此基础上延伸:

- **不豁免数据本身,但提供「让静态资源满足数据条件」的工程路径**(路径 A)
- **不破坏闸门语义,但提供「人工证据替代」的合规口子**(路径 B,带 `[MANUAL_EVIDENCE]` 标签可审计)
- **不绕过状态机,但提供「降级 L4」的合法路径**(路径 C)

三者都尊重 ADR-002(规则唯一源)、ADR-006(L3 异步灰度)、ADR-007(force_trigger 不豁免数据)三条硬约束。

## 后果

**好处**:

- 保护 L3 流水线的「源必须是已验证好 Skill」前提
- 给「看起来权威但未注册」的资源一条合理化路径
- 沉淀「静态资源 → 活跃 Skill」的工程模式(可复用)
- 路径 B 的 `[MANUAL_EVIDENCE]` 标签保留可审计性(谁在什么时候豁免了谁,一查就知道)

**代价 / 风险**:

- **路径 A**:增加了 L3 跨技能吸收的前置成本(写 stub 30-60 分钟)
- **路径 B**:引入人工通道,破坏 L3 的「全自动」理想;每次都要走人工,**累积效应差**
- **路径 C**:失去影子灰度保护,所有风险由 L4 人工审批承担
- **规则表面扩张**:未来若加白名单字段(`l3_admission.static_md_paths`),需要更新 RULE-FILE-CONVENTION.md §3

**中和措施**:

- 提供 decision tree(见下)帮助编排者选路径
- 路径 A 的 stub 模板沉淀为可复用 artifact,后续 Skill 包装只需 10 分钟
- 路径 B 的 manual_evidence 格式固化在 `JudgeResult.schema.md`,减少每次重写

## 关键设计决策

- **三条路径并存,不强制只走 A** —— 不同场景下 B 和 C 都有合理性
- **路径 B 必须带 `[MANUAL_EVIDENCE]` 标签** —— 杜绝静默放水,审计可查
- **路径 C 与 L3 状态机解耦** —— L4 走独立审批通道,不占用 L3 配额
- **`source_skill_id` 字段语义** —— 「可被 Mavis query 的活跃 Skill」,不包括纯静态资源(本 ADR 显式定义)

## 何时重评估

- 当 `l3_admission` 4 项阈值整体下调(例如 sample_size 改 50)时——静态资源更容易过闸门,本 ADR 的路径 B 可能退化为多余
- 当 Mavis 支持「静态资源自动 query 并累积调用次数」时——路径 A 与「直接当 source_skill_id」边界模糊,需要重新定义
- 当路径 B 的人工豁免请求数 > 总 L3 任务的 30% 时——说明闸门过于严苛,应下调阈值而非依赖人工

## 替代方案(已否决)

### 拒绝:放宽闸门数值(如 `source_success_rate` 改 0.50)

- 破坏 L3 核心安全假设(ADR-002 规则唯一源)
- 让「未验证的源」进入自动流水线,与 ADR-007 哲学冲突

### 拒绝:新增 `static_md_admission` 标志

- 增加规则表面,但没解决「运行时数据真实性」问题
- 让闸门规则更碎片化(规则越多,一致性越难维护)

### 拒绝:路径 B 完全静默(不贴 `[MANUAL_EVIDENCE]` 标签)

- 审计失真,无法追溯谁豁免了谁
- 与 ADR-001 三权分立「可追责」原则冲突

## Decision Tree(编排者用)

```
想用 Markdown 资源做 L3 源
  │
  ├─ 它已经在 mavis 注册且能 query？
  │   ├─ 是 → 路径 A: 等累积 ≥100 调用 + ≥72h
  │   └─ 否 → 先包装为 agent.md (预估 30-60min)
  │
  ├─ 急需立即吸收(不能等 72h)?
  │   ├─ 是 → 路径 B: 走 manual_evidence (带 [MANUAL_EVIDENCE] 标签)
  │   └─ 否 → 路径 A 更稳
  │
  └─ 接受人工审批(不需影子灰度)?
      ├─ 是 → 路径 C: 降级 L4 core_logic_fix
      └─ 否 → 路径 A 或 B
```

## 参考

- `shared/RULE-FILE-CONVENTION.md` §3 `l3_admission` 字段
- `test-runs/l3-cross-skill-absorb/00-TEST-SUMMARY.md` §4.3(force_trigger 边界)、§4.4(数据门槛阻塞)、§7(R1-R4 可执行建议)
- ADR-002(规则唯一源)——`l3_admission` 4 项必须在 rules.json
- ADR-006(L3 异步灰度)——路径 A/B 保留影子灰度
- **ADR-007(force_trigger 边界)**——本 ADR 建立在 007 的「流程启动不豁免数据门槛」基础上
- ADR-001(三权分立)——路径 B 的人工证据通道必须可审计、可追责