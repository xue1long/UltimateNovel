# Runbook: pain_grade A/B/C 事件运维响应

> **适用版本**:V1.1.0
> **触发场景**:monitor 触发 pain_grade 报告后,人工 / auditor 介入
> **响应时效**:A 级 15 min 内必须响应;B 级 1 小时内;C 级无需响应
> **关联**:`skill-evolution-monitor.md` §Own + ADR-014 + `docs/FACTORY-CONVENTION.md §1.5.1`

## §1. 现象

### 1.1 A 级(跨 Skill 系统性问题)

- 路径:`.workspaces/skill-evolution/evolution_log/<YYYY-MM-DD>.thought.jsonl`
- 字段:`pain_grade=A`,且同一行内 `related_skills.length >= rules.pain_grade.level_A_cross_skill_threshold`(默认 3)
- 时间窗口:涉及的所有 Skill 报错均在最近 `rules.pain_grade.level_A_lookback_days` 天(默认 7)内
- 关键字搜索:
  ```bash
  # 找最近的 A 级事件
  grep -h '"pain_grade": "A"' .workspaces/skill-evolution/evolution_log/*.thought.jsonl | tail -20
  ```

### 1.2 B 级(单 Skill 规则/参数缺陷)

- 路径:`.workspaces/skill-evolution/evolution_log/<YYYY-MM-DD>.fault.jsonl`
- 字段:`pain_grade=B`,且 `related_skills.length == 1`(单 Skill)
- 不满足 A 的跨 Skill 共因条件
- 关键字搜索:
  ```bash
  # 找最近的 B 级事件
  grep -h '"pain_grade": "B"' .workspaces/skill-evolution/evolution_log/*.fault.jsonl | tail -20
  ```

### 1.3 C 级(纯噪声,已 drop)

- **无任何落盘痕迹**——C 级不写日志(避免污染故障库)
- 仅在 monitor 内部 `[now - level_C_transient_window_minutes, now]` 窗口内有计数
- 运维角度**无法从 evolution_log 反查 C 级事件**
- 只能通过 monitor 自身的心跳日志(`proactivity/log.md`)看到 C 级统计

## §2. A 级响应(跨 Skill 系统性问题)

**响应时效**:15 min 内必须响应

### 步骤 1:确认事件真实性(2 min)

```bash
# 1. 读 evolution_log 的 thought.jsonl 最新 5 行
tail -5 .workspaces/skill-evolution/evolution_log/$(date -u +%Y-%m-%d).thought.jsonl

# 2. 验证字段完整性(用 jq)
cat .workspaces/skill-evolution/evolution_log/$(date -u +%Y-%m-%d).thought.jsonl | \
  jq 'select(.pain_grade == "A") | {ts, skill_id, related_skills, root_signature}'

# 3. 确认 related_skills 长度 ≥ level_A_cross_skill_threshold
THRESHOLD=$(jq -r '.pain_grade.level_A_cross_skill_threshold' .claude/rules.json)
cat .workspaces/skill-evolution/evolution_log/$(date -u +%Y-%m-%d).thought.jsonl | \
  jq --argjson t "$THRESHOLD" 'select(.pain_grade == "A" and (.related_skills | length) >= $t)'
```

### 步骤 2:横向共因分析(5 min)

按 `root_signature`(通常是 stack trace hash 或 error class)做横向归因:

| 共因模式 | 排查方向 |
|---|---|
| 同一外部 backend 报错 | 检查 backend 健康度(API 限流 / DNS / TLS 证书) |
| 同一依赖库版本不兼容 | 检查 pip / npm lockfile 最近变更 |
| 同一 prompt 模板变更 | 检查 .claude/rules.json + shared/RULE-FILE-CONVENTION.md 最近 diff |
| 同一时间窗口的系统资源问题 | 检查 host CPU / memory / disk I/O 监控 |

### 步骤 3:决策路由(3 min)

| 决策 | 触发条件 | 动作 |
|---|---|---|
| **横向批改** | 共因明确是单点 backend / 依赖 / 配置 | 走 `skill-evolution-analyzer` 触发"批量归因"→ refine_agent 出 1 个 fix 覆盖所有相关 Skill |
| **临时熔断** | 共因不可快速定位 / 影响范围持续扩大 | 调 `skill-evolution-judge` 触发 circuit_breaker(基于 `rules.circuit_breaker.consecutive_failures`) |
| **降级 + 观察** | 共因可能是上游问题但短期可控 | 写 `[ADVISORY-PAINGRADE-A-DEGRADED]` 到 monitor 心跳日志,持续观察 30 min |

### 步骤 4:留痕(5 min)

- 在 monitor 的 `proactivity/log.md` 写一条审计行:`[pain_grade=A] <root_signature> <decision> <ts>`
- 如走了横向批改,在对应 analyzer 任务的 `change_plan` 内附 `cross_skill_ref: true`
- 通知 auditor(写入 `knowledge/audit.log`)做全链路留痕

## §3. B 级响应(单 Skill 规则/参数缺陷)

**响应时效**:1 小时内

### 步骤 1:定位 Skill(2 min)

```bash
# 1. 读 fault.jsonl 最新 5 行
tail -5 .workspaces/skill-evolution/evolution_log/$(date -u +%Y-%m-%d).fault.jsonl

# 2. 按 skill_id 过滤
SKILL="docx"  # 替换为实际 skill_id
grep -h "\"skill_id\": \"$SKILL\"" .workspaces/skill-evolution/evolution_log/*.fault.jsonl | tail -10

# 3. 找 B 级且痛点条件命中的事件
grep -h '"pain_grade": "B"' .workspaces/skill-evolution/evolution_log/*.fault.jsonl | \
  jq "select(.skill_id == \"$SKILL\")"
```

### 步骤 2:触发 refine 任务(由 monitor 自动派单)

B 级**不需要**人工立即介入——monitor 已经在落 fault.jsonl 后,自动按 V1.0 pain 链路派给 `skill-evolution-analyzer` 走标准 refine 流程。

人工只在以下场景介入:

| 场景 | 介入动作 |
|---|---|
| 该 Skill 已有 RUNNING 状态的 Refine 任务 | 合并到现有任务,monitor 写 `[ADVISORY-B-MERGED]` |
| 1 小时内连续触发 ≥ 3 次 B 级 | 升级为 A 级(由 monitor 自动重判),走 §2 流程 |
| Skill 在 archive 等级 | 走 archive_wakeup 链路(投递到 judge,见 `monitor.md` §Own 第四项) |

### 步骤 3:跟进 refine 任务

- 用 `scripts/task_update.py <task_id> <stage> <status> <operator>` 增量合并
- 状态机校验失败 → 写 audit_record + 不派发下游
- 详见 `docs/runbooks/refine-task-lifecycle.md`

## §4. C 级响应(无需响应)

**响应时效**:N/A

### 4.1 为什么 C 级不响应

- C 级是**纯噪声**——15 分钟内 ≤ 5 次的瞬时错误,99% 概率是网络抖动 / timeout / 临时 backend 限流
- 不落盘是为了**避免污染故障库**——`evolution_log/*.fault.jsonl` 一旦被 C 级噪声灌满,真正的 B 级故障会被淹没
- monitor 已经做了滑动窗口判断(`level_C_max_calls` 默认 5),超过这个阈值的事件会自动升级到 B 级处理

### 4.2 何时需要排查 C 级

只有当你怀疑 monitor 的 C 级窗口配置不合理时:

```bash
# 1. 读 rules.json 当前 C 级配置
jq '.pain_grade' .claude/rules.json

# 2. 看 monitor 心跳日志,统计 C 级实际触发频率
grep -c 'pain_grade.*C' .workspaces/skill-evolution/proactivity/log.md

# 3. 如果 C 级频率异常高(> 100/天)或异常低(< 1/天):
#    - 调高 level_C_max_calls → 更多事件被 drop(慎用,可能漏掉真故障)
#    - 调低 level_C_transient_window_minutes → 更短窗口 = 更严
#    - 调高 level_C_max_calls 配合调长窗口 = 放宽(默认 15min/5calls)
```

### 4.3 修改 C 级配置

1. 编辑 `.claude/rules.json → pain_grade` 块(参考 `docs/FACTORY-CONVENTION.md §1.5.1`)
2. 跑 `python scripts/check_rules_json.py --strict` 校验
3. 在 monitor 心跳日志写一行 `[ADVISORY-PAINGRADE-C-TUNED] <old> -> <new> <reason>`
4. 不需要重启 monitor——它每次启动都会重读 rules.json

## §5. 故障排查对照表

| 现象 | 可能原因 | 排查方向 |
|---|---|---|
| A 级事件频发(> 1/天) | 系统性 backend 抖动 | 优先排查外部依赖,见 §2 步骤 2 |
| B 级事件频发但 analyzer 派单失败 | `MODULE_OWNER["change_plan"]` 模块所有权校验失败 | 检查 analyzer / refine_agent 的 actor 字段 |
| C 级事件被错误地写入了 fault.jsonl | monitor 实现 bug 或 rules.json 缺失 pain_grade 块 | 跑 `python scripts/check_rules_json.py --strict` 校验;查 `proactivity/log.md` |
| evolution_log 完全无新事件 | monitor 心跳停了 / cron 配置错 | 查 `.claude/settings.json` 的 cron 字段;手动触发一次 `monitor` agent |
| `feedback_severity` 与 `pain_grade` 字段混淆 | 字段映射错误 | `feedback_severity` 是用户输入;`pain_grade` 是 monitor 输出;两者独立 |

## §6. 与其他 runbook 的关系

- `docs/runbooks/refine-task-lifecycle.md` — B 级触发的 Refine 任务完整生命周期
- `docs/runbooks/evolution-factory-onboarding.md` — Factory 整体挂载与回滚
- `docs/runbooks/evolution-log-rotation.md` — `evolution_log/*.jsonl` 的轮转与 legacy 迁移
- `docs/runbooks/test-and-evaluate-failure.md` — §8 acceptance_verify 失败兜底(B 级 refine 失败时会走到这里)
