# Runbook: Fusion 任务完整生命周期

> **适用版本**:V1.1.0
> **触发场景**:用户显式提交 `fusion_request`(如"把 pdf_extract 和 docx_extract 融合成一个 document_extract")
> **响应时效**:从派发到归档 ≤ 60 min(L3 借鉴通道 + 依赖去重 + manifest 生成)
> **关联**:`skill-evolution-fusion.md` subagent prompt + ADR-010 §2.2

## 1. 现象

- 用户输入自然语言 Fusion 请求
- 涉及 ≥ 2 个源 Skill
- 产物是 fused/ 下的 merged.md + manifest.md

## 2. 完整生命周期(10 步)

### Step 1:用户输入 → orchestrator 接收

```
把 pdf_extract 和 docx_extract 融合成一个 document_extract,
对外暴露统一 API,内部按文件后缀路由
```

orchestrator 解析 source_skills = ["pdf_extract", "docx_extract"]。

### Step 2:orchestrator 调 task_create.py

```bash
python scripts/task_create.py --skill-id document_extract \
  --context '{"factory_kind": "fusion", "source_skills": ["pdf_extract", "docx_extract"]}'
```

### Step 3:orchestrator 派发 skill-evolution-fusion

```bash
Task(subagent_type=skill-evolution-fusion, prompt="<task_id>")
```

Fusion agent 启动。

### Step 4:Fusion 起草 ChangePlan(10 步内部流程)

1. 接收任务(`factory_kind=fusion` + `source_skills`)
2. 拉多源 baseline(并行读 `skill_repo/raw/pdf_extract/<v>.md` + `docx_extract/<v>.md`)
3. 查 `knowledge_search.py --kind fusion --query "document extraction"` 找补充候选
4. 依赖去重 + 公共逻辑抽离
5. 上下文隔离设计(`<merged_skill_id>.<source_skill_id>.<context_var>`)
6. 生成融合主干代码 → `merged.md`
7. 写 `manifest.md`(子能力清单 + 来源追溯 + 公共依赖 + 测试覆盖)
8. 起草 ChangePlan:
   - `change_plan.modify_action = "cross_skill_absorb"`
   - `change_plan.is_cross_learn = true`
   - `change_plan.source_skill_id = "pdf_extract"`
   - `change_plan.factory_metadata = {kind: "fusion", source_skills, merged_skill_id, common_dependencies, manifest_path, ...}`
9. 落产物 → `skill_repo/fused/document_extract/<task_id>/{merged.md, manifest.md, metadata.json}`
10. 调 `task_update.py stage=change_plan new_status=planned operator=fusion_agent`

### Step 5:orchestrator 派发 skill-evolution-judge

七重审核 + §8 acceptance_verify:

**七重审核**(L3 路径):
- ① pain_trigger(force_trigger 豁免)
- ② skill_permission(document_extract 是 tool,允许 L3)
- ③ global_quota(monthly_cross_skill_quota 未耗尽)
- ④ level_judgment(cross_skill_absorb → L3)
- ⑤ l1_param_delta(N/A,L3 不检查)
- ⑥ l3_admission(三件套:source_success_rate ≥ 95% / similarity ≥ 0.80 / min_sample_size ≥ 100 / stability ≥ 72h)
- ⑦ circuit_breaker

**§8 acceptance_verify**:
- source_skills 长度 ≥ 2 ✓
- 每个 source_skill baseline 存在 ✓
- manifest_path 指向真实文件 ✓
- manifest.md 含子能力清单 + 来源追溯 + 公共依赖 + 测试覆盖 ✓
- common_dependencies 是 source_skills dependencies 并集 ✓
- 上下文隔离设计文档完整 ✓

→ 通过则 `judge_result.evaluation_report.acceptance_passed = true`,进入 L3 异步灰度。

### Step 6:L3 异步灰度(24h)

`execution_mode = "async_observe"`,`observe_window = {duration_ms: 86400000, metrics: ["error_rate", "p95_latency"]}`。

→ 状态 `observing`(不阻塞主队列)。

### Step 7:orchestrator 派发 skill-evolution-executor

24h 灰度通过 → Executor 落地:
- 在 `sandbox/<task_id>/output/` 备份前/后版本
- git commit + SHA-256
- 写入 `execute_result.shadow_metrics`(4 项指标)
- 调 `task_update.py stage=execute_result new_status=finished operator=execute_agent`

### Step 8:warehouse 自动入册(orchestrator 兼)

```bash
python scripts/knowledge_register.py --skill-id document_extract \
  --source-skills pdf_extract docx_extract \
  --manifest-path skill_repo/fused/document_extract/<task_id>/manifest.md
```

注册到 `knowledge/skill_registry/document_extract.json`,并触发后台 embedding 生成。

### Step 9:auditor 留痕

写入 `knowledge/audit.log` + `evolution_log/<date>.jsonl`。

### Step 10:task_status → archived

## 3. Fusion 与 L3 借鉴的边界(详见 ADR-011 §"边界混淆")

| 维度 | Fusion | L3 借鉴 |
|---|---|---|
| **产物** | 单一新 Skill 替换目标 | 增量追加到目标 Skill |
| **modify_action** | cross_skill_absorb | cross_skill_absorb |
| **副作用** | 创建新 skill_registry 条目 | 修改已有 skill_registry 条目 |
| **回滚** | 删除新条目 + 恢复原 source_skills | revert 增量内容 |

判定:`factory_kind=fusion` 走 Fusion 流程,`factory_kind=pain` + `modify_action=cross_skill_absorb` 走 L3 借鉴。

## 4. 异常处理

| 异常 | 触发场景 | 响应 |
|---|---|---|
| source_skills 缺失 | `skill_repo/raw/<id>/<v>.md` 不存在 | 写 `[ADVISORY-FUSION-SOURCE-MISSING]`,任务失败 |
| 源 Skill 含 core_body | manifest.md 提到 core_body 修改 | 拒绝,提示用户走 L4 人工 + 切分任务 |
| L3 准入门槛未达 | source_success_rate < 95% | Judge 驳回,建议用户先优化源 Skill |
| 灰度期间 error_rate 超阈值 | 24h 内失败率超阈值 | 自动回滚 + `execute_result.rollback_flag=true` |
| manifest.md 写入失败 | 磁盘满 / 权限错 | 整体任务失败,退回到 `pending` 状态 |

## 5. 关联

- `skill-evolution-fusion.md` subagent prompt
- `docs/FACTORY-CONVENTION.md §2.2` Fusion factory_metadata schema
- `docs/architecture/adr/011-skill-repo-three-tier-layout.md` §"Fusion 与 L3 借鉴边界混淆"