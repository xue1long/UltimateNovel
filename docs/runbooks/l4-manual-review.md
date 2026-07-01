# Runbook: L4 风险等级任务的人工终审流程

## 现象

- 告警:`L4ManualReviewRequired` 触发,Judge 判定任务风险等级 = L4
- 客户端:task 状态停在 `JUDGED`,等待人工确认,不进入 `EXECUTING`
- 业务方:提交了一个 Skill 改动,但系统提示"需要人工审批"
- 日志:audit_record 记录 `risk_level: L4, awaiting_human_review: true`

## 背景

按 `rules.json.skill_permission`,L4 风险等级涉及:

- 修改核心 Skill 的 `core_body`(Agent 无权碰)
- 改 thresholds.json 中的 `circuit_breaker` / `stop_loss`
- 跨多个 Skill 的协同改动
- 影响生产配置而非代码的改动

这些改动**不能由 Agent 自动执行**,必须有具名责任人审过才能放行。

## 原因(为什么会进入 L4)

1. **改 core_body** —— Analyzer 方案里包含了改 `core_body` 的步骤,自动升级到 L4
2. **跨 Skill 协同** —— Graph 查询显示影响 ≥ 3 个下游 Skill,自动升级
3. **历史多次回滚** —— 该 Skill 在过去 90 天内被回滚 ≥ 2 次,自动升级
4. **用户主动标记** —— 业务方提交时显式标记 `require_human_review: true`

## 排查步骤

### Step 1:看完整 Judge 判决(1 min)

```bash
# 找 task 的 JudgeResult
mavis agent info skill-evolution-judge 2>&1 | Select-String "<task_id>"
```

或在 audit_record 里查:

```json
{
  "task_id": "...",
  "judge_result": {
    "risk_level": "L4",
    "risk_reason": "...",
    "change_plan_summary": "...",
    "affected_skills": [...],
    "rollback_history": [...]
  }
}
```

### Step 2:理解改动影响(2 min)

```bash
# 调 Graphify 看影响范围
# (在共享会话中通过 Analyzer / Judge 调,本 Runbook 不直接调)
# query_graph("skill = '<skill_name>'", depth=2)
# get_neighbors('<skill_name>')
```

手画 / 脑画影响图:

- 直接改的是哪个 Skill?
- 受影响的下游 Skill 有哪些?
- 是否涉及生产配置(thresholds.json / cron / webhooks)?
- 是否改 core_body?

### Step 3:评估回滚成本(1 min)

- 改动后如果出问题,**多久能回滚**?(改 core_body → 难;改普通 prompt → 易)
- 回滚后业务影响多大?
- 是否有测试覆盖?

### Step 4:找人(1 min)

按改动性质找对应 reviewer:

| 改动性质 | Reviewer |
|---|---|
| 改 core_body | Skill owner + 安全负责人(双签) |
| 改 thresholds.json | SRE 负责人 |
| 跨 Skill 协同 | 各 Skill owner 全部会签 |
| 生产配置 | SRE + 业务方 双签 |

## 解决方案

### 场景 A:批准执行

```bash
# 1. 在 audit_record 写明人工审批意见
# (通常通过 mavis CLI 或 Studio UI,见 mavis --help)

# 2. 显式推进 task 到 EXECUTING
# 人工签字后,系统自动推进,无需手动

# 3. 观察执行过程
# 重点看 L3 灰度是否触发(详见 ADR-006)
```

### 场景 B:驳回(降级 / 改方案)

```bash
# 1. 在 audit_record 写明驳回理由

# 2. 建议 Analyzer 重出方案(降风险等级)
# 比如:把"改 core_body"拆成"先在沙盒里改 wrapper,跑 7 天,再考虑改 core_body"

# 3. task 回流到 ANALYZED 状态,Judge 重新判决
```

### 场景 C:驳回 + 永久封禁

```bash
# 1. 写明永久驳回理由

# 2. 把相关改动模式加入"黑名单"
# 例如:在 rules.json 加 skill_blacklist 块(如有)
# 或:在 agent.md 里给 Analyzer 加 hardcoded "不许改 core_body" 约束

# 3. task 直接进入 REJECTED,不再回流
```

## 审批模板(贴在 audit_record 里)

```
## L4 人工终审

- Reviewer:<姓名>
- Date:YYYY-MM-DD HH:MM
- Task ID:<task_id>

### 审查结论
- [ ] 批准
- [ ] 驳回,降级方案
- [ ] 驳回,永久封禁

### 改动概述
<一句话说明改了什么>

### 影响范围
- 直接改动:<skill_name>
- 下游影响:<affected_skills>
- 生产配置:<是 / 否>

### 回滚成本
- 回滚所需时间:<X 分钟>
- 回滚业务影响:<描述>
- 测试覆盖:<Y%>

### 备注
<任何 Reviewer 想留的话>
```

## 预防措施

1. **前置沟通** —— 涉及 L4 的改动,业务方在提交前先在群里说一声,提前对齐 Reviewer
2. **降低 L4 触发** —— Analyzer 的方案如果能不碰 core_body / 不跨 Skill,自动降级,降低 L4 触发率
3. **L4 案例归档** —— 每次 L4 审批都归档到 `docs/l4-decisions/`,半年复盘一次,识别"总是 L4"的模式
4. **Reviewer 轮值** —— L4 Reviewer 不要绑死一个人,设 2-3 人轮值,避免单点

## 升级路径

如果 L4 Reviewer 自己也拿不准:

1. **升到三人审** —— 拉第二个 Reviewer 进会签,两人意见一致才放行
2. **拉业务方对账** —— 业务方最清楚改动必要性,拉进来听 5 分钟
3. **冻结 task** —— 直接进 FROZEN,等下一次架构评审再决定
4. **拒绝本类改动** —— 累计 3 次 L4 都被驳回,说明业务模式本身不健康,触发 ADR 评估

## 关联

- ADR-001 三权分立(Judge 判 L4,Executor 必须等人工签字才能做)
- ADR-002 规则唯一源(L4 阈值在 rules.json.skill_permission)
- ADR-003 11 状态机(L4 进入 PENDING_HUMAN 状态,人工签字后进 EXECUTING)
- `circuit-breaker-triggered.md` — L4 反复触发可能升级到熔断
- `shared/RULE-FILE-CONVENTION.md` skill_permission 字段定义