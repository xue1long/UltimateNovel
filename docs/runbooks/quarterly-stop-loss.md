# Runbook: 季度止损触发(`quarterly_rollback_threshold` 命中)

## 现象

- 告警:`QuarterlyStopLossTriggered` 触发,本季度回滚数 ≥ `quarterly_rollback_threshold`(默认 3)
- 大盘:`stop_loss.quarterly_rollback_count` 红色告警
- 客户端:本季度后续所有 Skill 进化任务**自动进 FROZEN**,不进入 `EXECUTING`
- 日志:Auditor 自动写 `quarterly_stop_loss: true` 到 audit_record

## 背景

按 ADR-001 三权分立,Auditor 拥有"季度止损"硬约束:

- 单季度内 Skill 回滚数 ≥ `quarterly_rollback_threshold`,Auditor 自动触发全局 FROZEN
- 触发后,**所有 Skill 进化任务暂停**,等待人工复盘 + 显式解冻

这是**安全网**——避免"系统在某个 Skill 上反复出问题、反复回滚、反复重试"的死循环,强制让人介入。

## 原因(为什么会触发)

1. **某个 Skill 持续不稳定** —— 同一个 Skill 在季度内多次回滚,触发累计计数
2. **rules.json 阈值有问题** —— 阈值定得过松导致大量"半成品"上线后又回滚
3. **LLM provider 大面积波动** —— provider 升级 / 限流导致多个 Skill 同时回滚
4. **Agent 整体回归** —— 最近一次 agent.md 改动有 bug,导致产出方案质量集体下降
5. **季节性流量** —— 季度末 / 大促期间流量异常,正常 task 也被判失败

## 排查步骤

### Step 1:看本季度回滚明细(1 min)

```bash
# 看 audit_record 里所有 rollback 记录
mavis agent info skill-evolution-auditor 2>&1 | Select-String "rollback"
```

或在 audit_record 里筛:

```json
{
  "filter": "audit_record.executed.rollback = true AND created_at >= <本季度开始>"
}
```

列出回滚的 Skill + 回滚原因 + 时间。

### Step 2:识别模式(5 min)

问 3 个问题:

- **是不是同一个 Skill 反复回滚?**(单 Skill 问题 → 改 Skill 本身)
- **是不是多个 Skill 同时段回滚?**(基础设施 / Agent 问题 → 改 Agent / rules.json)
- **回滚原因是否高度雷同?**(同一根因反复触发 → 根因没修)

### Step 3:算 ROI(2 min)

| 项 | 值 |
|---|---|
| 本季度 Skill 进化成功次数 |  |
| 本季度 Skill 进化失败次数(含回滚) |  |
| 单次成功节省的人工成本(估) |  |
| 单次回滚付出的成本(估) |  |
| **季度净 ROI** |  |

如果 ROI 已经为负,**别解冻**,先重设计再继续。

### Step 4:看相关 ADR 是否需要更新(5 min)

回滚模式是否暴露了某个 ADR 的盲点?

- ADR-001 三权分立 → 是否有 Agent 越权了没被审计抓到?
- ADR-002 规则唯一源 → 阈值定得是否合理?
- ADR-003 11 状态机 → 是否有非法状态变迁没被 bus 拒绝?
- ADR-006 异步 L3 → L3 灰度是否漏掉了某些失败模式?

## 解决方案

### 场景 A:单 Skill 持续问题 → 单独封禁该 Skill

```bash
# 1. 把问题 Skill 加入 skill_blacklist(或等价机制)
# 改 rules.json 加 block:
{
  "skill_blacklist": {
    "<problem_skill>": {
      "reason": "本季度回滚 3 次,根本问题未解",
      "added_at": "YYYY-MM-DD",
      "added_by": "<reviewer>"
    }
  }
}

# 2. 校验 rules.json
& "C:\Python312\python.exe" "<项目根>\scripts\check_rules_json.py" --strict

# 3. 显式解冻全局,但该 Skill 仍被封禁
# (见下方"解冻流程")
```

### 场景 B:Agent 整体回归 → 回滚 Agent 到上一稳定版本

```bash
# 1. 找到上一个稳定版本
cd <项目根>
git log --oneline -10 agents/

# 2. 回滚有问题的 Agent
git checkout <stable_commit> -- agents/skill-evolution-<name>/agent.md

# 3. 跑全量自检
& "C:\Python312\python.exe" "<项目根>\scripts\check_all.py"

# 4. 重新注册该 Agent
mavis agent restart skill-evolution-<name>

# 5. 显式解冻
```

### 场景 C:rules.json 阈值问题 → 临时收紧 + 长期重设计

```bash
# 1. 临时收紧阈值(如 pain.failure_rate_threshold 0.15 → 0.30)
# 改 rules.json,跑 check_rules_json.py --strict

# 2. 重启受影响 Agent
mavis agent restart skill-evolution-judge
mavis agent restart skill-evolution-executor

# 3. 观察 7 天,如果回滚数大幅下降,说明阈值确实有问题,长期重设计
# 如果回滚数仍高,说明不是阈值问题,回到场景 A/B
```

### 场景 D:基础设施 / LLM provider 波动 → 等恢复 + 临时关闭自动进化

```bash
# 1. 关闭所有 cron 触发
mavis cron self skill-evolution-monitor --remove

# 2. 等基础设施恢复(provider 升级完成 / 限流解除)

# 3. 手动恢复,先跑 1 个非核心 Skill 试水
# 观察 24h,无异常再挂 cron

# 4. 显式解冻(此时 ROI 评估为正才解冻)
```

## 解冻流程

**任何解冻必须显式 + 留痕**,不能自动恢复:

```bash
# 1. 写解冻申请(贴到 audit_record)
# 内容包括:
#    - 本季度回滚原因分析
#    - 已采取的修复措施
#    - 后续 7 天的观察计划
#    - 解冻 Reviewer 签字

# 2. Auditor 确认(自动)
# 3. 解冻操作(通过 mavis CLI 或 Studio UI)
# 4. 通知所有相关方
```

## 预防措施

1. **回滚原因结构化** —— 每次回滚必须在 audit_record 里写 `rollback_reason`,不能写"被回滚"了事
2. **回滚模式月度复盘** —— 每月拉一次本月的回滚明细,识别反复回滚的 Skill,在回滚数达 2 时就预警(还没到 3)
3. **季度止损阈值合理性** —— `quarterly_rollback_threshold = 3` 是经验值,如果业务方反馈"止损太频繁",可以调到 5,但要同步承担风险
4. **解冻后 7 天观察期** —— 解冻不等于"问题已修",必须有 7 天观察期,无新增回滚才算真解冻
5. **季节性流量预案** —— 大促 / 季度末前提前收紧阈值,避免被季节性流量误触

## 升级路径

如果解冻后 7 天内**再次回滚达阈值**:

1. **进入"二级止损"** —— 整个季度不再开放自动进化,所有 Skill 改动走人工 PR
2. **架构评审** —— 召集 ADR review,识别"为什么系统本身让 Skill 容易坏"
3. **可能触发 ADR 修订** —— 如果根因指向某个 ADR 的设计缺陷,启动 ADR 修订流程

## 关联

- ADR-001 三权分立(Auditor 持有止损权,不可被 Judge / Executor 推翻)
- ADR-002 规则唯一源(`stop_loss` 阈值在 rules.json)
- ADR-003 11 状态机(止损触发后全局进 FROZEN)
- `circuit-breaker-triggered.md` — 单 Skill 熔断与季度止损的关系(单 Skill 累计达 3 次也触发季度止损)
- `l4-manual-review.md` — L4 反复被驳回也可能升级到季度止损