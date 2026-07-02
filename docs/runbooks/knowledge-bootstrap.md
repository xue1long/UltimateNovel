# Runbook: 知识库启用步骤(skeleton + 运行时累积)

> **适用版本**:V1.1.0
> **触发场景**:首次启用 V1.1 Factory 子系统后,初始化知识库 4 层架构
> **响应时效**:30 min 内完成
> **关联**:ADR-012 知识库架构 + `docs/FACTORY-CONVENTION.md §4`

## 1. 现象

- V1.1 启用后,`.workspaces/skill-evolution/knowledge/` 4 层目录为空
- Fusion / Workflow Builder 启动时找不到 Skill 推荐
- 需要先入册 baseline Skills

## 2. 知识库 4 层架构(详见 ADR-012 §13.1)

```
L1 结构化层:  knowledge/skill_registry/<skill_id>.json    # 能力描述
L2 语义层:    knowledge/vector_index/<skill_id>.vec        # faiss/chroma 向量
L3 关系层:    knowledge/graph-cache/graph.json             # Graphify 图谱
L4 辅助层:    knowledge/fulltext_index/inverted.json       # 倒排索引
```

## 3. 启用步骤

### Step 1:确认 4 层目录已创建

```bash
python scripts/factory_paths.py ensure-dirs
```

### Step 2:入册 Skill 到 skill_registry(L1)

```bash
# 手动入册:
python scripts/knowledge_register.py \
  --skill-id docx \
  --source-md skill_repo/raw/docx/1.4.2.md \
  --registered-by warehouse_agent \
  --registration-kind first_seen
```

或批量入册(把已有 Skills 全部入册):

```bash
for skill_dir in skill_repo/raw/*/; do
  skill_id=$(basename "$skill_dir")
  for md_file in "$skill_dir"/*.md; do
    python scripts/knowledge_register.py \
      --skill-id "$skill_id" \
      --source-md "$md_file" \
      --registered-by warehouse_agent \
      --registration-kind first_seen
  done
done
```

### Step 3:生成向量索引(L2)

```bash
# 单 Skill:
python scripts/embedding_rebuild.py --skill-id docx --backend ollama

# 全量:
python scripts/embedding_rebuild.py --all --backend ollama
```

注意:`--backend` 必须是 `ollama` 或 `claude-cli`(由 `scripts/check_embedding_backend.py` 强制)。

### Step 4:生成知识图谱(L3)

```bash
# 调用 Graphify 索引生成(Mavis 模式或 Claude Code 模式)
python scripts/rebuild_graph.py
```

Graphify 工具(详见 `shared/GRAPHIFY-CONVENTION.md`):
- 节点类型:Skill / Workflow / Case / Skill_Version
- 边类型:depends_on / calls / composes_with / refines / fused_from

### Step 5:生成倒排索引(L4)

```bash
python scripts/rebuild_fulltext_index.py
```

L4 是兜底层:即使向量索引不可用,也能通过关键词快速检索。

### Step 6:验证 4 层一致性

```bash
python scripts/check_knowledge_base.py --root .
```

预期:
```
PASS: knowledge_base 校验通过(registry=N, vector=M)
```

注:vector 数 M 可能 < registry 数 N(异步生成中),只要无孤儿文件即可。

## 4. 运行时累积(零冷启动)

启用完成后,知识库通过以下时机自动增厚:

| 时机 | 触发方 | 写入 |
|---|---|---|
| 首次接触某 Skill | warehouse(orchestrator 兼) | 新增 `skill_registry/<id>.json` |
| Refine 任务完成 | refine_agent | `evolution_history` 追加 + version +1 |
| Fusion 任务完成 | fusion_agent | 新增 `skill_registry/<merged_id>.json` + `fusion_candidates` 互加 |
| Workflow 任务完成 | workflow_builder | `common_workflows` 追加 |
| 任何 Skill 调用 | monitor_agent | `call_count_30d` +1,`success_rate_30d` 重算 |
| 任何 Skill 失败 | monitor_agent | `success_rate_30d` 重算 |

向量索引生成**异步**(首次入册后立即调度,不阻塞任务)。

## 5. 冷启动兜底

首次 Fusion/Workflow 调用时若推荐质量差,自动 fallback 链(详见 ADR-012 §13.8):

```
L2 向量搜索(faiss/chroma)
  ↓ 失败
L3 图谱搜索(get_neighbors)
  ↓ 失败
L4 全文搜索(ripgrep)
  ↓ 失败
L1 标签交集匹配(capability.tags ∩ capability.tags)
  ↓ 失败
difflib.SequenceMatcher(字符串相似度)
  ↓ 失败
返回空清单 + "[ADVISORY-KNOWLEDGE-EMPTY]"
```

确保**永远有推荐**。

## 6. 异常处理

| 异常 | 触发场景 | 响应 |
|---|---|---|
| skill_registry JSON 解析失败 | 文件损坏 | 写 `[ADVISORY-REGISTRY-CORRUPTED]`,跳过该 Skill |
| 向量索引生成失败 | ollama 不可用 / 模型缺失 | fallback 到 L3/L4 |
| Graphify 不可用 | graph-cache/ 不存在 | fallback 到 L2/L4 |
| 倒排索引过期 | Skill 增删但 L4 未重建 | 跑 `scripts/rebuild_fulltext_index.py` |
| LLM backend 误用云端 | 检测到 `claude` / `openai` / `gemini` | `check_embedding_backend.py` 阻断 |

## 7. 关联

- `docs/FACTORY-CONVENTION.md §4` skill_registry JSON Schema
- `docs/architecture/adr/012-knowledge-base-architecture.md`
- `shared/GRAPHIFY-CONVENTION.md` LLM backend 硬约束
- `scripts/check_knowledge_base.py` 校验脚本
- `scripts/check_embedding_backend.py` 数据出域校验