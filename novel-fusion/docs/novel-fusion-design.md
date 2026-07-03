---
title: Novel-Fusion — 22 个 AI 小说项目的融合设计
version: v1.0-draft
date: 2026-07-03
status: proposal (待 V1.2 决策圈投票)
scope: 把 9 个外部 GitHub 项目 + 12 个本地 novel-tools + KoboldAI-Client 融合为一个统一架构
inputs:
  - AI_NovelGenerator (YILING0013, 5.5k★, 4-step wizard + Ollama)
  - webnovel-writer (lingfengQAQ, 5.4k★, Claude Code skill pack)
  - InkOS (Narcooo, 7.7k★, TS 多 agent + Studio)
  - oh-story-claudecode (worldwonderer, 3.6k★, 13 skills + 7 hooks)
  - xt-webnovel-writing (xiaotiewinner, 4★, 25 anti-AI clauses)
  - Long-Novel-GPT (MaoXiaoYuZ, 1.2k★, Gradio + Docker)
  - gpt-author (mshumer, 2.5k★, Notebook pipeline)
  - NovelForge (RhythmicWave, 982★, schema-card + Neo4j)
  - Author (YuanShiJiLoong, 181★, Tiptap + Electron + Flutter)
  - KoboldAI-Client (KoboldAI, 3.9k★, LLM frontend, novel-mode only)
  - 本地 novel-tools/{12 个克隆项目}
related:
  - ../adr/0001-novel-fusion-architecture.md
  - ../adr/0002-novel-fusion-phase1-implementation.md
  - ../../docs/FACTORY-CONVENTION.md (parent-repo pointer, see stub note below)
related_parent_repo_pointers:
  - ../../docs/architecture/adr/009-evolution-factory-mounting.md  [外部依赖: skill-evolution-studio 仓库的 ADR — novel-fusion 框架不内置此 ADR;需在 skill-evolution-studio 仓内阅读]
  - docs/runbooks/fusion-task-lifecycle.md  [dropped: parent-repo only runbook]
  - ../../docs/FACTORY-CONVENTION.md  [外部依赖: skill-evolution-studio 仓库的 FACTORY-CONVENTION — novel-fusion 框架不内置此契约;需在 skill-evolution-studio 仓内阅读]
---

> **注**: 本文档已从父仓 skill-evolution-studio 归档到 novel-fusion 框架仓的 `docs/novel-fusion-design.md`。所有相对路径已重写;涉及父仓 skill-evolution-studio 的引用以 `../../...` 形式保留为外部依赖指针。

# Novel-Fusion · 22 个 AI 小说项目融合设计

## 0. TL;DR

把 9 个外部项目 + 12 个本地克隆 + KoboldAI-Client **融合成一个名为 `novel-fusion` 的统一架构**，分 8 层 + 4 个适配面，单仓多形态交付。

**核心判断**：
- **22 个项目不是平级的**，其中只有 6-7 个是"完整骨架"（autonovel / show-me-the-story / AI-Novel-Writing-Assistant / InkOS / webnovel-writer / NovelWriter_public / novelforge-agent），其余是"骨架碎片 / 风格库 / 评判库"。
- **融合产物不是"集大成者"，而是"可插拔的统一骨架"**——把骨架碎片按 Layer 重新归位，保留风格/评判库作为 plugin。
- **KoboldAI-Client 不参与主线融合**，仅作为"底模生态参考层"出现（它的 Nerys/Erebus 等 softprompt 与世界信息机制仍有借鉴价值，但不进 production 流水线）。

**推荐架构**：8 层栈 + 4 个适配面，所有阈值/常量从 `.claude/rules.json` 注入（沿用本仓库三权分立约定）。[`.claude/rules.json` 来自父仓 skill-evolution-studio — novel-fusion 框架不内置此文件;需在 skill-evolution-studio 仓内运行 `cd skill-evolution-studio && cat .claude/rules.json`]

---

## 1. 输入全景（22 个项目画像）

### 1.1 设计空间的三条主轴

| 主轴 | 范围 |
|---|---|
| **A · LLM 耦合度** | 单模型硬编码（gemini-writer / kimi-writer / NovelGenerator / autonovel）↔ OpenAI-compat 适配（NovelWriter / novelforge / show-me-the-story / Long-Novel-GPT）↔ 模型无关 MCP（novelforge-agent / InkOS / webnovel-writer / oh-story） |
| **B · 运行时形态** | Notebook（gpt-author）↔ CLI 单循环（gemini-writer / kimi-writer / autonovel）↔ Gradio/Streamlit（Long-Novel-GPT / novelist-sqlite）↔ Vue/FastAPI 单体（NovelWriter / NovelClaw / AI-Novel-Writing-Assistant）↔ Electron 桌面（ai-novelist / Author / InkOS Studio）↔ 单二进制 Go（show-me-the-story）↔ Markdown-as-agent（claude-novel-workflow）↔ MCP server（novelforge-agent）↔ Skill pack（oh-story-claudecode / xt-webnovel-writing / webnovel-writer） |
| **C · 长程连贯策略** | 无（gemini-writer / kimi-writer / gpt-author）↔ 提示内上下文（NovelGenerator）↔ 角色/状态表（novelist-sqlite / novelforge-agent）↔ Canon 工作流（claude-novel-workflow / xt-webnovel-writing）↔ 状态机+伏笔追踪（show-me-the-story / AI-Novel-Writing-Assistant / InkOS / NovelWriter） |

### 1.2 22 项目能力矩阵（按骨架完整度排序）

> ★ 数 = 完整度评分（5 = production-ready 全栈；0 = 仅 README/灵感）；骨架完整度 ≠ 工程质量。

| # | 项目 | 主语言 | 完整度 | 关键能力 | 角色（融合中） |
|---|---|---|---|---|---|
| 1 | **autonovel** | Python + LaTeX | ★★★★★ | 5 层 pipeline / Opus 双人格评审 / slop-score / Elo / 出版流水线 | **质量评判主框架（"两大免疫系统"模式）** |
| 2 | **show-me-the-story** | Go + Svelte | ★★★★☆ | 单二进制 / 伏笔追踪 / 事实核查 / skill 系统 / AI 助手 | **runtime 基座（最易分发）+ 状态机参考** |
| 3 | **AI-Novel-Writing-Assistant** | TS + Python | ★★★★☆ | LangGraph / RAG(Qdrant) / 拆书 / 风格引擎 / auto-director v0.4 | **RAG + 拆书 + 风格引擎** |
| 4 | **InkOS** | TS + Electron | ★★★★☆ | 10 agents pipeline / 多 LLM 路由 / 3 层记忆 / Play | **多 Agent 编排 + 多 LLM 路由实现范本** |
| 5 | **webnovel-writer** | Python (Claude Code skill) | ★★★★☆ | 8 skill / Story System / commit-redo / 37 题材 | **长程 commit/redo 协议 + 题材模板库** |
| 6 | **NovelWriter_public** | Python + Vue | ★★★★☆ | 即兴写作 / 6 步工坊 / 25 工具 / DNA / agent_config | **即兴写作模式 + 工具注册表参考** |
| 7 | **novelforge-agent** | TS MCP | ★★★★☆ | 8 维接受门 / 15 条 AI-tic 上限 / modelHint 路由 | **8 维质量门 + AI-tic 词表（最重要遗产）** |
| 8 | **oh-story-claudecode** | JS skill pack | ★★★☆☆ | 13 skills / 7 hooks / 扫榜-拆文-对标-去 AI 味 / 4 CLI 适配 | **扫榜/拆文/对标方法论 + 钩子系统** |
| 9 | **claude-novel-workflow** | Markdown | ★★★☆☆ | Canon 文件族 / JET 情感框架 / 3 层评审 | **Canon 文件族设计 + JET 评审框架** |
| 10 | **xt-webnovel-writing** | TS skill | ★★★☆☆ | 25 条去 AI 条款 / LOAD→VERIFY→PERSIST 协议 | **去 AI-tell 硬规则清单** |
| 11 | **Author** | Next.js + Electron + Flutter | ★★★☆☆ | Tiptap 富文本 + DOCX 注释导出 + 多端同步 | **编辑器 UX 层（Word 式分页 + 注释）** |
| 12 | **NovelForge** | Python FastAPI + Vue | ★★★☆☆ | Schema-first 卡片 / DSL / Neo4j 知识图 | **Schema-card + 工作流 DSL** |
| 13 | **NovelGenerator** | TS SPA | ★★★☆☆ | 多视角一致性 / 情感弧 / 并行剧情线 | **多视角一致性算法参考** |
| 14 | **ai-novelist** | Python + Electron | ★★★☆☆ | Monaco + xterm + MCP client + 11 LLM | **IDE 化编辑器（Monaco+终端）+ MCP client** |
| 15 | **novelist-sqlite** | Python Streamlit | ★★☆☆☆ | 3 路并行 + 3 评审 tribunal / SQLite World State | **并行生成 + 并行评审 tribunal 模式** |
| 16 | **NovelClaw** | Python + Docker | ★★☆☆☆ | 三端口门户 / session 持久化 / 工件可观测 | **运行时可观测工件设计参考** |
| 17 | **AI_NovelGenerator (YILING0013)** | Python Tk | ★★☆☆☆ | 4 步向导 / 向量检索 / 角色状态 | **入门 UI + 向量检索原型** |
| 18 | **Long-Novel-GPT** | Python Gradio + Docker | ★★☆☆☆ | 百万字流水线 / 多线程并行 / 成本跟踪 | **百万字流水线 + 成本跟踪** |
| 19 | **gpt-author** | Jupyter | ★☆☆☆☆ | $4/15 章 / 极简 / 已停更 | **极简 demo（教学样本）** |
| 20 | **gemini-writer** | Python CLI | ★★☆☆☆ | 单循环 + 1M 上下文压缩 / `--recover` | **单循环 + 上下文压缩模板** |
| 21 | **kimi-writer** | Python CLI | ★★☆☆☆ | gemini-writer 的 kimi-k2 适配版 | **同上的另一种底座适配样例** |
| 22 | **KoboldAI-Client** | Python Flask | (ref only) | softprompt / World Info / Memory / Adventure/Novel mode | **底模生态参考层（不进生产流水）** |

---

## 2. 融合产物：`novel-fusion` 总体架构

### 2.1 八层栈（自底向上）

```
┌─────────────────────────────────────────────────────────────┐
│ L8 · Publishing Pipeline         (autonovel + Long-Novel)   │
├─────────────────────────────────────────────────────────────┤
│ L7 · Skill / Plugin Layer        (webnovel-writer + InkOS + │
│                                   novelforge-agent + Author)│
├─────────────────────────────────────────────────────────────┤
│ L6 · Presentation / Editor       (Author + ai-novelist +    │
│                                   show-me-the-story)        │
├─────────────────────────────────────────────────────────────┤
│ L5 · Quality Gate                (novelforge-agent 8-dim +  │
│                                   autonovel slop + JET +    │
│                                   xt 25-clause)             │
├─────────────────────────────────────────────────────────────┤
│ L4 · Agent Pool (10 角色)        (InkOS 10-agent + autonovel │
│                                   Opus dual + novelist 25)  │
├─────────────────────────────────────────────────────────────┤
│ L3 · Workflow Engine             (NovelWriter + NovelForge + │
│                                   webnovel-writer commit +   │
│                                   xt PERSIST)               │
├─────────────────────────────────────────────────────────────┤
│ L2 · Memory / State               (show-me-the-story +      │
│                                   novelforge-agent +        │
│                                   claude-novel-workflow     │
│                                   canon + AI-NWA RAG)       │
├─────────────────────────────────────────────────────────────┤
│ L1 · Provider Adapter            (InkOS 多路由 +             │
│                                   NovelWriter llm_adapters + │
│                                   novelforge-agent modelHint)│
└─────────────────────────────────────────────────────────────┘
```

### 2.2 四个适配面（同一核心，多形态交付）

| 面 | 实现技术 | 来源项目 | 适用场景 |
|---|---|---|---|
| **Web 单体** | FastAPI + Vue 3 | NovelWriter_public | 团队/服务器部署 |
| **单二进制 CLI** | Go + embed.FS | show-me-the-story | 个人开发者分发 |
| **Electron 桌面** | Electron + Monaco | ai-novelist + Author | 重度作者 |
| **Skill Pack / MCP** | Markdown + TOML + MCP | webnovel-writer + novelforge-agent + oh-story | Claude Code / Cursor 用户 |

### 2.3 三条横切（与八层正交）

| 横切 | 来源 | 说明 |
|---|---|---|
| **可观测** | NovelClaw `progress.log/worker.log/chapters/` | 每章 run 必留 4 类工件 |
| **去 AI-tell 规则库** | novelforge-agent(15) + xt(25) + autonovel(ANTI-SLOP) | 统一为单一规则表，从 rules.json 注入 |
| **Canon 文件族** | claude-novel-workflow + oh-story + xt | 统一为 `设定/大纲/正文/对标/追踪/` 5 段目录 |

---

## 3. 每层细节 + 项目归属

### L1 · Provider Adapter（统一 LLM 接入层）

**职责**：屏蔽 9 种 LLM 协议差异；输出统一 `{token_in, token_out, latency_ms, model_used, model_class}`。

**采纳**：
- `InkOS` 的 `provider bank`（15+ 提供商自动解析 baseUrl/transport）
- `NovelWriter_public/llm_adapters.py` 的 OpenAI-compat 抽象
- `novelforge-agent` 的 `modelHint: cheap/standard/premium` 三档路由

**契约**：
```python
class ProviderAdapter(Protocol):
    async chat(messages, *, model_class: ModelClass, **opts) -> ChatResponse
    def supports(model_id: str) -> bool
    def estimate_cost(model_class: ModelClass, n_tokens: int) -> USD
```

**写入路径**：独立 `packages/llm-adapter/`，跨面共享。

### L2 · Memory / State（统一记忆层）

**五类存储**：

| 类型 | 物理 | 项目来源 | 何时写入 |
|---|---|---|---|
| **JSON State** | `project/state.json` | show-me-the-story / novelforge-agent | 每 commit |
| **SQLite Time-Series** | `project/memory.db` | InkOS / novelist-sqlite | 每章结束 |
| **Markdown Projection** | `设定/大纲/正文/对标/追踪/` | claude-novel-workflow / oh-story / xt | 每节 |
| **Vector Store** | Qdrant / Chroma | AI-Novel-Writing-Assistant / ai-novelist | 每段 |
| **Foreshadow Ledger** | `state/foreshadow.json` | show-me-the-story / novelforge-agent | 每章钩子 |

**伏笔生命周期**：`planted → building → paid | dropped | overdue`（来自 show-me-the-story 的逾期告警机制）。

### L3 · Workflow Engine（统一工作流引擎）

**采纳双形态**：

1. **状态机形态**（默认）：11 态（沿用本仓库 `003-11-state-machine-no-skip.md`）
   ```
   init → setting → outline → chapter_plan → draft →
   self_review → critic_review → revise → commit → memory_sync → finalize
   ```
2. **DSL 形态**（高级用户）：参考 NovelForge 的 Python-ish DSL + 特殊 marker
   ```
   workflow "narrative-arc":
     on event(draft.commit): call(reviewer.critique) → if score < 7: loop(revise) max 3
     on event(revise.commit): call(foreshadow.check) → persist
   ```

**commit 协议**：直接采用 webnovel-writer 的 `CHAPTER_COMMIT` 链 + xt 的 `LOAD → VERIFY → PERSIST` 强制门（"假 PERSIST"是 xt 专门点名的常见 bug）。

### L4 · Agent Pool（10 角色）

直接采纳 InkOS 的 10-agent 拓扑 + autonovel 的 Opus 双人格：

```
Radar      → Planner     → Composer    → Architect
   ↓            ↓              ↓             ↓
Writer     → Observer   → Reflector  → Normalizer
   ↓
Auditor    → Reviser    → (loop ≤ 3) → Commit
```

**新增 3 个融合特有角色**：
- **SlopJudge**（autonovel 风格）— 机械正则 + LLM 双判
- **CanonGuard**（claude-novel-workflow 风格）— 检查每段是否符合 bible
- **ParallelProseCritic**（novelist-sqlite 风格）— 3 路草稿 + 3 评审

### L5 · Quality Gate（8 维接受门）

**8 维 = novelforge-agent 已实现的接受门**（这是 novelforge-agent 最重要的遗产之一）：

```
1. 必备节拍（required beats）
2. 叙事推进（narrative progress）
3. 角色推进（character progress）
4. 伏笔推进（foreshadow progress）
5. 圣经一致性（story-bible consistency）
6. 节奏感（prose rhythm）
7. 结尾钩子（ending hook）
8. 重复检测（repetition）
```

**硬上限规则**（novelforge-agent 的 15 条 AI-tic + xt 的 25 条 + autonovel ANTI-SLOP）：
- 单一规则表，存于 `rules.json → novel_fusion.ai_tic_caps`
- 触发即失败，最多 3 轮 revise，超出则降级到人工/分支

### L6 · Presentation / Editor

**两形态**：
1. **Tiptap 富文本 + Word 注释**（Author 项目）— 主力编辑器
2. **Monaco + xterm 终端面板**（ai-novelist 项目）— IDE 化高级模式

**采纳 Word 注释导出**（Author 的杀手锏）— 这是其他项目都没做好的关键 UX。

### L7 · Skill / Plugin Layer

把现有 skill 体系（Claude Code / OpenClaw / MCP / SkillOpt）抽象为统一 plugin：
- 注册：每个 skill 一个 `SKILL.md` + manifest.json
- 加载：沿用 InkOS `@skill-id` 与 novelforge-agent zod schema
- 调用：`skill.invoke(name, ctx, opts)`

### L8 · Publishing Pipeline

直接复用 autonovel 的导出流水线：
- LaTeX → 印刷 PDF
- EPUB → 电子书
- ElevenLabs / Edge TTS → 有声书
- Stable Diffusion / SDXL → 封面 + 插图（fal.ai）

---

## 4. 模块—项目映射（lineage）

| 模块 | 一级来源 | 二级来源 | 备注 |
|---|---|---|---|
| Provider Adapter | InkOS | NovelWriter / novelforge-agent | — |
| 11-state machine | 本仓库 ADR-003 | — | 沿用既有约定 |
| 10-agent pipeline | InkOS | autonovel | — |
| 8-dim review | novelforge-agent | — | 最强遗产 |
| AI-tic 规则表 | novelforge-agent | xt / autonovel | 三合一 |
| Canon 文件族 | claude-novel-workflow | oh-story / xt | 统一 5 段目录 |
| Story System commit | webnovel-writer | — | + xt PERSIST 强制门 |
| 即兴写作 | NovelWriter_public | — | 单章口述意图 |
| 并行评审 tribunal | novelist-sqlite | — | 3 路草稿 + 3 评审 |
| Slop 双免疫 | autonovel | — | 机械正则 + Opus 双人格 |
| Tiptap 编辑器 | Author | — | Word 注释导出 |
| Monaco + 终端 | ai-novelist | — | IDE 化 |
| 单二进制分发 | show-me-the-story | — | Go + embed.FS |
| 出版流水线 | autonovel | — | LaTeX / EPUB / TTS |
| 题材模板 37 | webnovel-writer | — | 网文题材 |
| JET 情感框架 | claude-novel-workflow | — | 评审增强 |
| DSL 工作流 | NovelForge | — | 高级用户 |
| Schema-card | NovelForge | — | 字段级流式生成 |
| Neo4j 知识图 | NovelForge | (optional) | 默认关闭 |
| RAG(Qdrant) | AI-Novel-Writing-Assistant | ai-novelist ChromaDB | 默认 Qdrant |
| 拆书 | AI-Novel-Writing-Assistant | — | 角色出场演化 |
| 钩子系统 | oh-story-claudecode | — | pre-compact / pre-write |
| 上下文压缩 | gemini-writer | kimi-writer | 90% 触发 |
| 可观测工件 | NovelClaw | — | 4 类日志强制 |

---

## 5. 去重与冲突解决

### 5.1 已识别冲突

| 冲突项 | 项目 A | 项目 B | 决策 |
|---|---|---|---|
| 单文件 CLI 形态 | gemini-writer | kimi-writer | 二选一保留为 `examples/`，主仓走 Web + 单二进制 |
| OpenAI / Gemini 单模型锁 | NovelGenerator | autonovel | **都拒绝** — 强制 L1 抽象 |
| Notebook 形态 | gpt-author | — | 仅保留为 `examples/cheapest/` 教学样本 |
| KoboldAI-Client | — | — | **不入主仓** — 仅留底模生态参考层 |
| 单二进制 vs Web | show-me-the-story | NovelWriter_public | 同一核心同时编译两形态（参考 show-me-the-story 的 embed.FS 思路） |
| 状态机 vs DSL | 本仓 11-state | NovelForge DSL | 双形态并存：默认状态机，高级用户 DSL |
| Streamlit / Gradio | novelist-sqlite / Long-Novel-GPT | — | **拒绝** — 用 Vue 3 + FastAPI 单体取代 |

### 5.2 许可证风险

| 项目 | 许可证 | 风险 | 处理 |
|---|---|---|---|
| NovelWriter_public | AGPL-3.0 | 中（强制开源衍生作品） | 仅借鉴设计，代码不复用 |
| InkOS | AGPL-3.0 | 高 | 零代码复用 + 仅设计参考 |
| xt-webnovel-writing | 无 LICENSE（README 默认 All Rights Reserved） | 高 | 联系作者拿授权；无授权不可融合 |
| novelforge-agent | MIT ✅ | 低 | 可参考代码片段（带许可证保留） |
| Author | AGPL-3.0 open-core | 中（1.3+ 闭源） | 仅借鉴 1.2.x 开源部分 |
| NovelForge | AGPLv3 + 商业 | 中 | 仅借鉴思路 |

> **License 列待 V1.2 决策圈核实后再执行代码级合并；当前为设计参考阶段，零代码复用。**

---

## 6. 分阶段实施路线图

### Phase 0 · 决策与基线（**当前 sprint**，V1.2 决策圈）

- [ ] ADR-020 通过（本提案）— 父仓编号;novel-fusion 框架仓内已归档为 `adr/0001-novel-fusion-architecture.md`
- [ ] 22 项目 LICENSE 表完成 — 详见 `../license-audit.md`
- [ ] fusion manifest schema 草稿（沿用 `../../docs/FACTORY-CONVENTION.md` — 父仓契约指针）

### Phase 1 · 核心骨架（V1.3, ~4 周）

- [ ] L1 Provider Adapter：`packages/llm-adapter/` 独立仓库
- [ ] L2 Memory Layer 五类存储 schema
- [ ] L3 Workflow Engine 状态机形态
- [ ] 11-state machine 适配（沿用本仓库）
- [ ] AI-tic 规则表合并（15+25+ANTI-SLOP = 单一表）— 详见 `../ai-tic-unified-rule-table.md`

### Phase 2 · 质量与评审（V1.4, ~4 周）

- [ ] L4 10-agent pipeline
- [ ] L5 8-dim review + SlopJudge + CanonGuard
- [ ] 并行评审 tribunal（3 路草稿 + 3 评审）
- [ ] Opus 双人格评审 loop

### Phase 3 · 编辑器与可观测（V1.5, ~4 周）

- [ ] L6 Tiptap 富文本 + Word 注释导出
- [ ] Monaco + xterm 高级模式
- [ ] 可观测 4 类工件强制
- [ ] 钩子系统（pre-compact / pre-write）

### Phase 4 · 多形态交付（V1.6, ~6 周）

- [ ] Web 单体（FastAPI + Vue 3）
- [ ] 单二进制（Go + embed.FS 或 Rust + tauri）
- [ ] Electron 桌面
- [ ] Skill Pack / MCP server（4 CLI 适配：Claude / OpenCode / Codex / OpenClaw）

### Phase 5 · 出版流水线（V1.7, ~4 周）

- [ ] LaTeX 印刷 PDF
- [ ] EPUB
- [ ] TTS（ElevenLabs + Edge）
- [ ] 封面 / 插图（fal.ai）
- [ ] 落地页生成器

**总计**：22 周（≈ 5 个月）从决策到全形态交付。

---

## 7. 风险与对策

| # | 风险 | 概率 | 影响 | 对策 |
|---|---|---|---|---|
| R1 | LICENSE 污染（AGPL/商业） | 中 | 高 | Phase 0 全部核实；代码级零复用，仅借鉴设计 |
| R2 | 8 维评审运行成本 | 高 | 中 | modelHint 路由：cheap 模型跑机械门，standard 跑 LLM 评审 |
| R3 | 长程 100+ 章伏笔管理 | 中 | 高 | 强制使用 Foreshadow Ledger；超期自动告警 |
| R4 | 多 LLM 协议差异 | 高 | 中 | L1 抽象统一 9 种；保留 fallback |
| R5 | 双形态（Web + 单二进制）同步成本 | 中 | 中 | 共享 `packages/core/` Go/Python 双实现 |
| R6 | 评审 loop 失控 | 中 | 高 | 硬上限 3 轮，超出降级到分支 |
| R7 | 用户认知负担 | 高 | 中 | 默认开启 Web；高级功能折叠 |
| R8 | 维护负担 22 项目集成 | 中 | 高 | plugin 化 + manifest 追溯 + 月度 AI-tic 词表更新 |

---

## 8. 与本仓库的关系

- **沿用本仓库约定**：单规则源（`.claude/rules.json` — 父仓规则文件）、11-state machine（详见父仓 ADR-003）、三权分立、knowledge base、MCP/SkillOpt 集成（父仓 ADR-009 / 012 / 018）。
- **新增约束**：fusion 后产出作为新的 Skill baseline，写入 novel-fusion 框架仓的 `packages/<layer>/<module_id>/` 目录;沿用父仓 `011-skill-repo-three-tier-layout.md`。
- **manifest 追溯**：每个融合模块必须带 `lineage: [project_id, ...]` 字段，便于日后回溯。
- **不破坏 V1.1**：novel-fusion 作为 sibling skill 注册，不动现有 baseline。

> 父仓相关 ADR 引用以 `../../docs/architecture/adr/<id>-<slug>.md` 形式保留为外部依赖指针;novel-fusion 框架不内置这些 ADR。

---

## 9. 待 V1.2 决策圈确认的开放问题

1. **是否立即开工？** Phase 0 启动需要 ADR-020 + LICENSE 表双签。
2. **KoboldAI-Client 处理方式**：参考层 / 完全剔除 / 留底模适配 demo？
3. **Go 单二进制 vs Rust+Tauri**：show-me-the-story 是 Go 1.25；Rust+Tauri 二进制更小但工程量翻倍。
4. **双形态编译策略**：同一 core 双实现（Go+Python） vs 单语言核心 + 包装？
5. **是否复用 InkOS 的 Studio + Play**？如果复用，工作量 -2 周但 LICENSE 待查。
6. **Neo4j 默认开启还是关闭**？（NovelForge 的核心特性）
7. **AI-tic 词表合并上限**：15 + 25 + ANTI-SLOP 合并后约多少条？触发频率如何分级？

---

## 10. 附录 · 数据来源

- `novel-tools/` 12 个本地克隆（README/CLAUDE.md/AGENTS.md）
- WebFetch 9 个外部 GitHub 仓库（详见 §0 inputs）
- 本仓库父仓 ADR-001 ~ 019 + FACTORY-CONVENTION + runbooks/fusion-task-lifecycle

---

> **作者注**：本提案严格遵循"三权分立 + 单规则源 + 状态机"三大约定；融合不破坏既有 baseline，novel-fusion 作为独立 sibling skill 注册。决策通过后进入 Phase 0 启动。
