# ADR-009: 进化工厂挂载策略 — 在 V1.0 内核上扩展 7 个 Factory 角色

> **状态**:已采纳(V1.1 引入,待 M5 落地后归档)
> **日期**:2026-07-01
> **影响范围**:团队协作层(subagent 拓扑 + 任务流水线 + 调度路由)

## 背景

V1.0 studio 已稳定运行:5+1 subagent(Monitor / Analyzer / Judge / Executor / Auditor + Orchestrator)三权分立流水线,核心能力是「已部署 Skill 的故障观测 → 风控修复」。但用户提出新需求:**把"技能进化工厂·多Agent团队架构"挂载到现有 Studio**,新增"主动构建新 Skill + 多技能融合 + 工作流编排"三大能力。

工厂方案中提到 7 个角色:Factory Master / Skill Refine / Skill Fusion / Workflow Builder / Test & Evaluate / Warehouse Manager / Monitor & Feedback。

需要回答的关键问题是:**Factory 7 角色如何在不破坏 V1.0 内核(三权分立 / 11 状态机 / 6 模块所有权)的前提下挂载?**

候选方案有三:

| 方案 | 描述 | 优点 | 缺点 |
|---|---|---|---|
| **A · 在现有架构内扩展** | 保留 5+1 内核 + 新增 3 subagent + 扩写 3 角色 | 7 契约零改动 / 8 checker 全保留 / 改造量最小 | subagent 数不严格等于 7 |
| **B · 范式迁移到 7 Agent** | 完全替换为 Factory 7 Agent | 严格对齐用户方案 | 触犯"shared/ 7 契约零改动"硬约束 / 8 checker 大部分失效 / 回归成本极高 |
| **C · 双模式并存** | 保留 V1.0 + 新建 `SkillEvolutionFactory/` 子目录 | V1.0 100% 不变 | 跨系统调用边界需要新契约 / 评测/审计需要跨系统协作 |

## 决策

**采用方案 A:在 V1.0 内核上扩展**。具体:

### 1. 7 个 Factory 角色 → 9 个 subagent

| Factory 角色 | 落地方式 | 关键理由 |
|---|---|---|
| **Factory Master** | 扩现有 orchestrator(`.claude/agents/skill-evolution-orchestrator.md` 新增 §Factory 路由章节) | 调度路由与现有 CronCreate/thread_id/FIFO 重叠 70%,新建会造出"双调度" |
| **Skill Refine** | **新增 subagent** `.claude/agents/skill-evolution-refine.md`(sonnet) | Refine 是"用户显式优化请求",与 analyzer 的"pain 触发"入口契约不同 |
| **Skill Fusion** | **新增 subagent** `.claude/agents/skill-evolution-fusion.md`(sonnet) | Fusion 拉多 Skill baseline + diff 合并,产物形态与 L3 借鉴不同 |
| **Workflow Builder** | **新增 subagent** `.claude/agents/skill-evolution-workflow.md`(sonnet) | 输出 `workflow_config/*.json` 而非 patch,产物形态与 ChangePlan 完全不同 |
| **Test & Evaluate** | 扩现有 judge(`.claude/agents/skill-evolution-judge.md` 新增 §8 acceptance_verify 章节) | judge 七重审核已涵盖 evaluate;新建独立 Agent 会与 judge 重做 |
| **Warehouse Manager** | **拆分**:orchestrator 管路径/版本台账(扩 §Warehouse 章节),auditor 管快照完整性(扩 §Warehouse_Audit 章节) | 单点失控 vs 路径/快照分离 |
| **Monitor & Feedback** | 扩现有 monitor(`.claude/agents/skill-evolution-monitor.md` 新增 §Feedback channel,`context.trigger_source` 增 `feedback` enum) | 健康度表不能分裂 |

**subagent 总数**:V1.0 6 → V1.1 **9**。V1.0 6 份 subagent prompt **全部保留**(归档快照于 `agents/skill-evolution-*/agent.md`),Claude Code 版本在 `.claude/agents/` 下扩展。

### 2. 任务命名空间 + 6 模块复用

**沿用 `evolve-*` 前缀**(不改契约硬编码 7+ 处)。Factory 任务通过 `context.factory_kind` enum 区分:

```python
factory_kind ∈ {"pain", "refine", "fusion", "workflow", "feedback"}
# 默认 "pain"(向后兼容 V1.0)
```

**6 模块复用**:`context` / `change_plan` / `judge_result` / `execute_result` / `audit_record` / `task_status` **不动**。Factory 元数据挂在已有可扩展子字段(`change_plan.factory_metadata` / `judge_result.evaluation_report` / `audit_record.stage` 等)。

### 3. 唯一触及"宪法级代码"的改动

`scripts/state_machine.py` 中:
- `MODULE_OWNER` 全 frozenset 化(原单值字符串 → frozenset,支持 `change_plan` 多 owner)
- `VALID_OPERATORS` 追加 3 个(`refine_agent` / `fusion_agent` / `workflow_builder_agent`)
- `CANONICAL_STATES` 与 `ALLOWED_FLOW` **一行不动**

`scripts/task_update.py:63-78` 的 `assert_module_ownership` 函数体改为 `operator not in MODULE_OWNER[stage]`。`human` 通道保留(L4 人工审批)。

## 理由

### 1. 三权分立必须保留

V1.0 的核心架构原则是"决策 / 执行 / 监督绝对分立"(详见 ADR-001)。如果新增 7 个独立 subagent 持有完整权力,**会破坏三权分立**:

- Factory Master 兼任调度 + 路由 → 调度决策权
- Refine/Fusion/Workflow 各自直接落地 → 执行权
- Evaluate 单独签发 → 决策权

这会导致"自我审批"(Refine 改完自己评估)。

**方案 A 通过扩写现有 subagent**保留了三权分立:
- Refine/Fusion/Workflow Builder 仅有 **SUGGEST 权**(起草方案),签发仍走 judge
- Warehouse Manager 拆分到 orchestrator(调度侧)+ auditor(监督侧),仍属三权分立框架内
- Test & Evaluate 直接挂到 judge §8 acceptance_verify,保留决策权唯一性

### 2. shared/ 7 契约零改动是硬约束

用户已明确"shared/ 7 份契约零改动"是实施硬约束。这意味着:
- 11 状态枚举值与转换表不能动
- 6 模块所有权不能动
- 12 核心 JudgeResult 字段不能动
- 5 个 operator 枚举(Mavis 模式)不能动
- core_body_touched=false 不变量不能动

**方案 B 触发 MAJOR 升级**(5 Agent 全量审查 + 48h 冷静期),违反硬约束。

**方案 A 走 MINOR 升级**:仅在 `.claude/rules.json` 追加 `evolution_factory.*` 子块(MINOR,非契约层),其余契约文件零改动。

### 3. 改造量与回归成本

| 维度 | 方案 A | 方案 B |
|---|---|---|
| 改动契约文件数 | 0 | 7-8 |
| 新增 subagent prompt | 3 | 7 |
| 扩写 subagent prompt | 3 | 5(全部要重写) |
| 失效 checker | 0 | 5-6(全部) |
| V1.0 回归 case 失效风险 | 低(仅 1 个核心函数改) | 高(契约变更) |
| 工作量 | 7.5 工作日 | 25+ 工作日 |

方案 A 在改造量和回归成本上有压倒性优势。

### 4. Mavis + Claude Code 双模式兼容性

V1.0 的双模式部署(Mavis daemon + Claude Code subagent)不能丢。方案 A 通过"扩写现有 subagent prompt"保证双模式兼容:
- `agents/skill-evolution-orchestrator/agent.md`(Mavis 版)扩 §Factory 章节
- `.claude/agents/skill-evolution-orchestrator.md`(Claude Code 版)同步扩 §Factory 章节

方案 B 需要从零写两份 7 套 subagent,工作量翻倍。

## 副作用与缓解

| 副作用 | 触发场景 | 缓解 |
|---|---|---|
| subagent 总数不严格等于 Factory 7 角色 | 用户视角认为 1 个角色 = 1 个 subagent | 文档说明"7 角色 = 9 subagent(角色扩写合并)",`orchestrator.md` 末尾加 `## Factory 7 角色挂载映射` 章节明示 |
| orchestrator prompt 变长(8KB → 12KB) | 兼任 Factory Master 后职责更多 | Claude Code Sonnet 上下文窗口充裕,可接受 |
| Mavis 模式下 orchestrator 兼任双职责 | Mavis daemon 对 orchestrator 调度频率变化 | Mavis 配置 orchestrator 触发频率 = Factory Master 触发频率 + 原调度频率 |

## 与其他 ADR 的关系

- **遵循 ADR-001(三权分立)**:Refine/Fusion/Workflow 仅 SUGGEST 权,签发仍走 judge
- **遵循 ADR-002(规则唯一源)**:Factory 阈值加在 `evolution_factory.*` 子块,非契约本体
- **遵循 ADR-003(11 状态机)**:Factory 任务走完全相同的 11 状态流水线,差异由子字段识别
- **遵循 ADR-005(Graphify 辅助证据)**:知识库接入走 GRAPHIFY-CONVENTION 现有契约

## 待办

- [ ] M1 完成后验证 V1.0 5+1 subagent 全保留
- [ ] M2 完成后验证 9 subagent 全部部署成功
- [ ] M5 完成后更新 ADR-009 状态为"已归档"