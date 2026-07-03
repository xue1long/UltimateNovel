# Fusion Manifest Schema — `fusion-manifest.json` 契约

> **Schema 版本**: 1.0.0
> **日期**: 2026-07-03
> **作者**: skill-evolution-fusion
> **关联**: `../adr/0001-novel-fusion-architecture.md` / `../novel-fusion-design.md` / `../../docs/FACTORY-CONVENTION.md` (父仓契约指针)
> **JSON Schema 方言**: Draft 2020-12
> **配套 checker**: `scripts/check_fusion_manifest.py` — 父仓 checker,novel-fusion 框架不内置;需在 skill-evolution-studio 仓内运行

> **注**: 本文档已从父仓 skill-evolution-studio 归档到 novel-fusion 框架仓的 `docs/fusion-manifest.schema.md`。所有相对路径已重写。

---

## §1 Purpose（用途）

`fusion-manifest.json` 是 novel-fusion 项目（22 来源 → 8 层架构）为**每个融合模块**挂载的契约文件，路径在 `packages/<layer>/<module_id>/fusion-manifest.json`。

它回答 9 个问题：

1. 我是谁（identity）
2. 我从哪里来（lineage）
3. 我接受什么 / 输出什么（public API）
4. 我依赖谁（dependencies）
5. 我读哪些 rules.json 配置（configuration）
6. 我必须通过哪些评审门（quality gates）
7. 我如何被测试（tests）
8. 我会怎么坏（risk）
9. 上次审计是谁（audit）

**生产者**: `skill-evolution-fusion`（V1.1）以及未来 `novel-fusion` planner
**消费者**: `skill-evolution-judge`（per-module `acceptance_verify`）/ `skill-evolution-executor`（apply + rollback）/ `skill-evolution-auditor`（lineage hash spot-check）

---

## §2 Schema（JSON Schema Draft 2020-12）

完整 schema 见 `docs/fusion/fusion-manifest.schema.json`（待写；本框架仓内对应路径 `fusion-manifest.schema.json` 将在 Phase 1 实施中补充）。关键字段约束：

```yaml
required: [schema_version, module_id, version, layer, purpose,
           lineage, public_api, dependencies, configuration,
           quality_gates, tests, risk, audit]

# lineage 单条约束
lineage[].license.spdx_id: SPDX identifier | "UNKNOWN"(无 LICENSE 文件的项目用)
lineage[].license.compatible: boolean(UNKNOWN 项目为 false;显式 SPDX 为 true 表示已审查)
lineage[].license.commercial_license_obtained?: boolean(可选,默认 false;仅 AGPL-* 双重授权项目用)
lineage[].reuse: enum[none | idea-only | snippet | full-file]
lineage[].commit_sha: pattern ^[0-9a-f]{7,40}$

# configuration 路径必须可解析
configuration[].rules_path: 必须以 15 个顶级 key 之一开头
  (cost | evolution_factory | harness | graphify | pain |
   pain_grade | archive_wakeup | skill_level | quota |
   l1_param | l3_admission | l3_canary | stop_loss |
   circuit_breaker | auto_archive)

# audit.source_aggregate_hash 必须可独立计算
audit.source_aggregate_hash: pattern ^sha256:[0-9a-f]{64}$
# 计算公式: sha256("\n".join(sorted(item.commit_sha for item in lineage)))
```

---

## §3 字段速查表

| 字段 | 类型 | 必填 | 描述 | 示例 |
|---|---|---|---|---|
| `schema_version` | semver | yes | 本 schema 版本 | `"1.0.0"` |
| `module_id` | kebab | yes | 唯一 id = 包目录名 | `"llm-adapter"` |
| `version` | semver | yes | 模块版本，独立于 schema | `"0.3.1"` |
| `layer` | enum L1-L8 | yes | 8 层栈位置 | `"L1"` |
| `purpose` | 8-200 字符 | yes | 一句话用途，无 markdown | `"Unified LLM provider abstraction over 9 protocols"` |
| `lineage` | array≥1 | yes | 来源项目，每个含 `project_id` / `file_path` / `commit_sha` / `license` / `reuse` | 见 §4-§6 |
| `public_api.input_schema` | JSON Schema | yes | 调用方输入契约 | `{"type":"object",...}` |
| `public_api.output_schema` | JSON Schema | yes | 成功输出契约 | — |
| `public_api.error_schema` | JSON Schema | no | 错误信封 | — |
| `public_api.protocol` | enum | no | 调用通道 | `"inproc" \| "mcp-tool" \| "rest" \| "grpc" \| "markdown-block"` |
| `dependencies.modules` | array | yes | 内部模块依赖 | `[{"module_id":"foreshadow-ledger",...}]` |
| `dependencies.llm_providers` | array | yes | LLM 提供方要求 | 见 §4 |
| `dependencies.python_packages` | PEP 508 array | no | Python 包依赖 | `["pydantic>=2.6"]` |
| `configuration[].rules_path` | dot-path | yes | rules.json JSON-pointer | `"cost.budget.per_task_usd_soft_cap"` |
| `configuration[].type` | enum | yes | 值类型 | `"number"` |
| `configuration[].default` | any | yes | 缺省 fallback | `5.0` |
| `quality_gates.dimensions[]` | array≥1 | yes | 评审维度 | 见 §5 |
| `quality_gates.min_pass_rate` | 0-1 | no (默认 0.75) | 通过阈值 | `0.875` |
| `tests.fixtures[]` | array | yes | 夹具 + golden 文件对 | 见 §4 |
| `tests.regression_suite` | string | no | pytest 路径 | `"tests/modules/llm-adapter.test.py"` |
| `risk.scenarios[]` | array | yes | 风险情景 | 见 §4 |
| `risk.rollback.vector` | regex | yes | 回滚指令 | `"executor:snapshot:rollback_to:..."` |
| `risk.rollback.snapshot_ref` | path | yes | 已知良好快照 | `<packages>/<layer>/<module_id>/snapshot.md` |
| `audit.fused_at` | ISO8601 | yes | manifest 首次生产 | `"2026-07-03T10:00:00Z"` |
| `audit.fused_by` | string | yes | 作者主体 | `"skill-evolution-fusion"` |
| `audit.last_verified_at` | ISO8601 | yes | 上次 acceptance_verify | `"2026-07-03T11:00:00Z"` |
| `audit.source_aggregate_hash` | sha256:hex | yes | lineage SHAs 哈希 | `"sha256:abc..."` |

> `rules_path` 指向的规则源自父仓 `.claude/rules.json` — novel-fusion 框架不内置此文件;运行期需在 skill-evolution-studio 仓内装配。

---

## §4 实例 1 — `llm-adapter`（L1）

```json
{
  "schema_version": "1.0.0",
  "module_id": "llm-adapter",
  "version": "0.3.1",
  "layer": "L1",
  "purpose": "统一 LLM 提供方抽象:9 种协议归一为一个 async chat() 返回 {tokens_in, tokens_out, latency_ms, model_class}",
  "lineage": [
    {
      "project_id": "InkOS",
      "file_path": "src/providers/bank.ts",
      "commit_sha": "1f0a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f90",
      "license": { "spdx_id": "AGPL-3.0-only", "evidence_path": "LICENSE", "compatible": false },
      "reuse": "idea-only",
      "notes": "AGPL:借鉴 auto-parse baseUrl/transport 概念;零行复制"
    },
    {
      "project_id": "NovelWriter_public",
      "file_path": "src/services/llm_adapters.py",
      "commit_sha": "9b8a7c6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f1a0b",
      "license": { "spdx_id": "AGPL-3.0-only", "evidence_path": "LICENSE", "compatible": false },
      "reuse": "idea-only",
      "notes": "AGPL:仅借鉴 OpenAI-compat 抽象设计"
    },
    {
      "project_id": "novelforge-agent",
      "file_path": "src/modelHint.ts",
      "commit_sha": "2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0c1d",
      "license": { "spdx_id": "MIT", "evidence_path": "LICENSE", "compatible": true },
      "reuse": "snippet",
      "notes": "MIT:copy cheap/standard/premium 三档 enum 与 cost-weighting 策略"
    }
  ],
  "public_api": {
    "protocol": "inproc",
    "input_schema": {
      "type": "object",
      "required": ["messages", "model_class"],
      "properties": {
        "messages": { "type": "array", "items": { "type": "object" } },
        "model_class": { "type": "string", "enum": ["cheap", "standard", "premium"] },
        "max_tokens": { "type": "integer", "minimum": 1 },
        "stream": { "type": "boolean", "default": false }
      }
    },
    "output_schema": {
      "type": "object",
      "required": ["text", "tokens_in", "tokens_out", "latency_ms", "model_used"],
      "properties": {
        "text": { "type": "string" },
        "tokens_in": { "type": "integer", "minimum": 0 },
        "tokens_out": { "type": "integer", "minimum": 0 },
        "latency_ms": { "type": "integer", "minimum": 0 },
        "model_used": { "type": "string" },
        "model_class": { "type": "string" }
      }
    },
    "error_schema": {
      "type": "object",
      "required": ["code", "message"],
      "properties": {
        "code": { "type": "string", "enum": ["provider_unreachable", "rate_limited", "context_overflow", "auth_failed"] },
        "message": { "type": "string" }
      }
    }
  },
  "dependencies": {
    "modules": [],
    "llm_providers": [
      { "provider_id": "ollama", "model_class": "cheap", "required": false },
      { "provider_id": "azure_openai", "model_class": "standard", "required": true },
      { "provider_id": "claude", "model_class": "premium", "required": false }
    ],
    "python_packages": ["httpx>=0.27", "pydantic>=2.6", "tenacity>=8.2"]
  },
  "configuration": [
    {
      "rules_path": "cost.budget.per_task_usd_soft_cap",
      "type": "number", "default": 5.0,
      "purpose": "单次 chat() 超过此上限则中止并降级到 cheap 模型"
    },
    {
      "rules_path": "cost.service_tier.default",
      "type": "string", "default": "standard",
      "purpose": "调用方未指定 model_class 时的默认档位"
    },
    {
      "rules_path": "harness.compatible_models",
      "type": "array", "default": ["MiniMax-M3", "MiniMax-M2.7", "MiniMax-M2.7-highspeed", "claude-opus-4-6", "gpt-4.1-mini"],
      "purpose": "允许路由的模型白名单"
    },
    {
      "rules_path": "graphify.allowed_backends",
      "type": "array", "default": ["ollama", "claude-cli"],
      "purpose": "LLM 流量限制在数据域内"
    }
  ],
  "quality_gates": {
    "dimensions": [
      { "id": "repetition", "name": "Provider 错误重复检测", "weight": 0.4, "threshold": 0.95, "evaluator": "regex" },
      { "id": "ai-tic-caps", "name": "Prompt 注入安全", "weight": 0.6, "threshold": 1.0, "evaluator": "rule-linter" }
    ],
    "min_pass_rate": 1.0
  },
  "tests": {
    "fixtures": [
      {
        "fixture_path": "scripts/__fixtures__/llm-adapter/ollama_cheap.json",
        "golden_path": "scripts/__fixtures__/llm-adapter/golden/ollama_cheap.json",
        "expected_outcome": "pass"
      },
      {
        "fixture_path": "scripts/__fixtures__/llm-adapter/rate_limited_then_ok.json",
        "golden_path": "scripts/__fixtures__/llm-adapter/golden/rate_limited_then_ok.json",
        "expected_outcome": "pass"
      }
    ],
    "regression_suite": "tests/modules/llm-adapter.test.py"
  },
  "risk": {
    "scenarios": [
      { "id": "R-LLM-001", "description": "所有配置提供方同时离线", "probability": "low", "impact": "high", "mitigation": "快速失败 PROVIDER_UNREACHABLE;L3 工作流降级到人工评审" },
      { "id": "R-LLM-002", "description": "成本上限中途被突破", "probability": "medium", "impact": "medium", "mitigation": "中止章节;发射 cost.exceeded 遥测;不自动回滚 baseline" }
    ],
    "rollback": {
      "vector": "executor:snapshot:rollback_to:evolve-20260628-aaaaaa",
      "snapshot_ref": "packages/llm-adapter/snapshots/evolve-20260628-aaaaaa/merged.md"
    }
  },
  "audit": {
    "fused_at": "2026-07-03T10:00:00Z",
    "fused_by": "skill-evolution-fusion",
    "last_verified_at": "2026-07-03T11:00:00Z",
    "source_aggregate_hash": "sha256:3f2a1e9b7c4d6e8f0a2b4c6d8e0f2a4b6c8d0e2f4a6b8c0d2e4f6a8b0c2d4e6f"
  }
}
```

> `scripts/__fixtures__/` 路径指向父仓 skill-evolution-studio — novel-fusion 框架不内置此目录;需在父仓 skill-evolution-studio/scripts/__fixtures__/ 装配。

---

## §5 实例 2 — `quality-gate-8dim`（L5）

```json
{
  "schema_version": "1.0.0",
  "module_id": "quality-gate-8dim",
  "version": "1.0.0",
  "layer": "L5",
  "purpose": "8 维章节接受门(来自 novelforge-agent),叠加 xt 25 条款 + autonovel slop-score",
  "lineage": [
    {
      "project_id": "novelforge-agent",
      "file_path": "src/gates/eight-dim.ts",
      "commit_sha": "5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e",
      "license": { "spdx_id": "MIT", "evidence_path": "LICENSE", "compatible": true },
      "reuse": "full-file",
      "notes": "MIT:最强遗产;8 维评估器 ported"
    },
    {
      "project_id": "xt-webnovel-writing",
      "file_path": "rules/anti-ai-25.yaml",
      "commit_sha": "6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f",
      "license": { "spdx_id": "UNKNOWN", "evidence_path": "README.md", "compatible": false },
      "reuse": "idea-only",
      "notes": "无 LICENSE:仅借鉴 25 条款规则结构"
    },
    {
      "project_id": "autonovel",
      "file_path": "src/slop/scorer.py",
      "commit_sha": "7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a",
      "license": { "spdx_id": "UNKNOWN", "evidence_path": "pyproject.toml", "compatible": false },
      "reuse": "idea-only",
      "notes": "无 LICENSE:仅借鉴 slop 双免疫设计"
    }
  ],
  "public_api": {
    "protocol": "inproc",
    "input_schema": {
      "type": "object",
      "required": ["chapter_text", "bible", "active_foreshadows", "model_class"],
      "properties": {
        "chapter_text": { "type": "string", "minLength": 1 },
        "bible": { "type": "object" },
        "active_foreshadows": { "type": "array" },
        "model_class": { "type": "string", "enum": ["cheap", "standard", "premium"] }
      }
    },
    "output_schema": {
      "type": "object",
      "required": ["verdict", "per_dim_score", "revise_recommendations"],
      "properties": {
        "verdict": { "type": "string", "enum": ["clean", "revise", "block"] },
        "per_dim_score": { "type": "object" },
        "revise_recommendations": { "type": "array", "items": { "type": "string" } }
      }
    }
  },
  "dependencies": {
    "modules": [
      { "module_id": "foreshadow-ledger", "min_version": "0.1.0", "optional": false },
      { "module_id": "llm-adapter", "min_version": "0.3.0", "optional": false }
    ],
    "llm_providers": [
      { "provider_id": "azure_openai", "model_class": "premium", "required": true },
      { "provider_id": "claude", "model_class": "premium", "required": false }
    ],
    "python_packages": []
  },
  "configuration": [
    {
      "rules_path": "cost.budget.per_task_usd_hard_cap",
      "type": "number", "default": 20.0,
      "purpose": "若跑全部 8 维+premium 会超此预算,降级机械维到 regex/cheap"
    },
    {
      "rules_path": "cost.service_tier.priority_multiplier",
      "type": "number", "default": 1.5,
      "purpose": "优先级任务(archive_wakeup / judge_l4_hold)成本倍率"
    },
    {
      "rules_path": "l3_canary.metrics",
      "type": "array", "default": ["error_rate", "p95_latency"],
      "purpose": "L3 canary 默认上报指标"
    }
  ],
  "quality_gates": {
    "dimensions": [
      { "id": "required-beats",          "name": "Required beats",               "weight": 0.15, "threshold": 0.85, "evaluator": "llm-judge" },
      { "id": "narrative-progress",      "name": "Narrative progress",           "weight": 0.10, "threshold": 0.80, "evaluator": "llm-judge" },
      { "id": "character-progress",      "name": "Character progress",           "weight": 0.10, "threshold": 0.80, "evaluator": "llm-judge" },
      { "id": "foreshadow-progress",     "name": "Foreshadow progress",          "weight": 0.15, "threshold": 0.90, "evaluator": "llm-judge" },
      { "id": "story-bible-consistency", "name": "Story-bible consistency",      "weight": 0.15, "threshold": 0.95, "evaluator": "llm-judge" },
      { "id": "prose-rhythm",            "name": "Prose rhythm",                 "weight": 0.10, "threshold": 0.75, "evaluator": "rule-linter" },
      { "id": "ending-hook",             "name": "Ending hook",                  "weight": 0.10, "threshold": 0.80, "evaluator": "llm-judge" },
      { "id": "repetition",              "name": "Repetition",                   "weight": 0.05, "threshold": 0.85, "evaluator": "embedding-cosine" },
      { "id": "ai-tic-caps",             "name": "AI-tic caps (xt 25)",          "weight": 0.05, "threshold": 1.00, "evaluator": "regex" },
      { "id": "slop-score",              "name": "Slop double-immunity",         "weight": 0.05, "threshold": 0.90, "evaluator": "llm-judge" }
    ],
    "min_pass_rate": 0.875
  },
  "tests": {
    "fixtures": [
      {
        "fixture_path": "scripts/__fixtures__/quality-gate-8dim/clean_chapter.json",
        "golden_path": "scripts/__fixtures__/quality-gate-8dim/golden/clean_chapter.json",
        "expected_outcome": "pass"
      },
      {
        "fixture_path": "scripts/__fixtures__/quality-gate-8dim/ai_tic_overflow.json",
        "golden_path": "scripts/__fixtures__/quality-gate-8dim/golden/ai_tic_overflow.json",
        "expected_outcome": "fail-then-revise"
      },
      {
        "fixture_path": "scripts/__fixtures__/quality-gate-8dim/bible_violation.json",
        "golden_path": "scripts/__fixtures__/quality-gate-8dim/golden/bible_violation.json",
        "expected_outcome": "fail-then-block"
      }
    ],
    "regression_suite": "tests/modules/quality-gate-8dim.test.py"
  },
  "risk": {
    "scenarios": [
      { "id": "R-QG-001", "description": "Premium 模型宕机,LLM-judge 维度卡死", "probability": "medium", "impact": "high", "mitigation": "自动降级到 standard;受影响维度标 confidence<1.0" },
      { "id": "R-QG-002", "description": "3 轮 revise 循环失控(接受循环暴冲)", "probability": "medium", "impact": "high", "mitigation": "3 轮失败后降级到 human_review_packet (L4 路径)" }
    ],
    "rollback": {
      "vector": "executor:snapshot:rollback_to:evolve-20260630-bbbbbb",
      "snapshot_ref": "packages/quality-gate-8dim/snapshots/evolve-20260630-bbbbbb/merged.md"
    }
  },
  "audit": {
    "fused_at": "2026-07-03T10:30:00Z",
    "fused_by": "skill-evolution-fusion",
    "last_verified_at": "2026-07-03T11:30:00Z",
    "source_aggregate_hash": "sha256:8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b"
  }
}
```

---

## §6 实例 3 — `foreshadow-ledger`（L2）

```json
{
  "schema_version": "1.0.0",
  "module_id": "foreshadow-ledger",
  "version": "0.2.0",
  "layer": "L2",
  "purpose": "每项目伏笔线 JSON 账本,生命周期 planted→building→paid|dropped|overdue;超期告警发射到 monitor",
  "lineage": [
    {
      "project_id": "show-me-the-story",
      "file_path": "internal/state/foreshadow.go",
      "commit_sha": "8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b",
      "license": { "spdx_id": "MIT", "evidence_path": "LICENSE", "compatible": true },
      "reuse": "snippet",
      "notes": "MIT:生命周期状态机 + 超期告警 idea"
    },
    {
      "project_id": "novelforge-agent",
      "file_path": "src/threads/lifecycle.ts",
      "commit_sha": "9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c",
      "license": { "spdx_id": "MIT", "evidence_path": "LICENSE", "compatible": true },
      "reuse": "idea-only",
      "notes": "MIT:状态命名 + 注入到章节 prompt"
    }
  ],
  "public_api": {
    "protocol": "mcp-tool",
    "input_schema": {
      "type": "object",
      "required": ["action"],
      "properties": {
        "action": { "type": "string", "enum": ["plant", "build", "pay", "drop", "list-active", "list-overdue"] },
        "thread_id": { "type": "string" },
        "chapter_id": { "type": "string" },
        "excerpt": { "type": "string", "maxLength": 500 }
      }
    },
    "output_schema": {
      "type": "object",
      "required": ["ok", "threads"],
      "properties": {
        "ok": { "type": "boolean" },
        "threads": { "type": "array" }
      }
    }
  },
  "dependencies": {
    "modules": [],
    "llm_providers": [],
    "python_packages": ["pydantic>=2.6"]
  },
  "configuration": [
    {
      "rules_path": "pain.failure_rate_threshold",
      "type": "number", "default": 0.15,
      "purpose": "30 章窗口超期伏笔占比超此阈值则升级 pain_grade=A"
    },
    {
      "rules_path": "graphify.query_timeout_ms",
      "type": "integer", "default": 30000,
      "purpose": "list-active 调用时遍历活动伏笔图的最大耗时"
    }
  ],
  "quality_gates": {
    "dimensions": [
      { "id": "foreshadow-progress", "name": "每章伏笔推进率", "weight": 1.0, "threshold": 0.80, "evaluator": "rule-linter" }
    ],
    "min_pass_rate": 1.0
  },
  "tests": {
    "fixtures": [
      {
        "fixture_path": "scripts/__fixtures__/foreshadow-ledger/plant_then_pay.json",
        "golden_path": "scripts/__fixtures__/foreshadow-ledger/golden/plant_then_pay.json",
        "expected_outcome": "pass"
      },
      {
        "fixture_path": "scripts/__fixtures__/foreshadow-ledger/overdue_alarm.json",
        "golden_path": "scripts/__fixtures__/foreshadow-ledger/golden/overdue_alarm.json",
        "expected_outcome": "pass"
      }
    ]
  },
  "risk": {
    "scenarios": [
      { "id": "R-FL-001", "description": "账本文件中途损坏", "probability": "low", "impact": "high", "mitigation": "原子写 + .bak;解析失败从 .bak 恢复;发射 PAIN grade=B" }
    ],
    "rollback": {
      "vector": "executor:snapshot:rollback_to:evolve-20260701-cccccc",
      "snapshot_ref": "packages/foreshadow-ledger/snapshots/evolve-20260701-cccccc/merged.md"
    }
  },
  "audit": {
    "fused_at": "2026-07-03T11:00:00Z",
    "fused_by": "skill-evolution-fusion",
    "last_verified_at": "2026-07-03T12:00:00Z",
    "source_aggregate_hash": "sha256:0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0c1d"
  }
}
```

---

## §7 校验规则（机器可校验，需配套 `check_fusion_manifest.py`）

JSON Schema 能表达大多数约束，但以下需要外部 linter（沿用 `scripts/check_fusion_metadata.py` 风格）：

> `check_fusion_manifest.py` / `check_fusion_metadata.py` 均为父仓 skill-evolution-studio 脚本 — novel-fusion 框架不内置此检查器;需在 skill-evolution-studio 仓内运行。

1. **`layer` ↔ `quality_gates` 耦合**:若 `layer == "L5"`,则 `dimensions` 必须包含至少 3 个 novelforge-agent 维度的 id;若 `layer == "L2"` 含 `foreshadow-progress`,evaluator 必须为 `"rule-linter"`。
2. **`lineage.license.compatible` 硬规则**(Q3 V1.2 修订,来自 `../license-audit.md`):三个 sub-rule 并存 ——
   - **R3.a(顶层 license,旧行为保留)**:若 `license.spdx_id ∈ {AGPL-*, GPL-*, SSPL-*, BSL-*}`,则 `license.reuse` **必须**为 `"none"` 或 `"idea-only"`;否则 manifest HARD-reject。
   - **R3.b(NEW · UNKNOWN-spdx 防漏)**:若 `lineage[i].license.spdx_id == "UNKNOWN"`(case-insensitive,**仅**针对无 LICENSE 文件的项目,如 Long-Novel-GPT / xt-webnovel-writing / autonovel)**且** `lineage[i].license.compatible != true`,则 `lineage[i].reuse` **必须**为 `"none"` 或 `"idea-only"`;否则 HARD-reject。
   - **R3.c(NEW · AGPL+commercial 双重授权豁免)**:若 `lineage[i].license.spdx_id` 以 `"AGPL-"` 开头 **且** `lineage[i].license.commercial_license_obtained == true`,则 R3 对该 lineage 条目**不触发**(`reuse` 可为任意值)。`commercial_license_obtained` 为可选字段,缺省 = false;仅 NovelForge / AI-NWA 等 AGPL+commercial 双重授权项目在已购买商业授权时填写。
3. **`dependencies.modules[].optional` vs `min_version`**:可选模块必须带 `"optional": true`;必选模块可省略字段(默认 false)。
4. **`quality_gates.dimensions[].weight` 求和**:总和 ≈ 1.0 (±0.05 容差);L5 特定要求 8 维 novelforge 加权和 ≥ 0.8。
5. **`audit.source_aggregate_hash` 重算**:auditor 独立计算 `sha256("\n".join(sorted(item.commit_sha for item in lineage)))`,不匹配则 reject。
6. **`risk.rollback.vector` 形态**:必须匹配 `^executor:snapshot:rollback_to:[A-Za-z0-9-]+$`。
7. **`configuration[].rules_path` 必须可解析**:每条路径必须真实存在于父仓 `.claude/rules.json` 中;linter 必须 `json.loads` 实际文件并 assert 路径存在;不接受"宽容缺路径"。
8. **`tests.fixtures` ↔ `__fixtures__/` 对齐**:每个 `fixture_path` 必须已被父仓 `scripts/check_all.py` 自动注入,否则 runner 无法解析。
9. **`layer` ↔ `dependencies.llm_providers` 要求**:L1 必须至少 1 个 `required == true` 提供方;L2/L3/L4 可为 0;L5 必须至少 1 个 `model_class == "premium"`(LLM-judge 维度需要)。
10. **`public_api.protocol == "mcp-tool"` 要求**:`module_id` 必须以 `mcp-` 开头,或在 `workflow_config/` 中声明 MCP-binding 块。

---

## §8 与 `.claude/rules.json` 的集成

manifest 是父仓 `.claude/rules.json`（novel-fusion 框架不内置此文件）的**只读消费者**,不写入。具体路径对照:

| manifest 字段 | rules.json 路径 | 当前示例值 |
|---|---|---|
| L1 预算门 | `cost.budget.per_task_usd_soft_cap` | `5.0` |
| L5 硬上限 | `cost.budget.per_task_usd_hard_cap` | `20.0` |
| 提供方优先级 | `cost.service_tier.default` | `"standard"` |
| 优先级倍率 | `cost.service_tier.priority_multiplier` | `1.5` |
| 模型白名单 | `harness.compatible_models` | `["MiniMax-M3", "MiniMax-M2.7", "MiniMax-M2.7-highspeed", "claude-opus-4-6", "gpt-4.1-mini"]` |
| 提供方白名单 | `graphify.allowed_backends` | `["ollama", "claude-cli"]` |
| canary 指标 | `l3_canary.metrics` | `["error_rate", "p95_latency"]` |
| L2 超期→pain 触发 | `pain.failure_rate_threshold` | `0.15` |
| graphify 超时 | `graphify.query_timeout_ms` | `30000` |
| (硬编码默认) | — | `quality_gates.min_pass_rate` 默认 0.75,不从 rules.json 读 |

**硬耦合规则**(沿用父仓 `RULE-FILE-CONVENTION.md §5.1`):任何 manifest 不得硬编码上述数值;运行时使用值必须来自 `configuration[]` 中声明的 `rules_path`;若 rules.json 缺该 key,使用 `default`;但 auditor 标记任何"声明 default 与 rules.json 当前值不一致"为 `manifest_rules_drift` violation。

> `RULE-FILE-CONVENTION.md` 来自父仓 skill-evolution-studio — novel-fusion 框架不内置此契约;需在 skill-evolution-studio 仓内参考。

---

## §9 与 FACTORY-CONVENTION.md 的对齐

- 路径: `packages/<layer>/<module_id>/fusion-manifest.json`(对应 `fused/<merged_skill>/<task_id>/` 布局)
- 字段命名: kebab-case 字段名(`module_id`、`public_api`)与 snake_case 字段值共存(沿用 JUDGE-RESULT.schema.md 风格)
- 必填 `audit.source_aggregate_hash` 对应 FACTORY-CONVENTION §4.2 的"溯源哈希"
- `risk.rollback.vector` 字符串格式复用 `JudgeResult.preflight_plan.rollback.vector` 的 `executor:snapshot:rollback_to:<task_id>` 模式

> `FACTORY-CONVENTION.md` / `JUDGE-RESULT.schema.md` 来自父仓 skill-evolution-studio — novel-fusion 框架不内置这些契约;需在 skill-evolution-studio 仓内参考。
