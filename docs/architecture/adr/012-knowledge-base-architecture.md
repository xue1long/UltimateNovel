# ADR-012: 重量级知识库架构(向量 + 图谱 + 全文 4 层)

> **状态**:已采纳(V1.1 引入)
> **日期**:2026-07-01
> **影响范围**:基础设施层(知识库 / LLM backend 硬约束)

## 背景

V1.1 Factory 7 角色中,Fusion / Workflow Builder / Judge §8 acceptance_verify 都强依赖知识库:

| Agent | 依赖知识库的能力 |
|---|---|
| **Fusion** | 自动推荐"哪些 Skill 可以融合" |
| **Workflow Builder** | 自动推荐"节点该填哪个 Skill" |
| **Judge §8 acceptance_verify** | 对照验收标准知识库校验 |
| **Monitor & Feedback** | 识别"历史痛点模式" |
| **Refine** | 找"同类 Skill 的历史优化先例" |

`.workspaces/skill-evolution/knowledge/` 在 V1.0 已存在但完全为空(`cases/` + `graph-cache/` + `audit.log` 都是空文件)。V1.1 需要把它从空架变成真正的知识库。

候选方案有三:

| 方案 | 描述 | 优点 | 缺点 |
|---|---|---|---|
| **A · 轻量级:文件 + JSON 索引** | `skill_registry/*.json` + `workflow_patterns/*.json`,纯 grep 检索 | 零新依赖 / 手工可读可改 | 语义搜索能力弱 |
| **B · 中等:JSON + Graphify 图谱** | 复用 V1.0 契约已有的 Graphify 知识图谱 | 复用现有契约 / 零合规风险 | 无向量检索 / LLM 调用依赖本地 backend |
| **C · 重量级:向量库 + 图谱 + 全文(本次决策)** | faiss/chroma 向量 + Graphify + ripgrep 倒排索引 | 推荐质量最高 / 语义搜索最强 / 兜底链完整 | 引入 2-3 个新 Python 依赖 |

## 决策

**采用方案 C:重量级 4 层知识库架构**。

### 1. 四层架构总览

```
┌─────────────────────────────────────────────────────────────────┐
│  L1 结构化层: skill_registry/<skill_id>.json                      │
│     - 能力描述、标签、输入输出 schema、依赖列表                       │
│     - 人类可读可改、Fusion/Workflow Builder 启动时遍历               │
│     - 由 auditor + warehouse 写入                                │
└─────────────────────────────────────────────────────────────────┘
                              ↕ 自动同步
┌─────────────────────────────────────────────────────────────────┐
│  L2 语义层: vector_index/<skill_id>.vec (faiss/chroma)             │
│     - 能力描述的 embedding,首次接触 Skill 时自动生成                │
│     - Fusion 找"语义最相似的 2+ 个 Skill 推荐组合"                  │
│     - Workflow Builder 找"语义匹配的 Skill 填入节点"                │
│     - LLM backend 强制 ollama / claude-cli(数据出域零容忍)         │
└─────────────────────────────────────────────────────────────────┘
                              ↕ 关联引用
┌─────────────────────────────────────────────────────────────────┐
│  L3 关系层: graph-cache/graph.json (Graphify 知识图谱)              │
│     - 节点:Skill、Workflow、Case、Skill_Version                    │
│     - 边:depends_on、calls、composes_with、refines、fused_from     │
│     - Analyzer/Judge/Auditor 可调 MCP 工具:                       │
│       query_graph / get_neighbors / shortest_path / get_node     │
│     - 沿用 V1.0 GRAPHIFY-CONVENTION.md 硬约束                      │
└─────────────────────────────────────────────────────────────────┘
                              ↕ 关键词桥接
┌─────────────────────────────────────────────────────────────────┐
│  L4 辅助层: fulltext_index/inverted.json (倒排索引)                 │
│     - 关键词 → Skill ID 列表,毫秒级响应                            │
│     - 纯 ripgrep + JSON 维护,零依赖                                │
│     - 兜底层:向量索引不可用时退化到全文搜索                          │
└─────────────────────────────────────────────────────────────────┘
```

### 2. 初始化策略:仅架构骨架,运行时自动累积

**零冷启动原则**:用户选择"骨架模式",即:

- 仓库首次部署时,知识库 4 层目录创建但内容为空
- 首次接触 Skill 时由 warehouse Agent 自动入册
- 首次 Fusion/Workflow 调用时若推荐质量差,自动 fallback 到 `difflib.SequenceMatcher` 字符串相似度 + 标签交集匹配
- 每次 Refine/Fusion/Workflow 任务完成后,4 层自动同步增厚

### 3. skill_registry JSON Schema

在 `docs/FACTORY-CONVENTION.md §4` 定义(完整规范见 plan 文件 §13.2)。核心字段:

```json
{
  "skill_id": "docx",
  "version": "1.4.2",
  "registered_at": "2026-07-01T12:00:00Z",
  "registered_by": "monitor_agent",
  "registration_kind": "first_seen",
  "capability": {
    "name": "...",
    "description": "...",
    "tags": ["..."],
    "input_schema": {...},
    "output_schema": {...}
  },
  "dependencies": ["..."],
  "evolution_history": [...],
  "fusion_candidates": ["..."],
  "common_workflows": ["..."],
  "embedding_ref": "vector_index/docx.vec",
  "graph_node_ref": "skill://docx@1.4.2",
  "risk_level": "tool",
  "call_count_30d": 1247,
  "avg_latency_ms": 234,
  "success_rate_30d": 0.943
}
```

### 4. 跨 Agent 调用矩阵

| Agent | skill_registry | vector_index | graph-cache | fulltext_index |
|---|---|---|---|---|
| **Refine** | R | R | R | R |
| **Fusion** | **RW** | **R** | **R** | R |
| **Workflow Builder** | R | **R** | R | R |
| **Monitor** | R | — | — | — |
| **Judge §8 acceptance_verify** | R | — | R | — |
| **Auditor** | **RW** | — | **RW** | — |
| **Warehouse**(orchestrator 兼) | **RW** | — | — | — |

### 5. LLM backend 硬约束

沿用 V1.0 `shared/GRAPHIFY-CONVENTION.md §1.1` 硬约束:

- 所有 LLM 调用强制 `--backend ollama` 或 `--backend claude-cli`
- 禁止云端 backend(claude / openai / gemini / anthropic 等)
- 数据出域零容忍

**新增 checker**:`scripts/check_embedding_backend.py` 静态扫描 Python 源,发现 `claude` / `openai` / `gemini` 等云端 backend 字符串立即 fail。

### 6. 与 V1.0 Graphify 契约的兼容性

完全沿用 `shared/GRAPHIFY-CONVENTION.md`:

- ✅ MCP 工具矩阵:`query_graph` / `get_node` / `get_neighbors` / `shortest_path` / `explain` / `list_prs` / `get_pr_impact` / `merge_graphs`
- ✅ Analyzer / Judge / Auditor 三个 Agent 可调用,Monitor / Executor 不可调用
- ✅ 落盘位置 `~/.mavis/agents/skill-evolution-shared/proactivity/graph/`(Mavis)或 `.workspaces/skill-evolution/knowledge/graph-cache/`(Claude Code,本方案)

### 7. 冷启动兜底机制

**首次 Fusion/Workflow 调用时若推荐质量差**,自动 fallback 链:

```
1. L2 向量搜索(faiss/chroma 语义相似度)
   ↓ 失败(向量索引未生成)
2. L3 图谱搜索(get_neighbors 关系相似度)
   ↓ 失败(节点未入图)
3. L4 全文搜索(ripgrep 关键词命中)
   ↓ 失败(关键词无命中)
4. L1 标签交集匹配(capability.tags ∩ capability.tags)
   ↓ 失败(标签都为空)
5. 字符串相似度(difflib.SequenceMatcher)
   ↓ 失败(完全没有数据)
6. 返回空清单 + 警告 "knowledge base empty, please seed skill_registry first"
```

确保**永远有推荐**(质量差点但能用)。

## 理由

### 1. Fusion Agent 完全依赖知识库

Fusion Agent 的核心能力是"自动推荐可融合组合"。没有知识库,Fusion Agent 退化为"用户必须显式列出所有源 Skill",这违背 ADR-009 的初衷。

重量级方案为 Fusion 提供:
- L2 向量搜索:"找语义最相似的 2+ 个 Skill"
- L3 图谱搜索:"找共享底层依赖的 Skill"
- L4 全文搜索:"找标签匹配的 Skill"

### 2. Workflow Builder 完全依赖知识库

Workflow Builder 的核心能力是"自动推荐节点应填哪个 Skill"。没有知识库,Workflow Builder 退化为"用户必须显式列出每个节点"。

重量级方案为 Workflow Builder 提供:
- L2 向量搜索:"找语义匹配用户描述的 Skill"
- L3 图谱搜索:"找 common_workflows 模板"
- L1 结构化查询:"按标签 + 风险等级筛选"

### 3. 重量级是用户主动选择的方案

用户已明确选择"重量级:向量库 + 图谱 + 全文索引"。理由:

- **推荐质量最高**:向量 + 图谱 + 全文三层互补
- **语义搜索最强**:faiss/chroma 提供工业级 embedding
- **兜底链完整**:4 层 fallback 保证永远有推荐

重量级方案的代价:
- 引入 2-3 个新 Python 依赖(faiss-cpu / chromadb)
- 部署脚本复杂
- 索引维护成本高(每次 Skill 变更需重建向量索引)

但用户接受这些代价,换取最强能力。

### 4. 与 V1.0 契约零改动原则的兼容

虽然重量级方案新增 faiss/chroma 依赖,但:
- `.claude/rules.json` 仅加 `evolution_factory.knowledge.*` 子块(MINOR 升级)
- `shared/` 7 契约零改动
- 现有 8 个 checker 全保留 + 加 2 个知识库专用 checker

### 5. 运行时累积策略符合"零冷启动"原则

用户选择"仅架构骨架,运行时自动累积"。这意味着:
- 首次部署仓库时,知识库 4 层目录创建但内容为空
- 首次接触 Skill 时由 warehouse Agent 自动入册(从 Skill 源码 frontmatter 抽取 capability 字段)
- 每次 Refine/Fusion/Workflow 任务完成后,4 层自动同步

**优点**:
- 无需手工预填
- 真实业务驱动累积
- 知识库质量与实际使用频率正相关

**缺点**:
- 首次 Fusion/Workflow 调用推荐质量差(冷启动)
- 通过 4 层 fallback 兜底机制缓解

## 副作用与缓解

| 副作用 | 触发场景 | 缓解 |
|---|---|---|
| 引入 faiss/chroma 新依赖 | `pip install` 失败 / 跨平台兼容 | `requirements.txt` 加 `faiss-cpu` + `chromadb`,CI 矩阵测试 |
| 向量索引体积膨胀 | `vector_index/*.vec` 累积到 MB-GB 级 | `.gitignore` 排除 + `scripts/embedding_clean.py --older-than 90d` 周期清理 |
| LLM backend 误用云端 | 用户代码 `--backend claude` 触发数据出域 | `check_embedding_backend.py` 静态扫描,发现云端字符串立即 fail |
| Graphify graph 损坏 | `graph-cache/graph.json` 解析失败 | `check_knowledge_base.py` 校验 schema + `scripts/rebuild_graph.py` 全量重建 |
| 首次 Fusion 无语义推荐 | 骨架模式零冷启动 | 4 层 fallback + `difflib.SequenceMatcher` + 标签交集,永远有推荐 |

## 与其他 ADR 的关系

- **遵循 ADR-002(规则唯一源)**:`evolution_factory.knowledge.*` 加在 `.claude/rules.json`
- **遵循 ADR-005(Graphify 辅助证据)**:完全沿用 GRAPHIFY-CONVENTION 现有契约
- **遵循 ADR-009(Factory 挂载策略)**:本 ADR 是 ADR-009 §"知识库"的细化
- **遵循 ADR-011(skill_repo 三级目录)**:skill_registry 与 skill_repo 通过 task_id 关联

## 待办

- [ ] M3 完成后验证知识库 4 层目录创建 + `.gitignore` 包含
- [ ] M3 完成后验证 `check_knowledge_base.py` + `check_embedding_backend.py` 通过
- [ ] M4 完成后写 `scripts/knowledge_register.py` / `knowledge_search.py` / `embedding_rebuild.py`
- [ ] M5 完成后验证 Refine/Fusion/Workflow 三个 e2e 任务能触发知识库自动累积
- [ ] M5 完成后更新 ADR-012 状态为"已归档"