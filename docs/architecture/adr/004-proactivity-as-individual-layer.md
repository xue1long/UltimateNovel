# ADR-004: Proactivity 个体行为层(DO / SUGGEST / ASK / NEVER)

> 状态:已采纳(V2.5 引入,V5.0 归档)
> 日期:2026-06-30
> 影响范围:个体行为层(团队协作层之外的第二层)

## 背景

ADR-001 / 002 / 003 把"团队协作"管得很死——Agent 之间怎么调、谁能调谁、状态怎么转都有硬约束。但这留下一个空白:**单个 Agent 内部,在当前状态下,能主动做什么?**

举例:
- Monitor 在采集到故障信号后,能不能"主动"重试一次采集?(还是必须等下一次 cron?)
- Analyzer 在产出方案后,能不能"主动"提示 Judge 优先级?
- Judge 在拒掉一个 task 后,能不能"主动"建议 Executor 改点东西?
- Executor 在 L3 灰度通过后,能不能"主动"加速灰度完成?
- Auditor 在发现异常后,能不能"主动"冻结后续任务?

不回答这些问题,Agent 行为要么完全被动(全靠 cron / plan 触发),要么完全自由(回到 LLM 自主决策的老路,失去治理)。

## 决策

**引入 Proactivity 个体行为层(ivangdavila/Proactivity · T3 · 内部使用),每个 Agent 在自己 prompt 末尾追加"Proactivity 行为补丁",用四级行动边界回答"在当前状态下能主动做什么"**:

| 等级 | 含义 | 触发后果 |
|---|---|---|
| **DO** | 直接执行 | Agent 自决,不需要外部确认 |
| **SUGGEST** | 提议 | 给对方 Agent / 人工发建议,等对方决定 |
| **ASK** | 必须先调 `bus.permission_check` 拿批准 | 没批准不动 |
| **NEVER** | 禁止 | 触发即写审计 + 拒绝执行 |

**关键原则**:Proactivity 管的是**个体内部主动性**,**不取代**团队协作层的状态机:

- 状态机管"能不能进入下一个状态"(跨 Agent)
- Proactivity 管"在当前状态下能主动做什么"(Agent 内部)

两层严格不互相替代。

## 理由

1. **补上"个体主动性"空白** —— 团队协作层不管 Agent 自己该干啥,Proactivity 补上
2. **统一行动语言** —— 5 个 Agent 都用 DO/SUGGEST/ASK/NEVER 四级描述自己的行为边界,新 Agent 接入有标准
3. **与三权分立兼容** —— Proactivity 不允许 Agent 越权做"另一个 Agent 的活",只是定义"自己份内能主动做啥"
4. **可审计** —— 每次 Agent 触发 Proactivity 行为都写 audit_record,Auditor 可事后复盘"哪个 Agent 在啥时候主动做了啥"

## 后果

**好处**:

- Agent 不再纯被动等指令,但主动范围被框定在四级边界内
- 行为可预测、可审计
- 新 Agent 接入时直接套用 DO/SUGGEST/ASK/NEVER 模板,不用从零设计"该多主动"

**代价 / 风险**:

- **双层心智负担** —— 维护 Agent prompt 时既要懂状态机(团队层),又要懂 Proactivity(个体层)
- **边界模糊风险** —— 写得不好会出现"这个动作到底是 DO 还是 SUGGEST"的争议
- **外部依赖** —— 引用了 ivangdavila/Proactivity T3 框架,框架演进会影响本系统

## 关键设计决策

- **每个 Agent 末尾固定追加"Proactivity 行为补丁"段** —— 5 份 agent.md 全部按统一模板落地
- **行为可触发,但不可越权** —— 即使某个 Agent 标了 DO,如果目标 Agent 标了 NEVER,跨 Agent 调用仍被拒绝
- **与 ADR-001 配合** —— Proactivity 的 DO 范围**严格限定**在"Agent 自己持有权限的领域",不能跨权(例如 Judge 不能用 DO 改文件,即使它想)

## 何时重评估

- 当 5 个 Agent 的 Proactivity 补丁加起来超过 prompt 总长 30%(目前约 15%)时,考虑拆分为独立行为模块
- 当 Proactivity 框架(T3)主版本发生不兼容升级时

## 替代方案(已否决)

- **ReAct / Plan-and-Execute 等通用 Agent 框架** —— 太通用,治理边界模糊,无法满足"主动但不越权"
- **完全被动(全靠 cron / plan 触发)** —— 响应不及时,故障发现延迟高
- **完全自主(LLM 自己决定)** —— 回到 AI 治理失控的老路,违反 ADR-001

## 参考

- 5 份 `agents/skill-evolution-*/agent.md` 末尾的 "Proactivity 行为补丁"段
- `shared/MESSAGE-BUS.md §6.5` Permission Matrix(Proactivity 在跨 Agent 场景下的落地)
- ADR-001 三权分立(Proactivity 不能越权)
- ADR-005 Graphify [ADVISORY](Proactivity 也可调用 Graph 工具,但结果仅 [ADVISORY])
- [Proactivity 框架](https://hub.cocoloop.cn/skills/10195)·T3(仅团队内部使用)