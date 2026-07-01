# ADR-015: judge_agent Planner 阶段 + `preflight_plan` 子文档

> **状态**: 已采纳(V1.1.0-pre)
> **日期**: 2026-07-01
> **影响范围**: judge_agent 行为层 + `shared/JudgeResult.schema.md` 契约层 + Factory 子系统

## 背景

V1.0 的 `skill-evolution-judge` 流程是线性的:

```
任务接收 → 七重审核 → 签发 JudgeResult → executor 落地
```

这种"审完即签"的模式在 L1 简单变更场景下足够,但在 L2/L3/L4 复杂场景下暴露出三个问题:

1. **缺乏前瞻蓝图**:executor 拿到 `JudgeResult` 后,只能根据 `action` / `verification` 字段「按部就班」执行,缺乏对「执行步骤 / 验证门 / 回滚向量」的整体规划。一旦 executor 调度失败(比如成本超支、actor 不在线),需要人工介入重新规划,延迟大。
2. **回滚策略不显式**:V1.0 的 `rollback_on_breach: true` 是一行 boolean,executor 拿到后默认「指标越界即回滚」,但回滚到哪一版、用什么方式回滚,完全靠 executor 内部实现,审计可追溯性弱。
3. **Cost 估算缺位**:executor 实际跑起来后才发现 cost 估算不准,触发 rules.cost.budget 超支后,无法提前预警。

候选方案有三:

| 方案 | 描述 | 优点 | 缺点 |
|---|---|---|---|
| **A · 显式 Planner 子阶段(本次决策)** | 在 judge 内 Step 1.5 引入 Planner,产出 `preflight_plan` 子文档,挂载到 `JudgeResult.preflight_plan` | 前瞻性 / 回滚向量显式 / cost 估算前置 | judge 流程多一步,小幅增加 P50 时延 |
| **B · 完全靠 executor 自规划** | 不动 judge,executor 收到 `JudgeResult` 后自生 plan | 零改动 | 回滚策略不显式 / cost 估算缺位 / 审计追溯性弱 |
| **C · 引入独立 Planner agent** | 新建 `skill-evolution-planner` agent,与 judge 并列 | 职责最清晰 | 9 个 subagent 变 10 个,三权分立打破(原本是"监控/分析/裁判/执行/审计"五权,加 Planner 变六权) |

## 决策

**采用方案 A:在 `skill-evolution-judge` 内 Step 1.5 引入显式 Planner 阶段,产出 `preflight_plan` 子文档,挂载到 `JudgeResult.preflight_plan`(optional 字段)**。

### 1. 字段定义

详见 `shared/JudgeResult.schema.md` §2.5。

```typescript
interface PreflightPlan {
  steps: Array<{
    actor:            string;   // "executor" | "auditor" | "orchestrator" | ...
    action:           string;
    estimated_cost:   number;   // USD
  }>;
  gates: Array<{
    metric:    string;
    threshold: number;
  }>;
  rollback: {
    vector: string;            // e.g. "executor:snapshot:rollback_to:<previous_task_id>"
  };
}
```

字段约束:`steps[] ≤ 10`,`gates[] ≤ 5`,`rollback.vector ≤ 200` 字符。

### 2. 触发条件

满足以下任一条件时,自动进入 Planner 阶段:

- 任务 `level ∈ {L2, L3, L4}`(高风险变更)
- `change_plan.factory_metadata.kind ∈ {refine, fusion, workflow}`(Factory 任务)
- analyzer 在 ChangePlan 中显式 `requires_planner: true`

L1 简单任务 + 非 Factory 任务默认不触发,保持 V1.0 行为。

### 3. 降级路径

- 字段缺失 / 类型错误 → 静默降级,`preflight_plan` 不挂载,走 V1.0 行为
- 长度超上限 → 静默降级,不发 warning
- Planner 阶段异常 → 同上

降级而非阻断,确保不破坏 V1.0 兼容。

### 4. 与 `evaluation_report` 的并存关系

`preflight_plan` 与 `evaluation_report` 字段**并存但独立**:

| 字段 | 时机 | 语义 |
|---|---|---|
| `preflight_plan` | 七重审核**前**(Planner 阶段) | "将要如何执行"(前瞻) |
| `evaluation_report` | 七重审核**后**(§8 acceptance_verify) | "执行结果是否被接受"(回顾) |

二者**不交叉耦合**,校验逻辑独立:

- `preflight_plan` 校验:由 `check_judge_result.py` 独立 block 校验(steps/gates/rollback 结构)
- `evaluation_report` 校验:由 `check_judge_result.py` 独立 block 校验(acceptance_passed 等)
- 两者**不互相引用**,Planner 失败不影响 §8 验收,§8 失败不影响 Planner

## 理由

1. **决策的核心动机**:让 executor 拿到 `JudgeResult` 后有显式蓝图可依,降低调度失败率,提升回滚可追溯性。
2. **考虑了哪些替代方案,为什么否决**:
   - 方案 B(完全靠 executor 自规划):否决理由是回滚策略不显式 / cost 估算缺位 / 审计追溯性弱。
   - 方案 C(引入独立 Planner agent):否决理由是打破三权分立五权架构(详见 ADR-001),9 subagent 变 10 subagent 维护成本高。
3. **与已有 ADR 的关系**:
   - 引用 ADR-001(三权分立):Planner 阶段挂在 judge 内,不打破五权架构。
   - 引用 ADR-002(rules.json 唯一源):Planner 数值阈值(steps/gates/vector 长度上限)写在本 ADR,跨 agent 同步审查时不依赖 rules.json。
   - 引用 ADR-009/010(Factory 7 角色):Planner 是 judge §8 acceptance_verify 的**前置**,不替代 §8。
   - 引用 ADR-012(知识库):Planner 阶段可选用 `vector_index` / `graph-cache` 做 L3 借鉴的 blast radius 评估(类似 ADR-005 Graphify 模式)。

## 后果

**好处**:

- executor 拿到显式 `preflight_plan`,调度确定性提升
- 回滚策略可追溯(auditor 镜像读取 `rollback.vector`)
- cost 估算前置,提前预警 rules.cost.budget 超支
- V1.0 完全兼容(降级路径)

**代价 / 风险**:

- judge 流程多一步,P50 时延小幅增加(< 100ms,纯本地计算)
- `preflight_plan` 字段如果挂错(比如 steps.actor 写错),executor 调度失败
- 长期维护成本:10 个字段(1 steps[] + 1 gates[] + 1 rollback)需要跨 agent 同步

## 副作用与缓解

### R1: schema MAJOR 矛盾

**问题**:在 V1.0 时期,`JudgeResult` 9 字段 + status 已固化(详见 `shared/JudgeResult.schema.md` §2)。新增 `preflight_plan` 字段,需要判断是 MAJOR 还是 MINOR。

**判断**:根据 `shared/JudgeResult.schema.md` §5.1 semver 规则:

- MAJOR(不兼容):字段重命名、字段删除、字段类型变更、状态机分支调整、新增必填字段。
- **MINOR(兼容)**:新增可选字段(如 `preflight_plan`)、新增枚举值。

`preflight_plan` 是 **optional 字段**(可缺省,缺省时降级为 V1.0 行为),属于 MINOR 变更。`evaluation_report` 同样是 optional,也是 MINOR。

**缓解**:本 ADR 显式标注"MINOR 扩展",在 schema header 中把版本号从 v1.0.0 升级到 v1.1.0-pre,触发 5 Agent 同步审查窗口(48h 冷静期,详见 `shared/JudgeResult.schema.md` §5.2)。

### R2: Planner 阶段阻断风险

**问题**:Planner 阶段如果硬阻断(比如 steps 长度超上限直接驳回),会破坏 V1.0 兼容。

**缓解**:**降级而非阻断**(详见决策 §3)。所有失败路径都走「不挂载 preflight_plan,继续七重审核」。

### R3: cost 估算失真

**问题**:`estimated_cost` 由 judge 估算,可能与 executor 实际 cost 偏差大。

**缓解**:`estimated_cost` 是 advisory 字段(只用于预警,不做硬约束)。executor 实际 cost 由 `rules.cost.budget` 与 `proactivity/cost.jsonl` 真实记账,二者口径独立。

### R4: rollback.vector 格式不统一

**问题**:`rollback.vector` 是自由文本字符串,不同 judge 写出的格式可能不一致(executor 解析时出错)。

**缓解**:规定统一格式 `<actor>:<action>:<target>`,例如 `executor:snapshot:rollback_to:<previous_task_id>`。schema 校验脚本(`check_judge_result.py`)仅校验长度 ≤ 200 字符,不做严格格式校验(避免过度耦合)。

## 关键设计决策(已写死)

1. **`preflight_plan` 是 optional** — 缺省/异常时降级为 V1.0 行为,**不阻断签发**。
2. **Planner 阶段挂在 judge 内 Step 1.5** — 不新建独立 agent,保持五权架构。
3. **与 `evaluation_report` 校验独立** — 两者互不引用,`check_judge_result.py` 独立校验块。
4. **字段上限写在本 ADR** — steps ≤ 10 / gates ≤ 5 / vector ≤ 200 字符;不依赖 rules.json(避免规则变更影响 schema)。
5. **MINOR 升级** — schema 版本 1.0.0 → 1.1.0-pre,触发 48h 冷静期。

## 何时重评估

- 当 `preflight_plan` 字段被 80% 以上 L1 任务默认带挂(说明 L1 也需要 planner,需要扩展)
- 当 executor 报告 `preflight_plan` 实际利用率 < 30%(说明该字段价值低,可考虑降级为 advisory 注释)
- 当 `evaluation_report` 与 `preflight_plan` 出现交叉耦合需求(需要重新评估字段独立性假设)

## 替代方案(已否决)

详见背景节候选方案表 + 理由节第 2 条。

## 与其他 ADR 关系

| ADR | 关系 |
|---|---|
| ADR-001(三权分立) | Planner 阶段挂在 judge 内,不打破五权架构 |
| ADR-002(rules.json 唯一源) | 字段上限写在本 ADR,跨 agent 同步审查时不依赖 rules.json |
| ADR-005(Graphify advisory) | Planner 阶段可选用 graph-cache 做 L3 blast radius 评估(可选) |
| ADR-009(Factory 挂载) | Planner 是 Factory 任务的推荐前置 |
| ADR-010(6 模块复用) | Planner 阶段复用 `scripts/check_judge_result.py` 做字段校验 |
| ADR-012(知识库) | Planner 可选用 vector_index / graph-cache 做 cost / 路径预估 |

## 参考

- `shared/JudgeResult.schema.md` §2.5(`PreflightPlan` interface 定义)+ §5(MINOR 规则)
- `docs/FACTORY-CONVENTION.md` §2.4(`preflight_plan` schema 块)
- `.claude/agents/skill-evolution-judge.md` §"How you work" → Step 1.5 Planner 阶段
- `scripts/check_judge_result.py` 独立校验块
- `scripts/__fixtures__/judge_result_with_planner.fixture.json`
- `docs/runbooks/judge-planner-stage.md`(reviewer 端 SOP)

## 待办

- [ ] 5 Agent 同步 patch `agent.md`(48h 冷静期):judge / executor / analyzer / orchestrator / auditor
- [ ] `proactivity/co_evolution_log.jsonl` 记录本次 MINOR 升级事件
- [ ] V1.1.0 正式发布时,移除 schema header 的 `-pre` 后缀
- [ ] 季度回顾:Planner 阶段实际利用率、cost 估算偏差、rollback.vector 解析失败率
