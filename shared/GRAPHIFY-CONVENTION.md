# Graphify 集成契约（数据层硬约束）

> 本文件定义 Graphify 知识图谱在「技能进化工作室」中的使用边界。Graphify 是 L1 数据层（在协作层 L2 + 行为层 L3 之下），为 Analyzer / Judge / Auditor 提供「辅助证据」，**不**替代 JSON 规则判定。

## 1. 硬约束（违反即视为越权）

### 1.1 数据出域零容忍
任何 graphify 语义提取调用（`graphify extract` / `graphify query` 的 LLM 路径）**必须**显式指定 `--backend ollama` 或 `--backend claude-cli`。

```bash
# ✅ 允许（本地推理 / Claude Code 订阅）
graphify extract ~/.mavis/skills/ --backend ollama
graphify extract ~/.mavis/skills/ --backend claude-cli

# ❌ 禁止（数据外发到第三方云）
graphify extract ~/.mavis/skills/                  # 默认走 Gemini —— 禁止
graphify extract ~/.mavis/skills/ --backend claude # ANTHROPIC_API_KEY 直发 —— 禁止
graphify extract ~/.mavis/skills/ --backend openai
graphify extract ~/.mavis/skills/ --backend gemini
graphify extract ~/.mavis/skills/ --backend deepseek
graphify extract ~/.mavis/skills/ --backend azure
graphify extract ~/.mavis/skills/ --backend bedrock
```

backend 白名单/黑名单由 `rules.json → graphify.allowed_backends` / `forbidden_backends` 集中定义，Agent 在调用前**必须**先校验传入 backend ∈ 白名单。

> **代码路径天然安全**：tree-sitter AST 提取走本地，零 API 调用，无需 backend 参数。

### 1.2 Graph 是「辅助证据 [ADVISORY]」，不是「判定依据 [AUTHORITATIVE]」
Graph 节点/边**不能**替代 `rules.json` 的七重审核。所有 graphify 调用结果在消息体中**必须**带 `[ADVISORY]` 前缀，便于审计追溯与责任划分。

```text
[ADVISORY][EXTRACTED] Skill X 与 Skill Y 在 file:src/auth.py 中共享 helper 函数 Z
[ADVISORY][INFERRED] Skill X 改动可能影响 3 个下游模块（confidence=0.78）
[ADVISORY][AMBIGUOUS] 多义实体未消歧，建议人工确认
```

当 graph 结论与 rules 冲突时，**永远以 rules 为准**——graph 仅作辅助。

### 1.3 Graph 落盘位置唯一
`graph.json` 与 `GRAPH_REPORT.md` **仅**可读写的目录：

```
~/.mavis/agents/skill-evolution-shared/proactivity/graph/
├── graph.json
├── GRAPH_REPORT.md
├── manifest.json
└── cache/        (可选，加速重建)
```

**禁止**写入正式 Skill 文件路径（如 `~/.mavis/skills/skill-evolution-*/`）、临时目录、或 `/tmp`。

### 1.4 Executor 零权限
Executor 是执行层，**严禁**调用任何 graphify 工具（包括只读 query）——避免在执行阶段被图信息干扰"只做不判"原则。

### 1.5 Monitor 零需求
Monitor 是观测层，pain 触发基于运行时指标，graph 是静态代码图——Monitor **不需要也不使用** graphify 工具。

## 2. MCP 工具权限矩阵

| 工具 | Monitor | Analyzer | Judge | Executor | Auditor | 读/写 |
|---|---|---|---|---|---|---|
| `query_graph` | ❌ | ✅ | ✅ | ❌ | ✅ | 读 |
| `get_node` | ❌ | ✅ | ✅ | ❌ | ✅ | 读 |
| `get_neighbors` | ❌ | ✅ | ✅ | ❌ | ✅ | 读 |
| `shortest_path` | ❌ | ✅ | ✅ | ❌ | ❌ | 读 |
| `explain` | ❌ | ✅ | ❌ | ❌ | ❌ | 读 |
| `list_prs` | ❌ | ❌ | ❌ | ❌ | ✅ | 读 |
| `get_pr_impact` | ❌ | ❌ | ❌ | ❌ | ✅ | 读 |
| `merge_graphs` | ❌ | ❌ | ❌ | ❌ | ✅ | 写（仅 Auditor 可触发跨 repo 合并） |

## 3. 调用约定

### 3.1 可用性探测
每次 graphify 调用前**必须**先确认 graph.json 存在：

```python
graph_path = "~/.mavis/agents/skill-evolution-shared/proactivity/graph/graph.json"
if not Path(graph_path).exists():
    log("[ADVISORY-UNAVAILABLE] graph.json 不存在，fallback 到 grep/规则判定")
    return fallback_logic(...)
```

### 3.2 Fallback 链路
```
graph 可用 + 后端匹配白名单 → 用图
graph 不存在 / 损坏         → fallback 到既有逻辑（grep / 规则判定）
后端不在白名单              → 拒绝调用，写入审计日志
```

### 3.3 调用结果必须标注
所有调用结果在写入消息体前**必须**带 `[ADVISORY]` 前缀 + 置信度标签（`EXTRACTED` / `INFERRED` / `AMBIGUOUS`，来自 graphify 的置信度标记）。

### 3.4 Query 语义约束
`query_graph` / `explain` 等 LLM 路径调用必须满足：
- prompt 含 Skill ID 或路径（避免歧义）
- 超时 ≤ `rules.graphify.query_timeout_ms`（默认 30s）
- 不允许在 prompt 中包含 `rules.json` 字段值（避免规则泄漏给 LLM）

## 4. 与 Proactivity 行为层的叠加关系

| 层级 | 职责 | 数据来源 | 失败兜底 |
|---|---|---|---|
| L1 数据层（Graphify） | 提供静态代码图 | `~/.mavis/.../proactivity/graph/` | L2 fallback |
| L2 协作层（三权分立 + 状态机） | 流程编排 + 风控判定 | `rules.json` + 消息总线 | L3 fallback |
| L3 行为层（Proactivity） | 个体主动性 + 自愈 | `proactivity/{memory,session-state,patterns,log}.md` | 静默退出 |

三层**零重叠**：
- 数据层只读静态代码，**不**参与决策
- 协作层只判流程，**不**主动预判（除触发条件命中）
- 行为层只控个体主动性，**不**改流程规则

## 5. 与 rules.json 的关系

- `rules.json`：判定依据（硬数据、可执行规则、由 Judge 加载）
- `graph.json`：辅助证据（软数据、仅供 Agent 引用、不得回写规则）
- 节点/边/置信度**不得**回写 `rules.json` 任何字段
- `rules.json → graphify` 块定义：graph 路径、backend 白名单、超时、hops 上限等元参数

## 6. Git 落盘策略

graph 输出属于「可重建资产」，**推荐**：
- ❌ 不 commit `graph.json`（体积大，rebuild 快）
- ✅ commit `manifest.json`（graphify 官方推荐，便携）
- ✅ commit `GRAPH_REPORT.md`（人工可读的架构快照）

`.gitignore` 追加：
```
# graphify 本地产物
graphify-out/cost.json
graphify-out/cache/
proactivity/graph/graph.json
proactivity/graph/cache/
!proactivity/graph/manifest.json
!proactivity/graph/GRAPH_REPORT.md
```

## 7. 版本与升级

- 锁版本安装：`uv tool install graphifyy==X.Y.Z`
- 升级前先在 feature 分支验证，避免 breaking changes 影响 Agent 调用
- 与 `rules.json → graphify.version` 字段对齐，Graphify 主版本变更需要同步更新本契约

## 8. 故障矩阵

| 故障 | 检测 | 兜底 |
|---|---|---|
| graph.json 不存在 | Test-Path | L2 fallback（grep/规则判定）+ log `[ADVISORY-UNAVAILABLE]` |
| graph.json 损坏（JSON parse 失败） | json.load 异常 | 同上 |
| backend 不在白名单 | rules.graphify.allowed_backends 校验 | 拒绝调用 + 写审计日志 + 通知 Auditor |
| LLM 调用超时 | timeout | 重试 1 次后 fallback，不阻塞主流程 |
| graph.json 与 Skill 实际不一致 | hash 比对（可选） | 标注 `[ADVISORY-STALE]` 提醒重建 |

## 9. 审计留痕

Auditor 在每次归档时**必须**记录：
- graphify 调用次数（按 agent / 按 backend / 按工具）
- graph 不可用事件数（fallback 触发次数）
- graph 与 rules 冲突次数（应极少，> 0 即告警）
- graph 重建时间戳与触发源（manual / hook / cron）