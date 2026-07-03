# World Info / Lorebook 模式设计说明

> 状态：Phase 1 W1 交付物 · 架构层面（不写代码）
> 起源：KoboldAI-Client World Info / Lorebook 机制
> 目的：在 fusion 源清单剔除 KoboldAI 之前，把它的"静态世界书触发注入"模式抽象并沉淀，供 Phase 2+ 在 novel-fusion L2 Memory 中按图复刻。

---

## §1 Purpose

V1.2 表决 Q6=partial 通过 Phase 1 W1 任务 A3：在正式从 fusion 源清单剔除 KoboldAI-Client 之前，先把它的 World Info / Lorebook 机制抽象为一份**架构级**设计说明。本说明只记录"模式是什么、由哪些组件组成、怎么注入上下文"，不涉及 Python 实现细节；目的是让 Phase 2+ 的实现者可以脱离 KoboldAI 源码，凭这份 1 页文档在 novel-fusion L2 Memory 内部完整复刻这套"按需触发的静态世界书"机制。

为什么是这一份而不是别的：novel-fusion L2 Memory 已有 **Foreshadow Ledger**（章级伏笔账本，按章节推进），但**还没有**"按 prompt 文本触发、按优先级注入上下文"的静态世界书层。World Info 模式恰好补这一空缺——它处理的是**静态世界设定**（"三千年前的六界大战"、"主角的禁忌之术"等），而不是章节钩子。两者正交，不可互相替代。

---

## §2 Pattern Overview

World Info / Lorebook 由 **4 个核心组件** 构成：

| 组件 | 职责 | 关键属性 |
|---|---|---|
| **Entry（条目）** | 世界书最小单元 | `entry_id` / `keys` / `content` / `priority` / `scope` / `enabled` |
| **Trigger（触发器）** | 在每次生成前扫描当前 prompt | 匹配 `keys`（regex 或字面量）→ 决定哪些 entry 命中 |
| **Injection（注入器）** | 把命中条目写回 LLM 上下文 | 按 `priority` 决定注入位置和 token 预算 |
| **Scope（作用域）** | 条目可见性边界 | `world` / `character` / `location` 三个命名空间 |

四条数据流向是单向的：
```
Lorebook 仓库 ──Entry──▶ Trigger 引擎
                        │
                        ▼ 命中结果
                  Injection 引擎 ──注入──▶ LLM 上下文窗口
                        │
                        ▼ 日志
                  Audit Trail（每章用到的条目 id 列表）
```

**Entry** 是静态数据；**Trigger** 是无状态的纯函数（输入 prompt + 全部 entry，输出命中集合）；**Injection** 是有状态的（要按 priority 排序、做 token 预算裁剪）；**Scope** 是过滤维度（先生成全集，再按当前章节的 world/character/location 上下文过滤出可见子集）。

---

## §3 Data Model

单个 lorebook entry 的 schema 草案（YAML 表示，落地时可转 JSON / SQLite / Markdown front-matter 任一）：

```yaml
# === 元数据 ===
entry_id: lore_ancient_pact        # 全局唯一 slug,kebab-case
created_at: 2026-07-01T10:00:00Z
updated_at: 2026-07-03T09:00:00Z
author: designer_a
version: 1

# === 触发键(keys) ===
keys:
  - "古老约定"               # 字面量,精确匹配
  - "上古契约"               # 多个 key 任一命中即触发
  - "Ancient Pact"           # 跨语言键,英中同条
key_match_mode: substring     # substring | regex | exact
case_sensitive: false

# === 注入内容(content) ===
content: |
  三千年前的六界大战后,诸族签订《古元契》,
  约定人间界修士不得越界干预神、魔、妖三界内政。
  违者将被剥离道果,永堕轮回。
content_token_estimate: 120    # 预估值,用于预算裁剪

# === 优先级 ===
priority: triggered            # constant | triggered | vectorized
                               # constant = 永远注入(常驻设定)
                               # triggered = 键命中后注入
                               # vectorized = 由 embedding 检索后注入

# === 作用域(scope) ===
scope: world                   # world | character | location
scope_target: null             # scope=character 时填角色 id;
                               # scope=location 时填地点 id

# === 控制位 ===
enabled: true
cooldown_chapters: 0           # N 章内不重复注入(可选,默认 0)
group: ancient_history         # 同 group 条目互斥(可选)
tags: [backstory, covenant, magic_system]
```

**关键不变量**：

1. `entry_id` 全局唯一；`keys` 至少 1 项；`content` 非空；`priority` 必属三选一；`scope` 必属三选一。
2. `key_match_mode` 默认 `substring`（KoboldAI 行为）；切到 `regex` 时需走白名单编译，避免 ReDoS。
3. `content_token_estimate` 是**预估**，实际注入前由 tokenizer 复核；超过自身预算的条目被丢弃并打 `over_budget` 警告。
4. `scope=character` / `scope=location` 时 `scope_target` 必填；`scope=world` 时 `scope_target` 必须为 `null`。

---

## §4 Injection Strategy

三种优先级对应不同的注入位置与 token 预算。novel-fusion 沿用 KoboldAI 的"早注入影响设定一致性、晚注入影响文本贴合度"经验值：

| Priority | 上下文位置 | 默认 token 预算 | 触发条件 | 数量上限 |
|---|---|---|---|---|
| **constant** | System Prompt 末尾（角色卡之后） | 500 | 永远注入（不受 prompt 影响） | 20 条 |
| **triggered** | User Prompt 之前（系统与用户之间） | 1 500 | keys 在当前 prompt 或最近 3 轮对话中命中 | 30 条 |
| **vectorized** | Retrieved Context 之后（如果有 RAG 段） | 1 000 | query 与 entry content 的 embedding cosine ≥ 阈值 | 10 条 |

**总预算** = constant + triggered + vectorized ≤ 3 000 tokens / 每章生成。超过则按"vectorized 优先裁剪 → triggered 次之 → constant 最后"顺序丢弃；裁掉的 entry 写入 audit trail 的 `dropped: [...]` 字段，**不静默丢失**。

**注入顺序**（在同一优先级内）：

1. `scope=world` 排在 `scope=character` 之前（同优先级内，世界观先于角色）。
2. 同 scope 内按 `updated_at` 降序（最近编辑的优先）。
3. 同时间戳下按 `entry_id` 字典序（确定性，便于复现）。

**审计字段**（每章生成完必须落盘到 Foreshadow Ledger 元数据，见 §5）：

```yaml
lorebook_injection_log:
  - entry_id: lore_ancient_pact
    priority: triggered
    triggered_by: ["古老约定"]
    tokens_used: 120
  - entry_id: lore_seven_realms
    priority: constant
    triggered_by: null
    tokens_used: 80
  - entry_id: lore_forbidden_art
    priority: vectorized
    triggered_by: null
    cosine_score: 0.83
    tokens_used: 200
dropped:
  - entry_id: lore_deep_history
    reason: over_budget
    priority: triggered
```

---

## §5 novel-fusion L2 Integration Plan

novel-fusion L2 Memory 当前有 **5 类存储**（见 [`novel-fusion-design.md` §L2 Memory / State](novel-fusion-design.md)）：

| L2 存储类型 | 角色 | 复用方式 |
|---|---|---|
| JSON State (`project/state.json`) | 全局可变状态 | 复用：每章 lorebook 命中日志写到这里 |
| SQLite Time-Series (`project/memory.db`) | 时间序列 | 复用：entry 的版本与更新时间序列化 |
| Markdown Projection (`设定/*.md`) | 人读投影 | **主要载体**：每条 entry 落一份 `.md`（front-matter 存元数据，正文存 `content`） |
| Vector Store (Qdrant / Chroma) | 语义检索 | **直接复用**：vectorized 优先级走这条路径的 cosine 检索 |
| Foreshadow Ledger (`state/foreshadow.json`) | 章节钩子 | **扩展 schema**：新增 `lorebook_injection_log` 字段（见 §4 末尾） |

**L1 Provider 接入点**：`cacheable_rules_segment`（已在 novel-fusion-design §L1 设计中定义为"每次 LLM 调用前注入的可缓存规则段"）天然就是 World Info 的注入目标。constant 与 triggered 两条路径都走它；vectorized 走 RAG 路径，不进 rules_segment（避免污染缓存 key）。

**单章生成流程**（4 步）：

1. **Load**：根据当前章节的 `world_id` / `character_ids` / `location_id` 过滤出可见 entry 集合（应用 scope 过滤）；在可见集合上跑 trigger 匹配（substring/regex）→ 收集 `triggered` 命中；在全集上跑 vector store cosine 检索 → 收集 `vectorized` 命中。
2. **Inject**：按 §4 表的预算与顺序把命中 entry 注入到 L1 Provider 的 `cacheable_rules_segment`（constant + triggered）和 retrieved context 段（vectorized）。
3. **Generate**：正常 LLM 生成；本章的 lorebook 注入对 LLM 完全透明。
4. **Log**：生成完成、`commit` 触发后，把 §4 末尾的 `lorebook_injection_log` + `dropped` 追加到本章 Foreshadow Ledger 条目的元数据；同步在 `设定/_audit/lorebook_usage/<chapter_id>.json` 留一份独立可查的审计文件。

**正交关系强调**：World Info 与 Foreshadow Ledger **不是替代关系**。Foreshadow Ledger 跟踪"章级 plot 钩子的状态机（planted→building→paid|dropped|overdue）"；World Info 跟踪"静态世界设定按需注入"。一条 entry 可以**同时**被 Foreshadow Ledger 引用（例如 `lore_ancient_pact` 在第 12 章被 paid，那么 Foreshadow Ledger 的 `paid_chapter=12` 字段可以挂一个 `world_info_ref: lore_ancient_pact` 反向指针，便于追源）。

---

## §6 Phase 1+ Implementation Hints

**建议文件位置**（Phase 2+）：

```
packages/memory/src/memory_pkg/
├── lorebook.py           # 核心:Entry / Trigger / Injection / Scope 四组件
├── lorebook_store.py     # 持久化:Markdown + Vector Store 适配
├── lorebook_trigger.py   # 触发器:substring/regex 匹配,无状态纯函数
└── lorebook_injector.py  # 注入器:token 预算裁剪 + 顺序 + audit
```

`lorebook.py` 对外暴露 3 个 API（不写实现，只列契约）：

| API | 输入 | 输出 | 性质 |
|---|---|---|---|
| `load_visible_entries(world_id, character_ids, location_id) -> list[Entry]` | 章节上下文 | 可见 entry 列表 | 纯函数,带缓存 |
| `match_triggers(entries, prompt, recent_turns) -> TriggerResult` | 可见 entry + prompt + 最近 3 轮 | 命中分组(constant / triggered / vectorized) | 纯函数 |
| `inject_into_context(result, *, token_budgets) -> InjectionPlan` | TriggerResult + 预算配置 | 含顺序、token 数、dropped 列表的最终方案 | 纯函数 |

**Fusion Manifest 入口**（`fusion-manifest.schema.md`）：新增一个 L2 子模块 `lorebook-ledger`，与现有的 `foreshadow-ledger` 平级。建议字段草案：

```yaml
- module_id: lorebook-ledger
  layer: L2
  depends_on:
    - foreshadow-ledger        # 复用元数据扩展
    - vector-store             # 复用 cosine 检索
    - llm-adapter              # 注入依赖 L1 Provider
  contracts:
    entry_schema: shared/schemas/lorebook_entry.schema.json
    injection_log_schema: shared/schemas/lorebook_injection_log.schema.json
  config:
    token_budgets: { constant: 500, triggered: 1500, vectorized: 1000 }
    cosine_threshold: 0.75
    max_constant: 20
    max_triggered: 30
    max_vectorized: 10
```

**Phase 1 验收红线**（设计稿被 partial 通过的隐含条件）：

- [ ] 4 组件职责正交（Entry 数据 / Trigger 纯函数 / Injection 有状态 / Scope 过滤维度）
- [ ] 3 优先级有明确 token 预算与注入位置
- [ ] 与 Foreshadow Ledger 关系明确（正交、可互引、不可互相替代）
- [ ] audit trail 完整（每章的 used + dropped 都落盘）

---

## §7 References

1. **KoboldAI-Client World Info 官方文档**：<https://github.com/KoboldAI/KoboldAI-Client/blob/main/WorldInfo.md>（社区维护版，权威定义在源码 `modules/WorldInfo.py`）
2. **KoboldAI-Client World Info 源码**：<https://github.com/KoboldAI/KoboldAI-Client/blob/main/modules/WorldInfo.py>（`processToken` / `findEntry` / `insertTokens` 三段是注入核心）
3. **novel-fusion L2 Memory 设计**：[`docs/novel-fusion-design.md` §L2 Memory / State](../novel-fusion-design.md)（五类存储的权威定义）
4. **novel-fusion L1 Provider 设计**：[`docs/novel-fusion-design.md` §L1 Provider](#)（`cacheable_rules_segment` 字段定义）
5. **Fusion Manifest Schema**：[`docs/fusion-manifest.schema.md`](../fusion-manifest.schema.md)（L2 子模块注册契约）
6. **show-me-the-story Foreshadow 逾期告警**（间接参考）：novel-fusion 沿用的"逾期判定"模式可借鉴到 World Info 的 `cooldown_chapters` 字段
7. **V1.2 表决 Q6=partial 纪要**：[`docs/voting-call.md`](../voting-call.md)（本设计稿的来源决议）

---

> 维护提示：本文档是**架构级**契约，落地前应冻结 §3 Data Model 与 §4 Injection Strategy 两个表；§6 的实现位置与 API 名字在 Phase 2 重构时允许微调，但四组件职责、三优先级预算、与 Foreshadow Ledger 的正交关系**不允许改动**——一旦改就要重走 V1.x 表决。
