# Novel-Fusion · 时序图与数据流图 v1

> **作者**: skill-evolution-fusion
> **日期**: 2026-07-03
> **关联**: `../../novel-fusion-design.md` §2.1(8 层栈)
> **渲染**: 所有 Mermaid 块在 GitHub / Obsidian / VS Code Markdown Preview 中均可渲染
> **数据基础**: InkOS 10-agent 拓扑(Radar→Planner→Composer→Architect→Writer→Observer→Reflector→Normalizer→Auditor→Reviser)/ novelforge-agent 8-dim 门 + `modelHint: cheap/standard/premium` / show-me-the-story 5 类存储 + 伏笔账本 / autonovel 机械正则 + LLM-judge 双免疫 + Opus 双人格
> **所有阈值从 `.claude/rules.json → novel_fusion.*` 运行时读取**（父仓规则文件）

> **注**: 本文档已从父仓 skill-evolution-studio 归档到 novel-fusion 框架仓的 `docs/diagrams/sequence-diagrams.md`。所有相对路径已重写。

---

## 图例约定

| 元素 | 表示 | 颜色/形态 |
|---|---|---|
| L1-L8 层 | `participant Lx` 或 `subgraph` | rect rgb |
| L4 10 角色 | Radar/Planner/Composer/Architect/Writer/Observer/Reflector/Normalizer/Auditor/Reviser | — |
| L4 融合新增 3 角色 | SlopJudge / CanonGuard / ParallelProseCritic | — |
| 5 类记忆存储 | state.json / memory.db / Canon md / vector / foreshadow.json | 5 种颜色 |
| atomicity | 必填/软填 | 边框/虚线 |
| 模型档位 | cheap / standard / premium | 三色标注 |
| 严重度 | HARD / SOFT / INFO | 颜色编码 |

---

## D1 · Happy path — 章节生成端到端

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant L6 as L6 编辑器 (Tiptap)
    participant L3 as L3 工作流引擎
    participant L1 as L1 Provider Adapter
    participant L4a as L4 Agent Pool
    participant L5 as L5 质量门
    participant L2 as L2 记忆/状态
    participant L7 as L7 Skill/Plugin
    participant L8 as L8 出版流水线

    User->>L6: 点击"写第 5 章"
    L6->>L3: 请求 chapter-5 生成
    L3->>L3: state = draft (11-state machine)
    L3->>L2: 检索 bible / style / threads / BM25
    L2-->>L3: 打包上下文(rules 段已缓存)

    rect rgb(245,245,255)
    Note over L4a: Phase A — 规划 (premium)
    L3->>L1: chat(modelHint=premium)
    L1->>L4a: 调度 Radar → Planner → Composer → Architect
    L4a-->>L1: 节拍表 + 场景计划
    end

    rect rgb(245,255,245)
    Note over L4a: Phase B — 起草 (premium)
    L3->>L1: chat(modelHint=premium)
    L1->>L4a: 调度 Writer → Observer
    L4a-->>L1: chapter-5.md(原稿 ~3000 字)
    end

    rect rgb(255,250,235)
    Note over L4a: Phase C — 反思 (standard)
    L3->>L1: chat(modelHint=standard)
    L1->>L4a: 调度 Reflector → Normalizer → Auditor
    L4a-->>L1: 评审 / 问题清单
    end

    L3->>L5: gate.chapter_review(8-dim)

    alt 一轮通过 (round 1)
        L5-->>L3: clean
    else 二轮 (round 2)
        L3->>L1: chat(modelHint=premium)
        L1->>L4a: Reviser round=2
        L4a-->>L5: revise-2
        L5-->>L3: clean
    else 三轮 (round 3, 硬上限)
        L3->>L1: chat(modelHint=premium)
        L1->>L4a: Reviser round=3
        L4a-->>L5: revise-3
        L5-->>L3: clean 或 escalate
    end

    L3->>L2: COMMIT (5 类原子扇出,见 D3)
    Note over L2: 5 路并行写: state.json + memory.db + Canon md + vector + foreshadow.json
    L2-->>L3: commit ok

    L3->>L7: skill.invoke("memory_card", ctx)
    L7-->>L2: 追加 chapter-005.json 记忆卡

    L3->>L8: stage for publish(可延迟)
    L3-->>L6: chapter-5 approved + 线索列表
    L6-->>User: 渲染章节 + 修订日志
```

**叙事**: 用户在 L6 的点击进入 11 状态机的 `draft`;L3 从 L2 打包 bible/style/活动线索/BM25 片段,然后三阶段驱动 L4 的 10-agent:Radar→Planner→Composer→Architect(规划)/ Writer→Observer(起草)/ Reflector→Normalizer→Auditor(反思)。L1 按 `modelHint` 路由每次调用(创造用 premium,评审用 standard,提取用 cheap)。L5 跑 8-dim 门;图示展示最坏情况下 3 轮 revise 循环 + 硬上限,之后要么接受要么升级。仅当 clean 时,L3 才触发 L2 的原子 COMMIT 扇出(5 路并行)并把章节交给 L7/L8。

---

## D2 · L1 Provider Adapter 路由

```mermaid
flowchart TD
    A[caller.step] --> B{step 类型}
    B -->|创造类 prose<br/>章节 / 修订 / bible / 架构| C[modelHint = premium]
    B -->|分析类<br/>评审 / 风格 / 修订 / 跨检查| D[modelHint = standard]
    B -->|提取 / 琐碎<br/>memory_card / complete| E[modelHint = cheap]

    C --> F{provider bank 解析}
    D --> F
    E --> F

    F -->|Anthropic| G[claude-opus-4-6]
    F -->|Anthropic alt| H[claude-sonnet-4-6]
    F -->|Anthropic alt| I[claude-haiku-4-5]
    F -->|OpenAI-compat| J[o3 / gpt-5.x]
    F -->|Local| K[Ollama / LM Studio]

    G --> L{可缓存 rules 段?}
    H --> L
    I --> L
    J --> L
    K --> L

    L -->|是, ~5K tokens| M[cache_control=ephemeral]
    L -->|否| N[普通调用]
    M --> O[call]
    N --> O

    O --> P{响应 OK?}
    P -->|200, 在预算内| Q[返回 ChatResponse]
    P -->|429 / 5xx| R[fallback 链]
    R --> R1[重试 1: 同 provider, 指数退避]
    R1 -->|失败| R2[重试 2: 同 model_class, 备选 provider]
    R2 -->|失败| R3[重试 3: 降级 model_class<br/>cheap > standard > premium]
    R3 -->|失败| S[上报到 L3; run 标记 degraded]

    style C fill:#fde2e2
    style D fill:#e2eefd
    style E fill:#e2fde2
    style R fill:#fff3cd
    style S fill:#f8d7da
```

**叙事**: 每个 L4/L5 step 声明 `modelHint`(`cheap/standard/premium`),从 `rules.json → novel_fusion.model_hints` 读取(父仓 rules.json);L1 通过 provider bank(Anthropic / OpenAI-compat / 本地 Ollama)解析,并把 byte-identical rules 段加上 `cache_control: ephemeral` —— 这样 30 章小说只需为 ~5K token block 付一次钱。429/5xx 时 fallback 链先试同 provider 退避,再试同档备选 provider,再试降档(premium → standard → cheap),全部失败才标记 degraded 并上报 L3。具体映射:记忆提取 → Haiku,章节起草 → Sonnet/Opus,Opus 双人格评审 → Opus-only(premium,不降级)。

---

## D3 · L2 记忆 5 类原子写

```mermaid
flowchart LR
    subgraph Trigger
        T1[commit.chapter]
        T2[save_chapter step]
        T3[memory_card 提取]
        T4[hook 已解决]
    end

    T1 --> W{原子写扇出}
    T2 --> W
    T3 --> W
    T4 --> W

    W --> S1["1. JSON State<br/>project/state.json<br/>(每 commit)"]
    W --> S2["2. SQLite TS<br/>project/memory.db<br/>(每章)"]
    W --> S3["3. Markdown Canon<br/>设定/大纲/正文/对标/追踪/<br/>(每节)"]
    W --> S4["4. Vector Store<br/>Qdrant / Chroma<br/>(每段)"]
    W --> S5["5. Foreshadow Ledger<br/>state/foreshadow.json<br/>(每 hook)"]

    S1 --> A{原子性检查}
    S2 --> A
    S3 --> A
    S4 --> A
    S5 --> A

    A -->|5 路全 OK| OK[COMMIT ok → L3 推进]
    A -->|1/2/5 任一失败| RB[回滚, 重试 3 次,<br/>再升级]
    A -->|3/4 任一失败| DEGR[commit-with-warning,<br/>下一 tick 异步重试]

    S4 -.optional.- A
    S3 -.optional.- A

    style S1 fill:#fff3cd
    style S2 fill:#cfe2ff
    style S3 fill:#d1e7dd
    style S4 fill:#f8d7da
    style S5 fill:#e2d9f3
    style RB fill:#f8d7da
    style OK fill:#d1e7dd
```

**叙事**: 每次 commit 扇出到 5 个物理存储,频次各异——`state.json` 每 commit,`memory.db` 每章,Canon markdown 每节,vector store 每段,Foreshadow Ledger 每 hook。**原子性边界不对称**:存储 1/2/5(state / SQLite / Foreshadow)是必填,任一失败回滚整个 commit 并重试 3 次;存储 3/4(Markdown 投影 / 向量)是软填,失败则产生 `commit-with-warning` 并异步重试,因为它们可以从权威 state 重新生成。这种不对称边界正是设计对"5 类存储一次 commit"的回应——不让作者为每次保存都付出全部重建的成本。

---

## D4 · L5 质量门 — 8-dim 评审失败循环

```mermaid
flowchart TD
    A[chapter.draft] --> B[chapter_review]
    B --> C{8-dim 检查}

    C --> D1[1. required beats 必备节拍]
    C --> D2[2. narrative progress 叙事推进]
    C --> D3[3. character progress 角色推进]
    C --> D4[4. foreshadow progress 伏笔推进]
    C --> D5[5. bible consistency 圣经一致]
    C --> D6[6. prose rhythm 节奏感]
    C --> D7[7. ending hook 结尾钩子]
    C --> D8[8. repetition 重复检测]

    D1 --> M{8 项全过?}
    D2 --> M
    D3 --> M
    D4 --> M
    D5 --> M
    D6 --> M
    D7 --> M
    D8 --> M

    M -->|是| OK[clean → 记忆卡 → 下一章]
    M -->|否| S{哪几项失败 + AI-tic 上限?}

    S --> S1[机械 tic<br/>not-X-but-Y / em-dash /<br/>staccato / 三段式 / 顿悟]
    S --> S2[语义 dim<br/>1..8 失败]
    S1 --> CAP{上限<br/>rules.json:ai_tic_caps}
    CAP -->|未达上限, 自动可修| RV[Reviser round++]
    CAP -->|达上限| ESC[升级到人工]
    S2 --> RV

    RV --> R{round <= 3?}
    R -->|是| B
    R -->|否, 触硬上限| DROP{丢章节<br/>或 fork_project}
    DROP -->|丢| X[归档 + memory:lesson]
    DROP -->|fork| F[fork_project → 分支重试]

    RV --> SLOP[Slop 双免疫]
    SLOP --> SL1[机械正则<br/>evaluate.py: 无 LLM]
    SLOP --> SL2[LLM judge<br/>独立模型]
    SLOP --> SL3[Opus 双人格<br/>文学评论家 + 教授<br/>仅全稿触发]
    SL1 --> CAP
    SL2 --> CAP
    SL3 --> CAP

    style M fill:#fff3cd
    style RV fill:#cfe2ff
    style ESC fill:#f8d7da
    style DROP fill:#f8d7da
    style OK fill:#d1e7dd
    style SL3 fill:#e2d9f3
```

**叙事**: 8-dim 门(`required beats → repetition`)按序执行;任一 dim 失败时,失败分类为"机械 AI-tic"(计入合并后的上限,从 `rules.json → novel_fusion.ai_tic_caps` 读取,合并 novelforge 15 + xt 25 + autonovel ANTI-SLOP)或"语义 dim 1-8 失败"。自动 revise 通过 Reviser 跑,硬上限 3 轮(编入 L3,不在模型中)。Slop 检测是双免疫:机械正则(`evaluate.py`,无 LLM)捕获廉价 tell,独立模型的 LLM judge 评分散文质量与声音黏附度,Opus 双人格评审(文学评论家 + 小说教授)只在全稿时触发(而非每章)——这正是 autonovel 的模式。超 3 轮后,章节要么被丢弃(带 `memory:lesson` 供后续学习),要么 fork 到新项目分支尝试另解。

---

## D5 · 跨切面 — Canon + Slop + Observability

```mermaid
flowchart LR
    subgraph Canon["Canon 文件族  设定/大纲/正文/对标/追踪/"]
        C1["设定/<br/>world.md, characters.md, voice.md<br/>(L4 读, L7 写)"]
        C2["大纲/<br/>outline.md, pacing.json<br/>(L3 读, L4 Architect 写)"]
        C3["正文/<br/>chapters/ch_NN.md<br/>(L4 Writer 写, L5 读)"]
        C4["对标/<br/>benchmarks/, comparable refs<br/>(L7 skill, L4 Radar 读)"]
        C5["追踪/<br/>threads.json, canon.md<br/>(L2 Foreshadow, L5 读)"]
    end

    subgraph Slop["Slop 双免疫"]
        SL1["机械正则<br/>novelforge-agent(15) + xt(25)<br/>+ autonovel ANTI-SLOP"]
        SL2["LLM judge<br/>model != writer"]
        SL3["Opus 双人格<br/>文学评论家 + 小说教授<br/>(仅全稿)"]
        SL1 --> SLDEC{上限超?}
        SL2 --> SLDEC
        SL3 --> SLDEC
        SLDEC -->|是| L5R[L5 reject → Reviser]
    end

    subgraph Obs["Observability(4 类工件)"]
        O1["progress.log<br/>每次 run 的时间线"]
        O2["worker.log<br/>每次 LLM 调用的 token/cost"]
        O3["chapters/<br/>current + .versions/ 归档"]
        O4["status.json<br/>state, round, last_gate"]
    end

    L4 --> C1
    L4 --> C2
    L4 --> C3
    L3 --> C2
    L3 --> C5
    L5 --> C5
    L5 --> C3
    L7 --> C4
    L2 --> C5

    L4 --> Slop
    Slop --> L5R

    L3 --> Obs
    L4 --> Obs
    L5 --> Obs
    L1 --> Obs
    O4 --> L3
    O1 --> L3
    O2 --> L1
    O3 --> L5

    style Canon fill:#f5f5f5
    style Slop fill:#fde2e2
    style Obs fill:#e2eefd
    style L5R fill:#f8d7da
```

**叙事**: 三条跨切面与八层正交,但每层都会触到它们。**Canon**(`设定/大纲/正文/对标/追踪/`)是故事内容的单一真相源——L4 读 world/characters/voice,写章节和大纲更新;L3 读 pacing;L2 读 Foreshadow;L5 读 canon 做圣经一致检查;L7 写 skill 专属的对标笔记。**Slop 双免疫**叠加三层检查(机械正则、独立模型 LLM judge、全稿 Opus 双人格),任何上限突破路由到 L5 reject → Reviser;每章路径用 1+2,全稿路径加 3。**Observability** 是 NovelClaw 的 4 类工件契约:`progress.log` 每 run 时间线,`worker.log` 每 LLM 调用 token/cost(L1 写),`chapters/.versions/`(L5 自动归档修订前),`status.json`(L3 每次转换后发布)——设计强制,反馈到 L3 决策。

---

## 附录 · 图约定

- **层块颜色**:L1 青 / L2 琥珀 / L3 绿 / L4 蓝 / L5 红 / L6 紫 / L7 灰 / L8 橙
- **Agent 命名**:`Role` for L4 pool + 融合新增 3 角色 `SlopJudge / CanonGuard / ParallelProseCritic`
- **记忆存储图标**(D3):`state.json`(黄)= 权威真相,`memory.db`(蓝)= 时序,Canon(绿)= 人类可读投影,vector(红)= 软/可重建,Foreshadow(紫)= 硬约束
- **原子性语义**(D3):存储 1/2/5 必填;3/4 软填。无 rules.json 变更不可反转（父仓 rules.json）
- **路由简写**(D2):`modelHint` 由 step 声明,不由 caller 声明;L1 拥有 provider-bank + cache + fallback 链
- **质量门**(D4):"clean" 是进 commit 的唯一路径;"issues_found" 必入 Reviser 计数器;第 3 轮是最后自动尝试;4 轮以上需 `force_advance` 人工介入
- **真相源优先级**:`state.json` > `memory.db` > Canon md > vector store。冲突时,低优先级存储重建,绝不可反向
