# ADR-002: 规则唯一源(All Thresholds Live in rules.json)

> 状态:已采纳(V1 即确立,V5.0 归档)
> 日期:2026-06-30
> 影响范围:团队协作层

## 背景

风控阈值无处不在——失败率阈值、灰度时长、配额上限、熔断次数、止损阈值……如果这些数字散落在:

- 5 个 Agent 的 system prompt 里
- 8 份共享契约文档的正文里
- 业务代码的 if-else 里

会出三类问题:

1. **改一处忘改另一处** —— Judge 把阈值从 0.15 改成 0.20,但 Executor 的 hardcoded 判断还是 0.15,行为分裂
2. **Agent 自行修改** —— Analyzer 在长上下文中"以为"阈值是 0.10,直接按 0.10 给出方案,污染下游判决
3. **审计无据** —— 出事后想查"当时阈值到底是多少",翻 5 份 prompt + 8 份文档 + N 处代码,根本对不齐

## 决策

**所有风控阈值、限额、配额、比例、时长,只允许存在于一个地方:`~/.mavis/agents/skill-evolution-shared/rules.json`**。

- Agent **只能 read**,不允许 write
- Agent **不能 hardcode** 任何阈值数字到 prompt / 代码
- Agent **不能凭记忆** 引用阈值,必须每次都从 rules.json 取最新值
- 改阈值 = 改 rules.json + 跑 `python scripts/check_rules_json.py --strict`

## 理由

1. **版本化** —— `rules.json` 是 JSON 文件,可纳入 git,所有修改都有 commit / PR / review 留痕
2. **强校验** —— `check_rules_json.py --strict` 强制 9 个必备 block(`REQUIRED_BLOCKS_STRICT`),缺一个直接挂
3. **跨 Agent 一致** —— Judge 看到的 0.15 和 Executor 看到的 0.15 是同一个 0.15,不可能分裂
4. **审计可回溯** —— 任何一次判决 / 执行都能附"当时 rules.json 的快照 hash",出事后直接 diff
5. **改阈值零代码** —— 业务方不用动 prompt,改 JSON 就行,降低迭代成本

## 后果

**好处**:

- 单一事实源,无歧义
- 修改有 audit trail
- Agent 自治性被削弱(无法自行决定阈值),但换来了**可预测性**

**代价 / 风险**:

- **灵活性下降** —— 临时调整阈值需要改文件 + 走 PR,不能"现场拍脑袋"
- **冷启动成本** —— 第一次部署必须把全部阈值一次性想清楚写齐,否则 Agent 启动时找不到 key 会 fallback 到 hardcoded 默认值(违反本 ADR)
- **schema 演进** —— rules.json 字段调整要走 `RULE-FILE-CONVENTION.md` 同步 + 5 个 Agent 的 prompt 同步,工作量不小(V4.1 C5 就专门做了一次命名漂移修复)

## 关键设计决策

- **9 个必备 block**(`REQUIRED_BLOCKS_STRICT`):`pain` / `archive_wakeup` / `skill_permission` / `quota` / `l1_param_delta_max_pct` / `l3_admission` / `circuit_breaker_consecutive_failures` / `l3_canary` / `stop_loss`
- **Agent 无写权限** —— bus 接口层就拦截,任何来自 Agent 的 rules.json 写请求一律拒绝并写审计
- **body 不硬编码** —— 见 `shared/RULE-FILE-CONVENTION.md §原则`,Agent prompt 里只能写"查 rules.json 的 pain.failure_rate_threshold",不能写"0.15"

## 何时重评估

- 当阈值数量超过 50 个,JSON 文件结构已经无法清晰表达依赖关系时(考虑拆分为分层规则文件)
- 当业务方要求"Agent 在沙盒里临时调整阈值试运行"时(目前的"无写权限"硬约束会被挑战)

## 替代方案(已否决)

- **DB 存阈值 + 后台管理系统** —— 重,本地开发跑不起来,违背 Mavis daemon 的轻量部署
- **Agent 内置默认值 + 用户覆盖** —— 必有 Agent 忘记查 DB 直接用默认值,重蹈覆辙
- **环境变量** —— 不可版本化,不可审计,否决

## 参考

- `shared/RULE-FILE-CONVENTION.md` 9 类必备字段 + "body 不硬编码"原则
- `scripts/check_rules_json.py --strict` 校验逻辑
- `scripts/__fixtures__/rules.json.fixture` 标准示例
- ADR-001 三权分立(规则唯一源是三权分立的物理基础)
- ADR-005 Graphify [ADVISORY](Graph 数据永远不能覆盖 rules.json)