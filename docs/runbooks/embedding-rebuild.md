# Runbook: 向量索引重建步骤

> **适用版本**:V1.1.0
> **触发场景**:Skill registry 变更后,vector_index/ 与 skill_registry/ 不一致
> **响应时效**:30 min 内完成(取决于 Skill 数 + LLM backend 速度)
> **关联**:ADR-012 知识库架构 + `docs/runbooks/knowledge-bootstrap.md` §3.3

## 1. 现象

- `python scripts/check_knowledge_base.py` 报告 `vector=M < registry=N`(向量索引落后)
- 新增 Skill 后,knowledge_search 返回空(Fusion/Workflow Builder 推荐质量差)
- 手动修改了 `skill_registry/<id>.json` 但 vector_index 未更新
- ollama 模型升级后,旧 embedding 与新 embedding 不兼容

## 2. 重建步骤

### 2.1 重建单个 Skill 的向量

```bash
python scripts/embedding_rebuild.py --skill-id <skill_id> --backend ollama
```

参数:
- `--skill-id <id>`: 单个 Skill ID(必填)
- `--backend ollama | claude-cli`(必填,数据出域硬约束)
- `--model <model_name>`(可选,默认 `nomic-embed-text`)
- `--force`: 即使 vector 已存在也强制重建

### 2.2 全量重建

```bash
python scripts/embedding_rebuild.py --all --backend ollama
```

遍历 `knowledge/skill_registry/*.json`,为每个 Skill 重新生成 vector。

### 2.3 增量同步(推荐)

```bash
# 只重建 registry 有但 vector 缺失的 Skill
python scripts/embedding_rebuild.py --missing-only --backend ollama
```

### 2.4 重建 L4 倒排索引

```bash
# 任何 Skill registry 变更后都建议同步 L4
python scripts/rebuild_fulltext_index.py
```

## 3. 异步后台模式

当 Skill 数 > 100 时,全量重建可能耗时过长,可走异步后台:

```bash
# 启动后台任务(写入 .workspaces/skill-evolution/proactive/embedding_jobs.jsonl)
python scripts/embedding_rebuild.py --all --backend ollama --async &

# 查看进度
tail -f .workspaces/skill-evolution/proactivity/embedding_jobs.jsonl
```

后台任务完成后,自动写入 `evolution_log/<date>.jsonl`。

## 4. 冷启动兜底

重建过程中若有 Skill 重建失败:
- 旧 vector 仍可用(不会被删除)
- `knowledge_search` 自动 fallback 到 L4(全文索引)或 L1(标签交集)
- 写 `[ADVISORY-EMBEDDING-REBUILD-FAILED]` 到 log

## 5. 异常处理

| 异常 | 触发场景 | 响应 |
|---|---|---|
| backend=claude/openai/gemini | 误用云端 | `check_embedding_backend.py` 阻断 |
| ollama 服务不可用 | ollama daemon 未启动 | fallback 到 claude-cli,否则失败 |
| 模型不存在 | ollama 中未 pull 该模型 | `ollama pull <model>` 后重试 |
| 单 Skill 重建失败 | 网络抖动 / LLM timeout | 跳过该 Skill,继续后续,log 留痕 |
| 磁盘满 | vector 体积过大 | 清理 `vector_index/*.vec` 旧版本 |

## 6. 性能基线

| Skill 数 | ollama(nomic-embed-text) | claude-cli |
|---|---|---|
| < 50 | < 1 min | < 1 min |
| 50-200 | 1-5 min | 1-5 min |
| 200-1000 | 5-30 min | 5-30 min |
| > 1000 | 异步后台 | 异步后台 |

## 7. 关联

- `docs/runbooks/knowledge-bootstrap.md` 启用步骤
- `scripts/check_knowledge_base.py` 一致性校验
- `scripts/check_embedding_backend.py` LLM backend 硬约束
- `shared/GRAPHIFY-CONVENTION.md §1.1` LLM backend 限制