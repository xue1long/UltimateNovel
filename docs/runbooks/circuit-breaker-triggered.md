# Runbook: 熔断器触发(`circuit_breaker_consecutive_failures` 命中)

## 现象

- 告警:`CircuitBreakerTriggered` 触发,`circuit_breaker_consecutive_failures` ≥ 3(默认阈值,见 `rules.json`)
- 大盘:近 1h 任务失败率陡升,`l3_canary.success_rate` 跌破 0.8
- 客户端:最近 3 个 Skill 进化 task 被自动 reject,task 状态停在 `REJECTED` 不进入 `DONE`
- 日志:Executor 自动写 audit_record,记录"consecutive_failures=N, circuit_breaker triggered"

## 原因(按概率排序)

1. **rules.json 阈值定得过激** —— 最近一次调阈值时改错了 block,导致正常 task 被误判失败
2. **底层 Skill 本身大规模失效** —— LLM provider 升级 / API 限流 / 模型下架,导致多个 Skill 同时失败
3. **Executor 代码 bug** —— 最近一次 Executor 改动引入了回归,导致 task 自身失败而非 Skill 失败
4. **Judge 误判** —— Judge 的判决标准过严,合法 task 被拒(详见 `l4-manual-review.md`)
5. **依赖污染** —— Monitor 采集到的"失败信号"是噪声(测试流量 / 灰度流量),污染下游判决
6. **基础设施抖动** —— Mavis daemon 重启 / 磁盘满 / 网络分区,导致 task 自身超时

## 排查步骤

### Step 1:确认是哪种熔断(30s)

```bash
# 看最近 5 个被熔断的 task 详情
mavis agent info skill-evolution-executor 2>&1 | Select-String "circuit_breaker"
```

或在 audit_record 里查 `circuit_breaker_triggered: true` 的记录,看伴随的 `frozen_reason` 字段:

- `consecutive_failures` → **Skill 失败**(场景 1/2)
- `executor_internal_error` → **Executor bug**(场景 3)
- `judge_reject_burst` → **Judge 误判**(场景 4)
- `signal_pollution` → **Monitor 信号污染**(场景 5)
- `infra_unavailable` → **基础设施**(场景 6)

### Step 2:检查 rules.json 最近改动(1 min)

```bash
# 看 rules.json 的 git diff(如果有 git 跟踪)
cd ~/.mavis/agents/skill-evolution-shared
git log --oneline -5 rules.json
git diff HEAD~5 HEAD -- rules.json
```

如果最近有改动,优先回滚到上一个稳定版本(见场景 A)。

### Step 3:检查底层 Skill 健康(2 min)

```bash
# 看每个 Skill 的最近失败率
mavis agent info skill-evolution-monitor 2>&1 | Select-String "skill_failure_rate"
```

或调 Graphify:`query_graph("skill_failure_rate > 0.2")`,定位大面积失败的 Skill。

### Step 4:检查 Executor 日志(1 min)

```bash
# Mavis daemon 日志路径视平台而定
# Linux: journalctl -u mavis-daemon --since "1h ago" | grep -E "(executor|circuit_breaker)"
# macOS: tail -f ~/.mavis/logs/daemon.log | grep executor
# Windows: Get-Content "$env:USERPROFILE\.mavis\logs\daemon.log" -Tail 300 | Select-String executor
```

重点看是否有 `RuntimeError` / `TimeoutError` / `JSONDecodeError` 等代码层异常。

### Step 5:检查 LLM provider 状态(30s)

```bash
# 如果用了云端 LLM,检查 provider 健康
# 如果本地 ollama,看 ollama serve 日志
ollama list 2>&1 | Select-String "error"
```

## 解决方案

### 场景 A:rules.json 阈值过激

```bash
# 1. 回滚 rules.json
cd ~/.mavis/agents/skill-evolution-shared
git checkout HEAD~1 -- rules.json

# 2. 跑校验确认
& "C:\Python312\python.exe" "<项目根>\scripts\check_rules_json.py" --strict

# 3. 重启受影响 Agent 让其重新加载 rules.json
mavis agent restart skill-evolution-judge
mavis agent restart skill-evolution-executor

# 4. 观察 10 min,失败率应回归正常
```

### 场景 B:底层 Skill 大规模失效

```bash
# 1. 立即暂停所有 Skill 进化任务
mavis cron self skill-evolution-monitor --remove  # 或等价命令

# 2. 等底层 Skill 恢复(LLM provider 升级完成 / 限流解除)

# 3. 手动跑一次 Monitor 采集,确认信号恢复
mavis agent info skill-evolution-monitor  # 触发一次心跳

# 4. 重新挂 cron
mavis cron self skill-evolution-monitor --every 1d --prompt "执行观测采集与进化触发"
```

### 场景 C:Executor 代码 bug

```bash
# 1. 回滚 Executor 的 agent.md 到上一个稳定版本
cd <项目根>
git checkout HEAD~1 -- agents/skill-evolution-executor/agent.md

# 2. 重启 Executor
mavis agent restart skill-evolution-executor

# 3. 验证修复
& "C:\Python312\python.exe" "<项目根>\scripts\check_all.py"

# 4. 复现任务重新触发(从 ANALYZED 状态)
# 注意:已被熔断的 task 不会自动重试,需要人工判断是否重开
```

### 场景 D:Judge 误判

→ 跳到 [l4-manual-review.md](./l4-manual-review.md) 处理 Judge 判决争议。

### 场景 E:Monitor 信号污染

```bash
# 1. 检查 Monitor 的采样源,过滤掉测试 / 灰度流量
# 改 agent.md 的 pain.failure_rate_threshold 临时收紧(如 0.15 → 0.30)
# 注意:这是临时方案,长期需要在 Monitor 层加采样白名单

# 2. 重启 Monitor
mavis agent restart skill-evolution-monitor
```

### 场景 F:基础设施抖动

```bash
# 1. 看 Mavis daemon 健康
mavis doctor  # 或 mavis status

# 2. 重启 daemon
# Windows: Restart-Service mavis-daemon
# macOS: brew services restart mavis
# Linux: sudo systemctl restart mavis-daemon

# 3. 验证 5 个 Agent 都回来了
mavis agent list | Select-String "skill-evolution"
```

## 预防措施

1. **rules.json 改动走 PR review** —— 任何阈值调整必须经 1 个 reviewer 确认 + 跑 `check_rules_json.py --strict`
2. **灰度新阈值** —— 改阈值先在测试 rules.json 试 24h,无异常再合并到生产
3. **Executor 自检** —— 每次 Executor agent.md 改动后,跑 `check_all.py` + 手动触发一次 task 验证
4. **LLM provider 多活** —— 不要全压在一个 provider 上,provider 故障时自动降级
5. **熔断阈值合理性** —— `circuit_breaker_consecutive_failures = 3` 是经验值,如果业务方反馈"经常误熔断",可以调到 5

## 升级路径

如果上面所有场景都排查完仍未恢复:

1. **冻结全局任务** —— 走 `mavis cron self skill-evolution-monitor --remove` 暂停,等人工决策
2. **召集 5 Agent 负责人复盘** —— Judge + Executor + Auditor 三方对账,定位真正根因
3. **降级为人工模式** —— 暂时关闭自动进化,所有 Skill 改动走人工 PR
4. **写事故报告** —— 归档到 `docs/post-mortem/YYYY-MM-DD-circuit-breaker.md`,作为下次 ADR 输入

## 关联

- ADR-001 三权分立(熔断由 Executor 触发,Auditor 监督,人工终审)
- ADR-002 规则唯一源(熔断阈值在 rules.json)
- ADR-003 11 状态机(熔断后进入 FROZEN 状态)
- `l4-manual-review.md` — Judge 判决争议的人工终审流程
- `quarterly-stop-loss.md` — 季度止损与熔断的关系