# Runbooks 索引

本目录收录 Skill 进化工作室的**故障响应剧本**——当系统出现异常时,按本文档的步骤排查 + 处置。

## 何时查 Runbook

触发以下任一情况时,先来本目录找对应剧本:

- 收到 Mavis daemon / 监控系统告警
- 任务状态停在非 `DONE` 状态超过 1h
- Agent 行为异常(产出乱码 / 重复失败 / 越权操作)
- rules.json 改动后系统行为异常

## Runbook 清单

| 剧本 | 触发场景 | 响应时效 |
|---|---|---|
| [circuit-breaker-triggered.md](./circuit-breaker-triggered.md) | 熔断器触发,连续失败 ≥ `circuit_breaker_consecutive_failures` | 30 min 内必须响应 |
| [l4-manual-review.md](./l4-manual-review.md) | L4 风险等级任务等待人工终审 | 4h 内必须响应(避免业务方等待过久) |
| [quarterly-stop-loss.md](./quarterly-stop-loss.md) | 季度止损触发,本季度回滚 ≥ `quarterly_rollback_threshold` | 24h 内必须复盘 + 决策 |

## Runbook 与 ADR 的关系

- **ADR**(架构决策记录)回答"系统为什么这么设计"—— 见 [../architecture/adr/](../architecture/adr/)
- **Runbook**(故障响应剧本)回答"系统出问题时怎么办"—— 即本目录

新加 Runbook 时检查是否需要同步新增 ADR(例如新故障模式是否暴露设计盲点)。

## Runbook 编写约定

每份 Runbook 必须包含以下小节(顺序固定):

1. **现象** —— 告警 / 大盘 / 客户端表现
2. **原因** —— 按概率排序的可能根因(6 项左右)
3. **排查步骤** —— 带时间预估 + 具体命令
4. **解决方案** —— 按场景 A/B/C/D 分支
5. **预防措施** —— 架构层 / 流程层
6. **升级路径** —— 上述都不奏效时的兜底
7. **关联** —— 引用其他 Runbook / ADR / 共享契约

## 参考

- [cluster 项目 Runbook 风格参考](../../distributed-agent-cluster/docs/runbooks/) — 本目录的格式借鉴自此
- `shared/MESSAGE-BUS.md` — 状态机定义
- `shared/RULE-FILE-CONVENTION.md` — 阈值字段定义