# Runbook: judge_agent Planner 阶段(`preflight_plan` 子文档)

> **适用版本**:V1.1.0-pre
> **触发场景**:reviewer / auditor 收到带 `preflight_plan` 字段的 `JudgeResult`,需要判断 plan 合理性
> **响应时效**:reviewer 校验 ≤ 5 min;落地 reviewer 校验 ≤ 10 min
> **关联**:`shared/JudgeResult.schema.md` §2.5 + ADR-015 + `.claude/agents/skill-evolution-judge.md` §"How you work" Step 1.5

## 1. 什么是 Planner 阶段

V1.1 起,`skill-evolution-judge` 在"任务接收"与"七重审核"之间新增 **Step 1.5 Planner 阶段**(详见 ADR-015)。该阶段产出 `preflight_plan` 子文档,挂载到 `judge_result.preflight_plan`(optional)。

**核心目的**:
- 显式给出执行蓝图(steps / gates / rollback)
- 让 executor 拿到 `JudgeResult` 后不需要重新规划
- 让 auditor 可追溯(回滚向量显式,不再隐藏在 executor 内部)

**核心原则**:
- **可选字段**:缺省/异常时降级为无 planner 模式,不影响签发
- **不替代七重审核**:Planner 产出不构成"合规凭证",七重审核仍需独立执行
- **与 `evaluation_report` 独立**:Planner 失败不影响 §8,§8 失败不影响 Planner

## 2. 何时要求 `preflight_plan`

reviewer 在以下场景应**要求**(而非可选) JudgeResult 携带 `preflight_plan`:

| 任务类型 | level | factory_kind | 是否要求 `preflight_plan` |
|---|---|---|---|
| 普通 L1 pain 修复 | L1 | pain | **可选**(V1.0 行为) |
| L2 规则追加 | L2 | pain | **推荐**(高风险变更) |
| L3 跨技能借鉴 | L3 | pain | **要求**(必须含 rollback.vector) |
| L4 人工审批 | L4 | pain | **要求**(必须含 rollback.vector) |
| Refine 任务 | L1 | refine | **推荐** |
| Fusion 任务 | L3 | fusion | **要求** |
| Workflow 任务 | L1-L3 | workflow | **要求** |
| Archive 唤醒 | L1_ARCHIVE_WAKEUP | archive_wakeup | **要求**(必须含 rollback.vector) |

**判定原则**:当 `level ∈ {L2, L3, L4}` 或 `factory_kind ∈ {refine, fusion, workflow}` 时,**要求**带 `preflight_plan`。

## 3. 校验流程(5 min)

reviewer 收到 `JudgeResult` 后,按以下步骤校验 `preflight_plan`:

### 3.1 字段存在性(1 min)

```bash
# 1. 用 check_judge_result.py 自动校验
python scripts/check_judge_result.py --path <judge_result_path>

# 2. 检查 preflight_plan 是否存在
jq '.preflight_plan' <judge_result_path>
```

**判定**:
- 字段不存在 → 检查任务 level / factory_kind;若在 §2 表中标"要求"或"推荐",则要求 judge 补挂
- 字段存在 → 继续 §3.2

### 3.2 结构合规性(1 min)

| 检查项 | 不通过处理 |
|---|---|
| `steps[]` 长度 ≤ 10 | 降级路径已处理(由 check_judge_result.py 静默降级),reviewer 只需记录 |
| `gates[]` 长度 ≤ 5 | 同上 |
| `rollback.vector` 长度 ≤ 200 字符 | 同上 |
| `steps[].actor` 必填 | 报错(actor 缺失 = 调度目标不明) |
| `gates[].metric` 必填 | 报错(metric 缺失 = 验证门不可执行) |
| `rollback.vector` 必填(若 rollback 存在) | 报错(回滚向量缺失 = 失败兜底失效) |

**判定**:
- 任一报错 → 走"打回 judge 重写"流程
- 全部通过 → 继续 §3.3

### 3.3 语义合理性(3 min)

reviewer 手动检查以下语义项(自动校验无法覆盖):

| 检查项 | 判定标准 |
|---|---|
| `steps[].actor` 在合法集合内 | `executor` / `auditor` / `orchestrator` / `monitor` / `analyzer` / `judge` / `human` |
| `steps[].action` 与 `level` 匹配 | L1 → `modify_param` / `param_update`;L2 → `apply_rule`;L3 → `cross_skill_absorb`;L4 → `await_human_review` |
| `gates[].metric` 在 `verification.metrics[]` 中 | 必须对齐,否则回滚门无意义 |
| `gates[].threshold` 在 `verification.thresholds{}` 中 | 必须对齐,否则验证门判定无依据 |
| `rollback.vector` 格式正确 | `<actor>:<action>:<target>`,target 字段填 `previous_task_id` 或具体锚点 |
| `steps[].estimated_cost` 合理性 | 与 `rules.cost.budget.monthly_remaining_usd` 对比,单步 cost 不超过月度预算 10% |

**判定**:
- 任一不合理 → 打回 judge 重写(附 remediation:`preflight_plan.${field} 不合理: ${具体问题}`)
- 全部合理 → 签收,继续走七重审核

## 4. 何时丢弃 `preflight_plan`

以下场景 reviewer 应**主动丢弃** `preflight_plan`,走 V1.0 无 planner 模式:

1. **字段类型错误**: `preflight_plan` 存在但不是 object
2. **长度超上限**: `steps > 10` 或 `gates > 5`(由 check_judge_result.py 报错后)
3. **必填子字段缺失**: `steps[].actor` / `gates[].metric` / `rollback.vector` 缺失
4. **Planner 阶段异常**: 任务卡在 Step 1.5 超时(> 30s)
5. **schema 冲突**: `preflight_plan` 与 `evaluation_report` 出现交叉引用(违反 ADR-015 不耦合原则)

**丢弃流程**:

```python
# reviewer 端伪代码
judge_result = load_judge_result(path)
if judge_result.get("preflight_plan") is not None:
    if not validate_preflight_plan_structure(judge_result["preflight_plan"]):
        # 走"丢弃"路径:删除字段,继续审核
        del judge_result["preflight_plan"]
        log_to_audit("preflight_plan 丢弃: <原因>")
```

**审计要求**:每次丢弃必须写 `proactivity/audit.log` 一行,字段:
- `event: "preflight_plan_dropped"`
- `task_id: <task_id>`
- `reason: <结构错误|超上限|冲突>`
- `reviewer: <human | agent_name>`

## 5. 与 §8 acceptance_verify 的协同

| 字段 | 时机 | 校验方 | 校验脚本 |
|---|---|---|---|
| `preflight_plan` | 七重审核**前** | reviewer(judge 内 Step 1.5) | `check_judge_result.py` 独立 block |
| `evaluation_report` | 七重审核**后** | judge(§8 acceptance_verify) | `check_judge_result.py` 独立 block |

**关键约束**:
- `preflight_plan` 失败**不**影响 §8 校验
- `evaluation_report` 失败**不**影响 Planner 阶段
- 二者**不交叉引用**:`preflight_plan.steps[]` 不引用 `evaluation_report.checked_rules[]`
- 校验脚本两个 block 互不调用,独立运行

## 6. 异常处理

| 异常 | 处理 |
|---|---|
| `preflight_plan` 字段是 array 而非 object | 静默降级(丢弃) + audit log |
| `preflight_plan.steps[].estimated_cost` 是 string 而非 number | 静默降级(丢弃) + audit log |
| `preflight_plan.rollback.vector` 含特殊字符(`\n` / `\t` / `\0`) | 静默降级(丢弃) + audit log |
| `preflight_plan` 与 `evaluation_report` 字段冲突(同名) | **hard fail**:check_judge_result.py 报错 |
| tasks 缺 `preflight_plan` 但 level=L3 | 走"打回补挂"流程(reviewer 主动要求) |

## 7. 排查命令

```bash
# 1. 查任务当前状态
python scripts/bus.py get <task_id>

# 2. 看 JudgeResult 详情(关注 preflight_plan 字段)
cat .workspaces/skill-evolution/tasks/<task_id>.json | jq '.judge_result.preflight_plan'

# 3. 校验 JudgeResult(含 preflight_plan)
python scripts/check_judge_result.py --path .workspaces/skill-evolution/tasks/<task_id>.json

# 4. 查历史 Planner 阶段丢弃记录
grep "preflight_plan_dropped" .workspaces/skill-evolution/proactivity/audit.log
```

## 8. 相关文档

- `shared/JudgeResult.schema.md` §2.5(`PreflightPlan` interface)+ §5.1(MINOR 规则)
- `docs/architecture/adr/015-judge-planner-mode.md`(决策动机 / 副作用)
- `docs/FACTORY-CONVENTION.md` §2.4(`preflight_plan` schema 块)
- `.claude/agents/skill-evolution-judge.md` §"How you work" Step 1.5(产出逻辑)
- `scripts/check_judge_result.py` 独立校验块
- `scripts/__fixtures__/judge_result_with_planner.fixture.json`(双字段并存合法示例)
- `docs/runbooks/test-and-evaluate-failure.md`(`evaluation_report` 失败兜底,与本 runbook 配对)
