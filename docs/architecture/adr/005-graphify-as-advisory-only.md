# ADR-005: Graphify 数据层 — 永远 [ADVISORY],永不覆盖 rules.json

> 状态:已采纳(V3.0 引入,V5.0 归档)
> 日期:2026-06-30
> 影响范围:数据层(团队协作层 + 个体行为层之外的第三层)

## 背景

5 个 Agent 在做决策时,如果只靠 prompt + rules.json,有两个场景会"信息不足":

1. **跨 Skill 影响分析** —— 改一个 skill,会影响哪些其他 skill?纯靠规则文件查不到
2. **历史进化轨迹** —— 这个 skill 上个月被改过几次?改了什么?为什么回滚?

需要给 Analyzer / Judge / Auditor 加一层**静态代码/文档结构查询能力**——把 Skills 仓库转成知识图谱,Agent 可以调 `query_graph` / `get_neighbors` / `shortest_path` 等 MCP 工具查"邻居是谁、最短影响路径是什么"。

但这引入一个**致命风险**:Graph 查询结果可能跟 rules.json 冲突,Agent 怎么办?如果 Agent "信图不信规则",规则唯一源(ADR-002)就被架空了。

## 决策

**引入 Graphify 数据层(safishamsi/graphify · MIT · 个人本地使用),但所有 Graph 查询结果必须标 [ADVISORY],且永远以 rules.json 为准**。

具体落地:

| 项 | 决策 |
|---|---|
| 数据出域 | **零容忍**,所有 LLM 调用强制 `--backend ollama` 或 `--backend claude-cli`,禁止使用云端 backend(claude/openai/gemini 等) |
| 结果标注 | 所有 Graph 工具返回必须带 `[ADVISORY]` 前缀,Agent 不能把它当"事实"引用 |
| 冲突优先级 | rules.json > Graph 查询结果,任何冲突一律以 rules.json 为准 |
| 接入 Agent | 仅 Analyzer / Judge / Auditor 接入,Monitor / Executor 不接入(它们不需要跨文件分析) |
| 改图规则 | Agent 无写权限,图谱由 build script 周期性重建 |

## 理由

1. **补上"跨 Skill 影响分析"空白** —— 静态图谱查询给 Agent 提供 prompt 之外的结构化信息
2. **不破坏规则唯一源** —— 通过 [ADVISORY] 标注 + 优先级硬约束,Graph 仅作"辅助证据"
3. **本地化零数据出域** —— 强制本地 LLM backend,避免敏感代码结构上传云端
4. **可禁用** —— 任何对 Graph 持怀疑态度的部署方都可以关闭整个 Graph 层,系统其余部分照常运行

## 后果

**好处**:

- Judge 在判定 L3 准入时可以查"这个 skill 历史上稳定性如何",不靠 LLM 拍脑袋
- Analyzer 在出方案时可以查"改这里会影响哪些下游 skill",提前预警
- Auditor 复盘时可以查"这个 skill 的进化历史图谱",定位问题

**代价 / 风险**:

- **双层心智负担** —— Agent 必须理解"Graph 结果仅供参考,真值在 rules.json"
- **冷启动** —— 首次部署必须先把 Skills 仓库跑一遍 build script 建图,耗时较长(数千个 skill 时按小时计)
- **本地 LLM 资源** —— ollama / claude-cli 都吃本地 GPU/CPU,需要硬件准备
- **图谱陈旧** —— 如果 build script 跑得不勤,图谱可能与真实代码脱节

## 关键设计决策

- **[ADVISORY] 标注硬约束** —— 见 `shared/GRAPHIFY-CONVENTION.md`,Agent prompt 模板里必须写明"任何 Graph 结果只能作为 [ADVISORY] 证据,不得直接覆盖 rules.json"
- **三层架构** —— 数据层(L1 Graph)/ 协作层(L2 状态机)/ 行为层(L3 Proactivity),三层职责零重叠
- **可关闭** —— `rules.json` 里 Graph 相关 block 可选,不配 = 不启用 = Agent 视同 Graph 不存在

## 何时重评估

- 当本地 LLM backend 性能成为瓶颈时(考虑做 Graph 结果缓存,避免每次查询都跑 LLM)
- 当 Skills 数量超过 10k,图谱 size 超过 100MB 时(考虑分库 / 分层)
- 当业务方要求"图谱实时更新"时(目前是周期性重建,改实时会引入大量写入竞争)

## 替代方案(已否决)

- **向量检索(RAG)** —— 只能查相似度,不能查结构化邻居/路径,不够用
- **直接读文件系统** —— Agent 自己 `ls` / `grep`,灵活但无法表达"邻居/路径"语义
- **云端 Graph 服务(如 Neo4j Aura)** —— 数据出域,违反零容忍原则

## 参考

- `shared/GRAPHIFY-CONVENTION.md` 数据层硬约束全文
- [Graphify 框架](https://github.com/safishamsi/graphify) · MIT
- ADR-002 规则唯一源(Graph 永远不能覆盖 rules.json)
- ADR-004 Proactivity 个体行为层(Proactivity 也可调 Graph 工具,但同样仅 [ADVISORY])