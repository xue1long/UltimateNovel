# ADR-0002: novel-fusion V1.3 Phase 1 实施设计 — L1 Provider + L2 Memory + L3 Workflow

> **状态**: 提案（待 V1.2 决策圈通过 ADR-0001 + 本 ADR；本 ADR 已在 novel-fusion/docs/adr/0002- 归档为 V1.2 之前的预备稿；父仓对应编号 ADR-021）
> **日期**: 2026-07-03
> **作者**: skill-evolution-fusion（受 orchestrator 调度）
> **前置**: `0001-novel-fusion-architecture.md`（novel-fusion 架构）+ Phase 0 决策包（父仓原归档位置已被本框架仓 `docs/` 取代）
> **影响范围**:
> - 新增代码: `packages/llm-adapter/`, `packages/memory/`, `packages/workflow-engine/`（3 个包）
> - 新增 checker: `scripts/check_fusion_manifest.py`（父仓脚本,novel-fusion 框架不内置）
> - 新增 skill: `.claude/agents/skill-evolution-novel-fusion.md`（暂用 skillsmith 起草;父仓路径）
> - 新增 rules.json 段: `evolution_factory.novel_fusion`（已在 Phase 0 patch 包就绪;详见 `../rules-json-patch/README.md`）
> - 不动 baseline + shared/ 7 契约
> **升级类型**: MINOR（业务层新增，不动 shared/ 7 契约）
> **预估工期**: 4 周（V1.3 sprint）
> **依赖**: V1.2 决策圈通过 ADR-0001 + Q3/Q4 决策（父仓 rules.json patch 已附，实测通过）

> **注**: 本 ADR 已从父仓 `docs/architecture/adr/021-novel-fusion-phase1-implementation.md` 归档到 novel-fusion 框架仓的 `docs/adr/0002-novel-fusion-phase1-implementation.md`。所有相对路径已重写。父仓相关引用以 `../../<path>` 形式保留为外部依赖指针；novel-fusion 框架不内置这些父仓 ADR/契约。

---

## 背景

ADR-0001 把 novel-fusion 定义为"8 层栈 + 4 适配面"的统一架构。Phase 0 已交付 6 件核心设计工件（LICENSE 核实 / Manifest Schema / AI-tic 规则表 / 时序图 / 主设计 / 本 ADR 的前置）。V1.3 Phase 1 的目标是把 L1/L2/L3 这 3 个**最底层、最互相依赖、最不依赖 UI**的层先做出来——这是后续 4 个层（L4-L8）的地基。

为什么从 L1/L2/L3 开始：

| 层 | 理由 |
|---|---|
| L1 Provider | 没有 L1，L2-L8 全部无法调 LLM；4 适配面的所有形态都需要它 |
| L2 Memory | 状态机/伏笔/Canon 都依赖 5 类存储的原子写语义；show-me-the-story 已证 |
| L3 Workflow | 11-state machine + commit/redo 是 L4 agent pipeline 的执行骨架 |
| L4-L8 | 依赖 L1+L2+L3，且需要 UI/出版等长链路，留到 Phase 2-5 |

---

## 决策

### 1. 三包独立仓 + 共享契约

```
packages/
├── llm-adapter/         # L1 · 统一 LLM 提供方抽象
├── memory/              # L2 · 5 类存储原子写
└── workflow-engine/     # L3 · 状态机 + commit/redo
```

每个包独立 `pyproject.toml`（Python 3.11+），互不依赖（仅共享 `../fusion-manifest.schema.md` 契约），可独立 `pip install -e`。

### 2. L1 Provider Adapter 详细设计

**包结构**:
```
packages/llm-adapter/
├── pyproject.toml
├── README.md
├── fusion-manifest.json        # 沿用 Phase 0 manifest schema v1.0.0
├── src/
│   └── llm_adapter/
│       ├── __init__.py
│       ├── core.py             # ProviderAdapter Protocol + dispatcher
│       ├── providers/
│       │   ├── __init__.py
│       │   ├── anthropic.py    # Claude claude-opus-4-6 / sonnet / haiku
│       │   ├── openai_compat.py # o3 / gpt-5.x / DeepSeek / Qwen / 任何 /v1/chat/completions
│       │   ├── ollama.py       # 本地 llama3 / qwen2 等
│       │   ├── minimax.py      # MiniMax-M3 / M2.7（默认主模型）
│       │   └── stub.py         # 离线测试用，记录并回放
│       ├── cache.py            # rules 段 prompt cache（byte-identical segment）
│       ├── fallback.py         # 3 段 fallback chain（沿用 Phase 0 D2）
│       └── cost.py             # USD 成本估算
└── tests/
    ├── conftest.py
    ├── test_provider_dispatch.py
    ├── test_fallback_chain.py
    ├── test_cache.py
    └── test_cost_estimation.py
```

**核心接口**（`core.py`）:
```python
class ModelClass(str, Enum):
    CHEAP = "cheap"
    STANDARD = "standard"
    PREMIUM = "premium"

class ChatRequest(BaseModel):
    messages: list[dict]
    model_class: ModelClass
    max_tokens: int | None = None
    stream: bool = False
    cacheable_rules_segment: str | None = None  # 触发 ephemeral cache

class ChatResponse(BaseModel):
    text: str
    tokens_in: int
    tokens_out: int
    latency_ms: int
    model_used: str
    model_class: ModelClass
    cost_usd: float
    cache_hit: bool = False

class ChatError(BaseModel):
    code: Literal["provider_unreachable", "rate_limited",
                   "context_overflow", "auth_failed", "budget_exceeded"]
    message: str
    provider: str
    retry_after_ms: int | None = None

class ProviderAdapter(Protocol):
    async def chat(self, req: ChatRequest) -> ChatResponse | ChatError: ...
    def supports(self, model_id: str) -> bool: ...
    def estimate_cost(self, model_class: ModelClass, n_tokens: int) -> float: ...
```

**provider 解析优先级**（从父仓 `rules.json → harness.compatible_models`）:
1. `minimax` / `minimax_chat`（默认 MiniMax-M3 + minimax_chat 备选）
2. `azure_openai`（o3 / gpt-5.x 等 OpenAI 协议）
3. `claude` / `claude_chat`（Claude 系列）
4. `qwen` / `qwen_chat`（Qwen / DeepSeek 等 OpenAI-compat）
5. `ollama`（本地，仅 cheap 档）
6. `stub`（测试回放）

**fallback chain**（沿用 Phase 0 D2）:
- 同 provider exp backoff → 同 model_class 备选 provider → 降档（premium → standard → cheap）→ 失败上报 L3 标记 degraded

**rules.json 注入点**（待 Phase 0 patch 通过后）:
- `cost.budget.per_task_usd_soft_cap`（5.0）
- `cost.budget.per_task_usd_hard_cap`（20.0）
- `cost.service_tier.default`（"standard"）
- `cost.service_tier.priority_multiplier`（1.5）
- `harness.compatible_models`
- `graphify.allowed_backends`

> 上述 rules.json 路径全部位于父仓 `.claude/rules.json` — novel-fusion 框架不内置此文件;Phase 1 实施时由 executor 校验父仓 rules.json 已含 `evolution_factory.novel_fusion` 段。

### 3. L2 Memory / State 详细设计

**包结构**:
```
packages/memory/
├── pyproject.toml
├── README.md
├── fusion-manifest.json
├── src/
│   └── memory/
│       ├── __init__.py
│       ├── state.py            # JSON State 读写 + 原子写
│       ├── sqlite_ts.py        # SQLite 时序存储
│       ├── canon.py            # Markdown Canon 投影
│       ├── vector.py           # Qdrant / Chroma 抽象
│       ├── foreshadow.py       # Foreshadow Ledger（生命周期 + 超期告警）
│       ├── atomic_write.py     # 5 类不对称原子写扇出（D3 实现）
│       └── layout.py           # 项目目录布局约定
└── tests/
    ├── conftest.py
    ├── test_atomic_write.py           # 不对称边界：1/2/5 hard, 3/4 soft
    ├── test_foreshadow_lifecycle.py   # planted → building → paid|dropped|overdue
    ├── test_state_recovery.py         # .bak 回滚 + parse 失败恢复
    └── fixtures/
        └── novel-fusion-project/
            ├── state.json
            ├── memory.db
            ├── 设定/world.md
            ├── 大纲/outline.md
            ├── 正文/chapters/ch_001.md
            ├── 对标/benchmarks/
            └── 追踪/threads.json
```

**项目目录布局**（`layout.py`）:
```
<project_root>/
├── state.json                # 1. JSON State (每 commit)
├── memory.db                 # 2. SQLite TS (每章)
├── 设定/                     # 3. Markdown Canon
│   ├── world.md
│   ├── characters.md
│   └── voice.md
├── 大纲/
│   ├── outline.md
│   └── pacing.json
├── 正文/
│   └── chapters/
│       ├── ch_NNN.md         # current
│       └── ch_NNN.versions/  # L5 自动归档修订前
├── 对标/
│   └── benchmarks/
└── 追踪/
    ├── threads.json          # 5. Foreshadow Ledger
    └── canon.md
# 4. Vector Store 单独 ~/.novel-fusion/vectors/<project_id>/
```

**5 类原子写扇出**（沿用 Phase 0 D3）:
```python
async def commit_chapter(
    project_root: Path,
    chapter_id: str,
    chapter_md: str,
    bible_snapshot: dict,
    active_foreshadows: list[Thread],
) -> CommitResult:
    """5 路并行写,不对称原子性:
    - 必填: state.json (1) / memory.db (2) / threads.json (5)
    - 软填: 设定/* + 大纲/* + 正文/* (3) / vector store (4)
    必填任一失败 → 回滚 + 重试 3 次
    软填失败 → commit-with-warning + 异步重试
    """
```

**Foreshadow Ledger 生命周期**（沿用 show-me-the-story + novelforge-agent）:
```
planted → building → paid
                    → dropped
                    → overdue (发射到 monitor.pain.failure_rate_threshold)
```

**rules.json 注入点**:
- `pain.failure_rate_threshold`（0.15）— 30 章窗口超期伏笔占比阈值
- `graphify.query_timeout_ms`（30000）— list-active 调用超时

> 上述 rules.json 路径全部位于父仓 `.claude/rules.json` — novel-fusion 框架不内置此文件。

### 4. L3 Workflow Engine 详细设计

**包结构**:
```
packages/workflow-engine/
├── pyproject.toml
├── README.md
├── fusion-manifest.json
├── src/
│   └── workflow_engine/
│       ├── __init__.py
│       ├── state_machine.py    # 11-state 适配（沿用父仓 ADR-003）
│       ├── commit.py           # CHAPTER_COMMIT 协议（沿用 webnovel-writer）
│       ├── persist.py          # LOAD → VERIFY → PERSIST 强制门（沿用 xt）
│       ├── dsl.py              # Python-ish DSL（沿用 NovelForge，Phase 4 完整实现）
│       ├── retry.py            # 3-round revise 硬上限
│       └── orchestrator.py     # L4 agent pool 调度接口（Phase 2 实施）
└── tests/
    ├── conftest.py
    ├── test_state_machine_legality.py  # 沿用父仓 scripts/check_state_machine_legality.py
    ├── test_commit_protocol.py
    ├── test_persist_gate.py            # 验证 fake PERSIST 被拦截
    └── test_retry_cap.py
```

> `check_state_machine_legality.py` 来自父仓 skill-evolution-studio — novel-fusion 框架不内置此检查器;需在父仓内运行 `cd skill-evolution-studio && PYTHONIOENCODING=utf-8 python scripts/check_state_machine_legality.py`。

**11-state machine 复用**（沿用父仓 ADR-003 + `scripts/state_machine.py`）:
```
init → setting → outline → chapter_plan → draft →
self_review → critic_review → revise → commit → memory_sync → finalize
```
novel-fusion 不新增状态；通过 `transition_fn` 注册额外的章节后钩子（如 `commit` → `memory_sync` 后插入 `canon_refresh`）。

> 11-state machine 实现位于父仓 skill-evolution-studio — novel-fusion 框架不内置;复用时需 import 父仓 `scripts/state_machine.py`。

**CHAPTER_COMMIT 协议**（沿用 webnovel-writer）:
```json
{
  "commit_id": "chapter-005-20260703T043500Z",
  "task_id": "evolve-20260703-xxxxxx",
  "chapter_id": "ch_005",
  "pre_state": "draft",
  "post_state": "commit",
  "delta": {
    "new_files": ["正文/chapters/ch_005.md"],
    "modified_files": ["state.json", "追踪/threads.json"],
    "foreshadow_transitions": [
      {"thread_id": "t_042", "from": "building", "to": "paid"},
      {"thread_id": "t_017", "from": "planted", "to": "building"}
    ]
  },
  "load_verify_persist": {
    "loaded": ["bible", "active_foreshadows", "outline", "voice"],
    "verified": ["bible_consistency", "foreshadow_consistency", "voice_match"],
    "persisted_to": ["state.json", "memory.db", "threads.json"]
  }
}
```

**LOAD → VERIFY → PERSIST 强制门**（沿用 xt-webnovel-writing）:
```python
def commit_chapter(commit: Commit) -> CommitResult:
    # LOAD（必填，缺一即拒）
    loaded = load(commit.required_segments)
    if not loaded.all_present():
        return CommitResult.fake_persist_blocked(missing=loaded.missing)
    # VERIFY（一致性校验，必须全过）
    verified = verify(loaded)
    if not verified.all_pass():
        return CommitResult.verify_failed(violations=verified.violations)
    # PERSIST（5 类原子写,委托 L2 memory）
    persist_result = memory.atomic_write.commit_chapter(...)
    return CommitResult.ok(persist_result)
```

**3-round revise 硬上限**:
```python
async def run_revision_loop(draft: Chapter, gate: QualityGate) -> RevisionResult:
    for round in range(1, MAX_REVISE_ROUNDS + 1):  # MAX = 3
        revised = await gate.revise(draft, round)
        verdict = await gate.review(revised)
        if verdict == "clean":
            return RevisionResult.ok(revised, round)
    return RevisionResult.exhausted(draft, MAX_REVISE_ROUNDS)
```

### 5. 新增 checker: `scripts/check_fusion_manifest.py`

沿用父仓 `scripts/check_fusion_metadata.py` 的风格，校验每个 `packages/<layer>/<module>/fusion-manifest.json`：

```python
# 10 条 checked_rules（沿用 Phase 0 ../fusion-manifest.schema.md §7）

CHECKED_RULES = [
    "schema_valid",                      # 1. JSON Schema 合法
    "layer_qg_coupling",                 # 2. layer ↔ quality_gates 耦合
    "license_compatible",                # 3. AGPL/GPL/BSL 项目零 snippet/full-file
    "deps_version_resolved",             # 4. 依赖模块 min_version 满足
    "qg_weights_sum_to_one",             # 5. quality_gates 权重和 ≈ 1.0
    "source_aggregate_hash_matches",     # 6. SHA256 重算匹配
    "rollback_vector_format",            # 7. 回滚指令形态合法
    "rules_path_resolvable",             # 8. configuration[].rules_path 在父仓 rules.json 中真实存在
    "fixtures_aligned_with_runner",      # 9. fixtures 已被父仓 check_all.py 自动注入
    "audit_metadata_complete",           # 10. fused_at/last_verified_at 完整
]
```

> `check_fusion_manifest.py` / `check_fusion_metadata.py` / `check_all.py` 全部来自父仓 skill-evolution-studio — novel-fusion 框架不内置这些 checker;需在父仓内运行。

每条规则独立函数，返回 `CheckResult(level=L1|L2|L3|L4, message=...)`，集成进父仓 `scripts/check_all.py` 的 CHECKER_MODULES。

### 6. 与 V1.1.x contract 的兼容

| 约束 | 来源 | novel-fusion Phase 1 处置 |
|---|---|---|
| 三权分立 | 父仓 ADR-001 | novel-fusion planner 起草 ChangePlan；签发仍归 judge |
| 单规则源 | 父仓 ADR-002 | L1/L2/L3 全部 `configuration[]` 路径，无硬编码 |
| 11-state machine | 父仓 ADR-003 | L3 复用，无新增状态 |
| Proactivity DO/SUGGEST/ASK | 父仓 ADR-004 | novel-fusion planner=SUGGEST；executor=DO（写 packages/） |
| Graphify advisory only | 父仓 ADR-005 | novel-fusion 不直接调 graphify；可选用于 RAG |
| L3 shadow mode | 父仓 ADR-006 | Phase 1 不触发；Phase 4 评估 |
| Force trigger scope | 父仓 ADR-007 | novel-fusion 走 orchestrator 调度；不强制 |
| Static MD L3 admission | 父仓 ADR-008 | 不适用（novel-fusion 是代码不是 MD） |
| Factory mounting | 父仓 ADR-009 | novel-fusion 走 fusion_license_policy + novel_fusion 两段 |
| Factory 6 module reuse | 父仓 ADR-010 | 复用 bus.py + state_machine.py + factory_paths.py |
| Skill repo 3-tier | 父仓 ADR-011 | fused/novel-fusion/phase-N/ 层级 |
| Knowledge base | 父仓 ADR-012 | Phase 5 才用；Phase 1 不接 |
| Evolution log dual-track | 父仓 ADR-013 | 复用 audit_record |
| Pain grade | 父仓 ADR-014 | L2 foreshadow overdue → pain_grade=A 升级 |
| Judge planner | 父仓 ADR-015 | novel-fusion 不跳过 judge；仍需 acceptance_verify |
| Auto archive credit decay | 父仓 ADR-016 | 不适用（novel-fusion 是 sibling） |
| V1.1.1 close-gap | 父仓 ADR-017 | novel-fusion planner 沿用 operator 模式 |
| SkillOpt trainer | 父仓 ADR-018 | novel-fusion 不训练 baseline；Phase 5 后可选 |
| SkillOpt 13 条 | 父仓 ADR-019 | 不适用；走 check_fusion_manifest 10 条 |

### 7. V1.3 sprint 排期（4 周）

| 周 | 主要任务 | 验收 |
|---|---|---|
| W1 | L1 llm-adapter 骨架 + provider 协议 + tests + manifest | `python -m pytest packages/llm-adapter/tests/` 100% |
| W2 | L2 memory 5 类存储 + atomic_write + foreshadow + fixtures | atomic_write 边界测试通过 |
| W3 | L3 workflow-engine 状态机适配 + commit/redo + persist 强制门 | fake_persist 被拦截测试通过 |
| W4 | check_fusion_manifest.py 10 条 + check_all.py 集成 + 文档 | `python scripts/check_all.py --root .` → 21/21 PASS |

每周三 standup 同步进度；周五 release candidate 跑全套 check_all.py。

### 8. 验收门（13 条 checked_rules）

每条规则独立函数，集成进 `judge §8 acceptance_verify`：

| # | 规则 ID | 含义 | 校验来源 | reject 严重度 |
|---|---|---|---|---|
| 1 | `all_3_packages_present` | `packages/{llm-adapter,memory,workflow-engine}/` 全部存在 | `pathlib.Path.exists()` | L4 |
| 2 | `manifest_files_valid_json` | 每个包的 `fusion-manifest.json` 合法 JSON | `json.loads` | L4 |
| 3 | `schema_version_1_0_0` | 每个 manifest 的 `schema_version == "1.0.0"` | 字段比较 | L4 |
| 4 | `license_compatible` | 所有 lineage[].license.compatible == true 或 reuse ∈ {none, idea-only} | 字段遍历 | L4 |
| 5 | `rules_paths_resolvable` | 每个 configuration[].rules_path 在父仓 rules.json 中真实存在 | `json.loads(rules.json)` + 路径解析 | L4 |
| 6 | `unit_tests_pass` | `python -m pytest packages/<layer>/tests/` 100% | `pytest --co` + `--tb=short` | L2 |
| 7 | `check_fusion_manifest_pass` | 父仓 `python scripts/check_fusion_manifest.py` 10/10 PASS | 子 checker 调用 | L4 |
| 8 | `check_all_passes` | 父仓 `python scripts/check_all.py --root .` 21/21 PASS | 整体回归 | L4 |
| 9 | `core_body_unchanged` | 父仓 `core_body` byte-level 差异 == 0 | 写后 diff | L4 |
| 10 | `no_hardcoded_thresholds` | 全部数值来自父仓 rules.json，无 Python 硬编码 | grep `0\.[0-9]+` in src/ | L2 |
| 11 | `public_api_protocols_documented` | 每个 module 的 public_api.input/output_schema 完整 | manifest 字段校验 | L2 |
| 12 | `foreshadow_lifecycle_correct` | 30 章 fixture 跑通 planted→building→paid→overdue 路径 | `pytest test_foreshadow_lifecycle.py` | L2 |
| 13 | `commit_persist_gate_blocks_fake` | fake_persist 必被拦截 | `pytest test_persist_gate.py` | L2 |

### 9. 与 Phase 0 工件的对应

| Phase 0 工件 | Phase 1 引用 |
|---|---|
| `../novel-fusion-design.md` §2.1 | 8 层栈 L1/L2/L3 本 ADR 落地 |
| `../license-audit.md` §3 | L1 manifest lineage 的 license 字段 |
| `../fusion-manifest.schema.md` §4 + §6 | L1 (`llm-adapter`) + L2 (`foreshadow-ledger`) manifest 实例参考;**L3 (`workflow-engine`) 实例将在 Phase 1 实施中补充**,与本 ADR §2-§4 包结构一一对应 |
| `../ai-tic-unified-rule-table.md` §0 | Phase 1 不直接使用；Phase 2 L5 接入 |
| `../diagrams/sequence-diagrams.md` D1/D3 | L3 workflow-engine + L2 memory 实施蓝图 |
| `../rules-json-patch/evolution_factory.additions.json` | 父仓 rules.json 注入点（待 V1.2 批准后 apply） |
| 父仓原版 task.json | 已包含 `decision_package` + `rules_json_patch_dir` 字段 |

### 10. V1.2 决策圈前置依赖

1. ADR-0001 通过（novel-fusion 框架仓;父仓原编号 ADR-020）
2. Q3 决策（`fusion_license_policy` patch 落地）— 详见 `../rules-json-patch/README.md`
3. Q4 决策（`novel_fusion.ai_tic_caps` patch 落地）— 详见 `../rules-json-patch/README.md`
4. Q11 决策（novel-fusion 注册为 sibling skill）
5. 投入 1 lead + 2 IC × 4 周（V1.3 sprint）

### 11. Phase 1-5 路线图（UltimateNovel 吸收版）

经 `docs/competitive-analysis.md` 与 UltimateNovel 方案对照分析，novel-fusion 5 阶段路线图增补以下吸收点：

| 吸收点 | 来源项目 | 落地 Layer | Phase | 估算工时 |
|---|---|---|---|---|
| neuro-book（L6 markdown-only backend）| neuro-book 社区项目 | L6 Editor | Phase 1 完成后（占 Phase 2 头 1 周） | 1 周 |
| theme_agent（网文爆款拆解 agent）| oh-story-claudecode | L4 Agent pool | Phase 2（与 10-agent 同批） | 2 周 |
| 静态资产 + 世界线分支（多书复用 / 版本快照 / 分支）| InkOS + NovelForge | L2 Memory | Phase 3（与 5 类存储扩展同步） | 3 周 |
| obsidian-bridge（外部 vault 双向同步）| NovelForge + InkOS | L7 Skill pack | Phase 4（与 Skill-MCP 交付同步） | 2 周 |
| scheduler.py（cron 自动日更连载）| Long-Novel-GPT + NovelWriter | L8 Publishing | Phase 5（出版流水线同步） | 1 周 |

吸收总增工时：~9 周（散布于 5 阶段）；总 Phase 1-5 工期从 22 周延至约 31 周。

每项吸收点的详细论证见 `docs/competitive-analysis.md`。

---

## 风险

| # | 风险 | 概率 | 影响 | 对策 |
|---|---|---|---|---|
| R1 | V1.2 决策圈否决 Phase 1 | 中 | 高 | Phase 0 工件全归档；保留设计文档不删 |
| R2 | MiniMax-M3 协议变更导致 L1 需重写 | 低 | 中 | stub provider + 自动化 contract test；变更可隔离 |
| R3 | L2 SQLite + JSON + Vector 三类存储原子写边界缺陷 | 中 | 高 | 边界 fixture 必覆盖（R5/R8/R18）；commit 前 1k 章 dry-run |
| R4 | L3 LOAD/VERIFY/PERSIST 强制门被绕过 | 低 | 高 | pre-commit hook + audit；fake_persist 必被测拦截 |
| R5 | 4 周工期不足 | 中 | 中 | W1/W2 完成 L1+L2 → 决定 W3/W4 是否拆 2 sprint |
| R6 | check_fusion_manifest 10 条有歧义 | 中 | 中 | V1.2 决策圈评审时附 10 条详细规则说明 |
| R7 | 与父仓 state_machine.py 集成冲突 | 低 | 高 | W3 早期做 compat test；不破 11-state 契约 |

---

## 引用

- 前置 ADR：`./0001-novel-fusion-architecture.md`（novel-fusion 框架仓;父仓原编号 ADR-020）
- Phase 0 决策包：父仓 `decision-package.md`（novel-fusion 框架不内置决策包;父仓原归档位置已被本框架仓 `docs/` 取代）
- Phase 0 主设计：`../novel-fusion-design.md`
- Phase 0 LICENSE 核实：`../license-audit.md`
- Phase 0 Manifest Schema：`../fusion-manifest.schema.md`
- Phase 0 AI-tic 规则表：`../ai-tic-unified-rule-table.md`
- Phase 0 时序图：`../diagrams/sequence-diagrams.md`
- Phase 0 rules.json patch：`../rules-json-patch/README.md`
- 父仓 shared/ 契约：
  - `../../docs/FACTORY-CONVENTION.md`  [外部依赖: skill-evolution-studio 仓库的 FACTORY-CONVENTION — novel-fusion 框架不内置此契约;需在父仓内阅读]
  - `../../shared/MESSAGE-BUS.md`  [外部依赖: skill-evolution-studio 仓库的消息总线契约 — novel-fusion 框架不内置此契约;需在父仓内阅读（参见父仓 ADR-013）]
  - `../../shared/STATE-MACHINE.md`  [dropped: 父仓原 state-machine 文档与 novel-fusion 框架无直接对应;沿用 `./0001-novel-fusion-architecture.md` §2 与 `../novel-fusion-design.md` §L3 描述]
- 父仓既有 ADR-003（11-state machine）/ ADR-009（factory mounting）/ ADR-011（skill repo 3-tier）— 全部位于父仓 `docs/architecture/adr/`,novel-fusion 框架不内置;需在父仓内查阅

---

> **作者注**: 本 ADR 是 novel-fusion Phase 1 的实施设计；通过后由 orchestrator 调度 skill-evolution-executor 实施；预计 V1.3 sprint 结束产出可被 Phase 2 (L4+L5) 引用的 3 包 + 1 checker。所有阈值从父仓 `.claude/rules.json` 注入，无硬编码。
