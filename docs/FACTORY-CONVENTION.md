# FACTORY-CONVENTION.md · V1.1 Factory 子系统约定

> **状态**:V1.1 引入(随 factory-mounting 实施落地)
> **生效日期**:2026-07-01
> **配套 ADR**:ADR-009(挂载策略)+ ADR-010(6 模块复用)+ ADR-011(三级目录)+ ADR-012(知识库)
> **本文件不入 `shared/` 契约层**:作为 Factory 子系统**内部约定**,所有 V1.1 subagent / checker / 部署脚本必须遵循

## §1 路径约定(详见 ADR-011)

所有 Factory 路径常量集中在 `scripts/factory_paths.py`。使用方式:

```python
from scripts.factory_paths import (
    WORKSPACE_ROOT,
    SKILL_REPO_DIR, SKILL_REPO_RAW_DIR, SKILL_REPO_ITERATIONS_DIR, SKILL_REPO_FUSED_DIR,
    SANDBOX_DIR, WORKFLOW_CONFIG_DIR, EVOLUTION_LOG_DIR,
    SKILL_REGISTRY_DIR, VECTOR_INDEX_DIR, FULLTEXT_INDEX_DIR,
    GRAPH_CACHE_DIR, FUSION_CANDIDATES_DIR, WORKFLOW_PATTERNS_DIR,
    KNOWLEDGE_DIR, PROACTIVITY_DIR,
    get_skill_repo_path, get_sandbox_path, get_workflow_path,
    get_evolution_log_path, get_skill_registry_path, get_vector_index_path,
)
```

### §1.1 skill_repo/ 四级目录(V1.1 M5 起)

| 目录 | 写入方 | 修改规则 |
|---|---|---|
| `raw/<skill_id>/<version>.md` + `<version>.sha256` | warehouse Agent(orchestrator 兼) | **只读**(baseline 不可改) |
| `iterations/<skill_id>/<task_id>/<from>-<to>.md` + `patch.diff` + `metadata.json` | Refine Agent | append-only |
| `fused/<merged_skill>/<task_id>/merged.md` + `manifest.md` + `metadata.json` | Fusion Agent | append-only |
| `_deprecated/<skill_id>/<archive_date>_<seq>/` + `baseline.md` + `baseline.sha256` + `archive_metadata.json` | auto_archive_runner.py / archive_wakeup | append-only(per-skill 每日 seq 计数) |

`pre_write_hook.py` 硬拦截写 `raw/*.md` 和 `raw/*.sha256`(ADR-011 §6)。

### §1.1.1 auto_archive 双写流程(ADR-016)

| 步骤 | 写入路径 | 内容 |
|---|---|---|
| 1 | `_deprecated/<id>/<date>_<seq>/baseline.md` | cp from raw/<id>/<version>.md |
| 2 | `_deprecated/<id>/<date>_<seq>/baseline.sha256` | sha256(baseline.md) |
| 3 | `_deprecated/<id>/<date>_<seq>/archive_metadata.json` | 10 字段(见 ADR-016) |
| 4 | `knowledge/skill_registry/<id>.json` | mutate risk_level → archive |

`<seq>` = per-skill 每日计数器,2 位零补,01 起跳。

### §1.2 workflow_config/ 单工作流目录

```
workflow_config/<workflow_id>/
├── definition.json     # 节点 + 边 + 分支 + 异常策略
├── bindings.json       # 节点 → Skill 绑定(含版本)
└── versions.json       # 版本历史(audit)
```

校验由 `scripts/check_workflow_json.py` 执行。

### §1.3 knowledge/ 4 层(详见 ADR-012)

```
knowledge/
├── skill_registry/<skill_id>.json          # L1 结构化
├── vector_index/<skill_id>.vec              # L2 语义(faiss/chroma)
├── fulltext_index/inverted.json             # L4 全文(关键词 → Skill ID)
├── graph-cache/graph.json                   # L3 关系(Graphify)
├── fusion_candidates/<theme>.json          # Fusion 可选项
├── workflow_patterns/<pattern>.json         # 工作流模板
└── audit.log                                # auditor 全链路留痕(V1.0 已有)
```

LLM 调用 backend 强制 `--backend ollama` 或 `--backend claude-cli`(数据出域硬约束)。

### §1.4 sandbox/ 隔离环境

每个 Factory 任务有独立沙箱:

```
sandbox/<task_id>/
├── input/        # 输入数据
├── output/       # 沙箱运行产物
├── log/          # 训练日志
└── result.json   # 评测结果
```

### §1.5 evolution_log/ 双轨制

| 文件命名 | 用途 | 写入方 |
|---|---|---|
| `YYYY-MM-DD.fault.jsonl` | 失败/回归/熔断 | executor / monitor B 级 |
| `YYYY-MM-DD.thought.jsonl` | 规划/推理/注解 | judge planner / monitor A 级 |
| `YYYY-MM-DD.jsonl` (legacy) | V1.0 单轨 | — (grace 期 1 个月) |

字段映射:`pain_grade=A → thought.jsonl`,`B → fault.jsonl`,`C → no log`(详见 ADR-014)

每行 JSON 必含字段(由 `scripts/check_evolution_log.py` 校验):

```json
{
  "ts": "2026-07-01T12:00:00Z",
  "task_id": "evolve-20260701-xxx",
  "factory_kind": "refine",       // pain | refine | fusion | workflow | feedback | archive_wakeup
  "skill_id": "docx",
  "level": "L1",                   // L1 | L2 | L3 | L4
  "actor": "refine_agent",
  "event": "change_plan_created",
  "track": "thought"              // 可选;fault | thought;与文件名交叉校验
}
```

详细背景与决策见 ADR-013;日常轮转与 legacy 迁移见 `docs/runbooks/evolution-log-rotation.md`;迁移脚本 `scripts/migrate_evolution_log_v11.py`(默认 `--dry-run`)。

### §1.5.1 pain_grade 分类规则（ADR-014 · V1.1 M4 引入）

Monitor 在统计完原始运行数据后，会按下面规则把疼痛事件分到 A / B / C 三级。命名用 `grade` 不用 `severity` —— `severity` 在 monitor.md「四不原则」中已被钉为禁词（『不判定风险等级』），属于纯计数分级而非风险裁决。

| `pain_grade` | 写入路径 | 触发条件 | 字段来源 |
|---|---|---|---|
| **A** | `evolution_log/<date>.thought.jsonl` | 跨 Skill 系统性问题：同根因命中 ≥ `{rules.pain_grade.level_A_cross_skill_threshold}` 个 Skill，发生在最近 `{rules.pain_grade.level_A_lookback_days}` 天内 | `rules.json → pain_grade.*` |
| **B** | `evolution_log/<date>.fault.jsonl` | 单 Skill 的规则 / 参数 / 边界缺陷（不满足 A 的跨 Skill 条件） | monitor 落库时自填 |
| **C** | （不写日志） | 短暂网络抖动 / timeout 噪声：在 `{rules.pain_grade.level_C_transient_window_minutes}` 分钟内累计 ≤ `{rules.pain_grade.level_C_max_calls}` 次的瞬时错误 | `rules.json → pain_grade.*` |

**关键约束**：

- A / B 写入路径分流对应 ADR-013（evolution_log 双轨制）—— `*.thought.jsonl` 是"洞察流"，`*.fault.jsonl` 是"故障流"。
- C 级**不落盘**（纯噪声，避免污染故障库），仅在 monitor 内部窗口统计。
- 三个等级**不**与 `feedback_severity`（用户输入的 low/medium/high）冲突 —— `feedback_severity` 是用户主观严重度，`pain_grade` 是 monitor 客观计数分级，两者独立字段。

## §2 change_plan.factory_metadata JSON Schema

Factory 任务挂在 `change_plan.factory_metadata`(详见 ADR-010 §1)。三个 factory_kind 各自 schema:

### §2.1 Refine factory_metadata

```json
{
  "kind": "refine",
  "baseline_hash": "sha256:abc...",      // 必填,SHA-256 格式
  "delta_scope": [                       // 必填,非空 array[string]
    "runtime_params.docx_table_density",
    "evolvable_section.retry_count"
  ],
  "modified_params": {                   // 可选
    "docx_table_density": {"from": 0.5, "to": 0.7},
    "retry_count": {"from": 1, "to": 2}
  },
  "created_by": "refine_agent",          // 必填,refine_agent | analyze_agent | human
  "created_at": "2026-07-01T12:00:00Z"  // 必填,ISO8601
}
```

校验:`scripts/check_refine_metadata.py`。

### §2.2 Fusion factory_metadata

```json
{
  "kind": "fusion",
  "source_skills": ["pdf_extract", "docx_extract"],  // 必填,长度 ≥ 2
  "merged_skill_id": "pdf_docx_extract",             // 推荐,推导自 source_skills
  "common_dependencies": ["python-docx>=1.1.0"],    // 必填,所有 source skills dependencies 并集
  "manifest_path": ".workspaces/skill-evolution/skill_repo/fused/pdf_docx_extract/evolve-20260701-xxx/manifest.md",  // 必填
  "context_isolation_design": {                       // 可选
    "shared_namespace": "pdf_docx_extract.shared",
    "isolated_namespaces": {
      "pdf_extract": "pdf_docx_extract.pdf_extract",
      "docx_extract": "pdf_docx_extract.docx_extract"
    }
  },
  "created_by": "fusion_agent",
  "created_at": "2026-07-01T12:00:00Z"
}
```

顶层额外字段(沿用 V1.0 L3 借鉴约定):

```json
{
  "is_cross_learn": true,                            // 必填 true
  "source_skill_id": "pdf_extract"                   // 必填,取 source_skills[0]
}
```

校验:`scripts/check_fusion_metadata.py`。

### §2.3 judge_result.evaluation_report JSON Schema(§8 acceptance_verify)

```json
{
  "acceptance_passed": true,
  "factory_kind": "refine",            // refine | fusion | workflow
  "checked_rules": [
    "baseline_hash_match",
    "delta_scope_valid",
    "metadata_exists"
  ],
  "metrics": {
    "exec_time_ms": 234,
    "token_cost": 1523,
    "memory_mb": 45,
    "error_rate": 0.02
  },
  "judge_signoff": "approved",         // approved | rejected
  "timestamp": "2026-07-01T12:00:00Z"
}
```

`acceptance_passed=false` **或** 任意必检项失败 → `reject_reason.failed_check = "acceptance_verify"` 整体驳回。

### §2.4 `judge_result.preflight_plan`(V1.1 M5 新增 · ADR-015)

Planner 阶段产出(七重审核**前**)的前瞻性执行蓝图。**可选**字段,缺省/异常时静默降级为无 planner 模式(V1.0 行为)。

```json
{
  "preflight_plan": {
    "steps": [
      {"actor": "executor", "action": "modify_param", "estimated_cost": 0.5},
      {"actor": "auditor", "action": "snapshot_capture", "estimated_cost": 0.1}
    ],
    "gates": [
      {"metric": "success_rate_30d", "threshold": 0.95},
      {"metric": "error_rate", "threshold": 0.01}
    ],
    "rollback": {
      "vector": "executor:snapshot:rollback_to:<previous_task_id>"
    }
  }
}
```

**字段约束**:

| 字段 | 类型 | 必填 | 上限 |
|---|---|---|---|
| `steps` | array | optional | 长度 ≤ 10 |
| `steps[].actor` | string | 必填 | — |
| `steps[].action` | string | optional | — |
| `steps[].estimated_cost` | number | optional | ≥ 0(USD) |
| `gates` | array | optional | 长度 ≤ 5 |
| `gates[].metric` | string | 必填 | — |
| `gates[].threshold` | number | 必填 | — |
| `rollback` | object | optional | — |
| `rollback.vector` | string | 必填(若 rollback 存在) | 长度 ≤ 200 字符 |

**注意**:与 `evaluation_report` 字段(§2.3 acceptance_verify 产出)**并存但独立**。
- 前者决定「怎么执行」(前瞻,Planner 阶段)
- 后者决定「执行结果是否被接受」(回顾,§8 验收)
- 二者校验逻辑独立,不得交叉耦合。

**降级路径**:
- 字段缺失 / 类型错误 → 静默降级,`preflight_plan` 不挂载,走 V1.0 行为
- 长度超上限 → 静默降级,不发 warning
- Planner 阶段异常 → 同上

校验:`scripts/check_judge_result.py`(独立校验块,与 `evaluation_report` 互不耦合)。

## §3 workflow_config JSON Schema

### §3.1 definition.json

```json
{
  "workflow_id": "document-extract-pipeline",
  "version": "1.0.0",
  "nodes": [
    {
      "id": "ingest_docx",
      "type": "skill",
      "skill_ref": "docx@1.4.2",
      "input_mapping": {"file_path": "${input.file_path}"},
      "output_mapping": {"text": "${node.output.text}"},
      "on_error": "retry"
    },
    {
      "id": "check_table_density",
      "type": "control",
      "control_type": "if",
      "condition": "${node.output.tables.length > 0}",
      "on_error": "abort"
    },
    {
      "id": "loop_summarize",
      "type": "loop",
      "loop_body": ["summarize_table"],
      "loop_until": "${node.output.iteration >= 10}",
      "max_iterations": 10,
      "on_error": "fallback"
    }
  ],
  "edges": [
    {"from": "ingest_docx", "to": "check_table_density"},
    {"from": "check_table_density", "to": "loop_summarize", "condition": "true_branch"}
  ],
  "branches": [
    {"condition": "${node.output.tables.length > 0}", "true_path": "loop_summarize", "false_path": "skip"}
  ],
  "error_handlers": {
    "ingest_docx": {"on_error": "retry", "max_retries": 3, "timeout_ms": 5000},
    "loop_summarize": {"on_error": "fallback", "fallback_node": "skip"}
  },
  "config": {
    "max_execution_time_ms": 30000,
    "parallelism_limit": 3
  }
}
```

校验由 `scripts/check_workflow_json.py` 执行(DAG 校验 + 节点 ID 唯一 + 边不悬空)。

### §3.2 bindings.json

```json
{
  "workflow_id": "document-extract-pipeline",
  "bindings": {
    "ingest_docx": {"skill_id": "docx", "skill_version": "1.4.2", "frozen": true},
    "summarize_table": {"skill_id": "llm-summarize", "skill_version": "2.1.0", "frozen": true}
  },
  "frozen": true,
  "frozen_reason": "L3 灰度锁定中,禁止 Skill 更新"
}
```

`frozen=true` 时,workflow 锁死 Skill 版本,即使 Skill 更新也不重新绑定。

### §3.3 versions.json

```json
{
  "workflow_id": "document-extract-pipeline",
  "versions": [
    {
      "version": "1.0.0",
      "created_at": "2026-07-01T12:00:00Z",
      "created_by": "workflow_builder_agent",
      "summary": "初始版本,5 节点串行+分支"
    }
  ]
}
```

## §4 knowledge/skill_registry JSON Schema

每个 Skill 一份 JSON(详见 ADR-012 §13.2):

```json
{
  "skill_id": "docx",
  "version": "1.4.2",
  "registered_at": "2026-07-01T12:00:00Z",
  "registered_by": "monitor_agent",
  "registration_kind": "first_seen",   // first_seen | refine | fusion | manual

  "capability": {
    "name": "Word 文档读取与转换",
    "description": "从 .docx 文件抽取文本、表格、图片,转换为 Markdown / HTML",
    "tags": ["document", "office", "extraction", "markdown"],
    "input_schema": {
      "type": "object",
      "properties": {
        "file_path": {"type": "string", "format": "path"},
        "extract_tables": {"type": "boolean", "default": true}
      },
      "required": ["file_path"]
    },
    "output_schema": {
      "type": "object",
      "properties": {
        "text": {"type": "string"},
        "tables": {"type": "array"},
        "images": {"type": "array"}
      }
    }
  },

  "dependencies": ["python-docx>=1.1.0", "Pillow>=10.0"],
  "evolution_history": [
    {
      "task_id": "evolve-20260630-a1b2c3",
      "kind": "pain",
      "from_version": "1.4.0",
      "to_version": "1.4.2",
      "modified_by": "refine_agent",
      "timestamp": "2026-06-30T03:15:00Z",
      "summary": "runtime_params.docx_table_density 0.5→0.7;retry_count 1→2"
    }
  ],

  "fusion_candidates": ["pptx", "pdf_extract"],
  "common_workflows": ["document-extract-pipeline", "docx-to-md"],

  "embedding_ref": "vector_index/docx.vec",
  "graph_node_ref": "skill://docx@1.4.2",

  "risk_level": "tool",                // core | tool | archive
  "call_count_30d": 1247,
  "avg_latency_ms": 234,
  "success_rate_30d": 0.943
}
```

校验:`scripts/check_knowledge_base.py`。

## §5 Factory 7 角色 ↔ subagent 映射(详见 ADR-009)

| Factory 角色 | Subagent | 权定位 |
|---|---|---|
| Factory Master | `skill-evolution-orchestrator` | 调度路由 + 路径台账 |
| Skill Refine | `skill-evolution-refine` | SUGGEST(起草 ChangePlan) |
| Skill Fusion | `skill-evolution-fusion` | SUGGEST(起草融合方案) |
| Workflow Builder | `skill-evolution-workflow` | SUGGEST(起草 workflow_config) |
| Test & Evaluate | `skill-evolution-judge §8` | 决策(§8 acceptance_verify) |
| Warehouse Manager | orchestrator(路径) + auditor(快照) | 调度 + 监督 |
| Monitor & Feedback | `skill-evolution-monitor §Feedback` | 观测 |

subagent 总数 9 个:`monitor` / `analyzer` / `judge` / `executor` / `auditor` / `orchestrator` / `refine` / `fusion` / `workflow`。

## §6 task_id 命名空间

所有 Factory 任务**沿用** `evolve-<YYYYMMDD>-<uuid6>` 格式(详见 ADR-010 §2.1)。
差异由 `context.factory_kind` enum 区分:`pain` | `refine` | `fusion` | `workflow` | `feedback`。

## §7 11 状态机(零改动)

11 状态机**完全不变**(详见 ADR-010 §2.4):

```
pending → analyzing → planned → judging → executing → finished
                                    ↓             ↓
                                  rejected      observing → finished / rollback
                                                  ↓
                                              rollback / archived
```

Factory 任务走相同流水线,差异由 `audit_record.stage` + `change_plan.factory_metadata.kind` 区分。

## §8 6 模块所有权(零改动,详见 ADR-010 §1)

```python
MODULE_OWNER = {
    "context":        frozenset({"monitor_agent"}),
    "change_plan":    frozenset({"analyze_agent", "refine_agent",
                                 "fusion_agent", "workflow_builder_agent"}),
    "judge_result":   frozenset({"judge_agent"}),
    "execute_result": frozenset({"execute_agent"}),
}
```

`assert_module_ownership` 用 `operator in MODULE_OWNER[stage]` 校验。

## §9 LLM backend 硬约束(数据出域零容忍)

沿用 `shared/GRAPHIFY-CONVENTION.md §1.1` + ADR-012 §5:

- ✅ 允许:`--backend ollama` / `--backend claude-cli`
- ❌ 禁止:`claude` / `openai` / `gemini` / `anthropic` / `azure-openai` / `huggingface-hub`

校验:`scripts/check_embedding_backend.py`(静态扫描 Python 源,剥离 docstring 后正则匹配)。

## §10 部署与初始化命令

```bash
# 1. 创建所有 Factory 目录
python scripts/factory_paths.py ensure-dirs

# 2. 写集中路径配置
python scripts/factory_paths.py write-json

# 3. 自检(15/15 PASS)
python scripts/check_all.py --root .

# 4. (可选)打印路径清单
python scripts/factory_paths.py list-paths
```

## §11 兼容性与回滚

### V1.0 完全兼容

- 5+1 subagent 全部保留
- shared/ 7 份契约零改动
- 7 个 V1.0 checker 全部保留 + 加 8 个 V1.1 checker
- V1.0 evolve-* 任务**完全兼容**(`analyze_agent` 仍在 `MODULE_OWNER["change_plan"]` 中)

### 回滚路径

```bash
# 1. 恢复 V1.0 state_machine.py
cp .workspaces/skill-evolution/proactivity/v10_snapshots/state_machine.py.v10 scripts/state_machine.py
cp .workspaces/skill-evolution/proactivity/v10_snapshots/task_update.py.v10 scripts/task_update.py

# 2. 删除 V1.1 新增 subagent
rm .claude/agents/skill-evolution-refine.md
rm .claude/agents/skill-evolution-fusion.md
rm .claude/agents/skill-evolution-workflow.md

# 3. 还原 3 个扩写的 subagent(从 git 历史)
git checkout HEAD~1 -- .claude/agents/skill-evolution-orchestrator.md
git checkout HEAD~1 -- .claude/agents/skill-evolution-judge.md
git checkout HEAD~1 -- .claude/agents/skill-evolution-monitor.md

# 4. 还原 check_agents_consistency.py
git checkout HEAD~1 -- scripts/check_agents_consistency.py

# 5. 验证 V1.0 7/7 PASS
python scripts/check_all.py --root .
```

详细回滚步骤见 `docs/runbooks/evolution-factory-onboarding.md`。

---

> 本文档与 ADR-009/010/011/012 配套使用。任何对本文件的修改需同步更新对应 ADR 与 runbook。
> 本文件**不入** `shared/` 契约层(仅 Factory 子系统内部约定)。