# ADR-0001: novel-fusion — 22 个 AI 小说项目融合架构决策

> **状态**: 提案（待 V1.2 决策圈投票；本 ADR 已在 novel-fusion/docs/adr/0001- 归档为 V1.2 之前的预备稿；父仓对应编号 ADR-020）
> **日期**: 2026-07-03
> **作者**: skill-evolution-fusion（受 orchestrator 调度）
> **影响范围**: 详见 `../novel-fusion-design.md`（主设计文档，本 ADR 为决策骨架；父仓对应路径 `docs/fusion/novel-fusion-design.md` 已废弃）
> **升级类型**: MINOR（业务层新增 sibling skill，不动 baseline + shared/ 7 契约）
> **触发来源**: 用户请求"融合 9 个外部 AI 小说项目 + 12 个本地 novel-tools"

> **注**: 本 ADR 已从父仓 `docs/architecture/adr/020-novel-fusion-architecture.md` 归档到 novel-fusion 框架仓的 `docs/adr/0001-novel-fusion-architecture.md`。所有相对路径已重写。父仓相关引用以 `../../<path>` 形式保留为外部依赖指针；novel-fusion 框架不内置这些父仓 ADR/契约。

## 背景

2026-07-03 用户提出融合 9 个外部 GitHub 项目 + 12 个本地 novel-tools 克隆 + KoboldAI-Client 的请求。这些项目覆盖了 AI 小说写作工具的所有主流形态（Notebook / CLI / Web / Electron / MCP / Skill pack / 单二进制 Go）。

经并行研究（2 个 subagent）：
- 12 本地项目特征完整摸清（auto-director / LangGraph / 拆书 / 状态机 / MCP / RAG / 并行评审 / Opus 双人格等）
- 9 外部项目特征完整摸清（其中 `AI_NovelGenerator` 和 `gpt-author` 原 URL 404，已修正为最活 fork；`Long-Novel-GPT` 原 URL 拼写错误，已修正）

**关键发现**：
1. 22 个项目**不是平级**的；只有 6-7 个是完整骨架（autonovel / show-me-the-story / AI-Novel-Writing-Assistant / InkOS / webnovel-writer / NovelWriter_public / novelforge-agent），其余是骨架碎片 / 风格库 / 评判库
2. 三个最稀缺的**不可替代遗产**：
   - **novelforge-agent 的 8 维接受门 + 15 条 AI-tic 上限**（这是质量门控的标准答案）
   - **autonovel 的 Opus 双人格评审 + slop 双免疫**（production-validated，79K 字出版）
   - **claude-novel-workflow 的 Canon 文件族 + JET 情感框架**（设计哲学最成熟）
3. **KoboldAI-Client 不参与主线融合** — 它是 LLM 前端而非小说工具，仅其 World Info / Memory / softprompt 机制有借鉴价值

## 决策

### 1. 融合产物：`novel-fusion` 作为 sibling skill

- **不破坏既有 baseline**：novel-fusion 在父仓 skill-evolution-studio 注册（沿用父仓 ADR-011 三层布局,Phase 1+ 任务各自新建 phase-N 目录;父仓原归档位置已被本框架仓 `docs/` 取代）。novel-fusion 框架仓内对应位置为 `docs/`。
- **单仓多形态交付**：8 层栈 + 4 适配面（Web / 单二进制 / Electron / Skill-MCP）
- **延用本仓库三大铁律**：单规则源（父仓 `.claude/rules.json`）+ 11-state machine + 三权分立

### 2. 8 层栈（详见 design doc §2.1）

```
L8 Publishing Pipeline    ← autonovel + Long-Novel-GPT
L7 Skill / Plugin Layer   ← webnovel-writer + InkOS + novelforge-agent + Author
L6 Presentation / Editor  ← Author + ai-novelist + show-me-the-story
L5 Quality Gate           ← novelforge-agent 8-dim + autonovel slop + JET + xt 25-clause
L4 Agent Pool (10)        ← InkOS 10-agent + autonovel Opus dual + novelist tribunal
L3 Workflow Engine        ← NovelWriter + NovelForge DSL + webnovel commit + xt PERSIST
L2 Memory / State         ← show-me-the-story + novelforge + claude-novel canon + AI-NWA RAG
L1 Provider Adapter       ← InkOS provider bank + NovelWriter adapters + novelforge modelHint
```

### 3. 三条横切（与八层正交）

- **可观测工件**：每章 run 强制留 `progress.log + worker.log + chapters/ + status.json`（NovelClaw 模式）
- **去 AI-tell 规则库**：novelforge(15) + xt(25) + autonovel ANTI-SLOP = 单一规则表，从 `rules.json` 注入（父仓规则文件）
- **Canon 文件族**：统一为 `设定/大纲/正文/对标/追踪/` 5 段目录

### 4. 22 项目骨架完整度排序（节选前 7）

| 完整度 | 项目 | 关键贡献 |
|---|---|---|
| ★★★★★ | autonovel | Opus 双人格评审 + slop 双免疫 + 出版流水线 |
| ★★★★☆ | show-me-the-story | 单二进制 + 状态机 + 伏笔追踪 |
| ★★★★☆ | AI-Novel-Writing-Assistant | RAG(Qdrant) + 拆书 + auto-director |
| ★★★★☆ | InkOS | 多 Agent 编排 + 多 LLM 路由实现范本 |
| ★★★★☆ | webnovel-writer | Story System commit/redo + 37 题材模板 |
| ★★★★☆ | NovelWriter_public | 即兴写作模式 + 25 工具注册表 |
| ★★★★☆ | novelforge-agent | 8 维质量门 + AI-tic 词表（**最强遗产**）|

### 5. 拒绝清单（明确不进入生产）

| 项目 | 拒绝原因 |
|---|---|
| gpt-author | 已停更 2 年，仅作教学样本保留 |
| NovelGenerator | **BSL-1.1**(2029-01-01 前禁商用);纯 source-available,非 OSI 兼容 |
| KoboldAI-Client | LLM 前端非小说工具；项目已被 KoboldCpp 取代 |
| Streamlit / Gradio 长存 | 改用 Vue 3 + FastAPI 单体 |

### 6. LICENSE 风险（Phase 0 必查）

- AGPL-3.0：NovelWriter_public / Author（仅借鉴设计，代码零复用）
- AGPLv3+商业：NovelForge（待查具体条款）
- InkOS / xt / novelforge-agent：LICENSE 待核

### 7. Phase 0 产出（2026-07-03 完成）

V1.2 决策圈要求在 Phase 0 完成四项必查:

| 工件 | novel-fusion 框架仓路径 | 状态 | 关键发现 |
|---|---|---|---|
| LICENSE 核实（22 项目） | `../license-audit.md` | ✅ 已完成 | 12 HIGH(含 6 AGPL + 1 GPL-3.0 + 1 BSL-1.1 + 4 无 LICENSE);7 LOW(MIT) |
| Fusion Manifest Schema | `../fusion-manifest.schema.md` | ✅ 已完成 | 13 必填字段 + 10 条机器校验规则 + 3 实例 |
| AI-tic 统一规则表 | `../ai-tic-unified-rule-table.md` | ✅ 已完成 | 67 → 59 行(26 HARD / 31 SOFT / 2 INFO),8 类 |
| 8 层栈时序图 | `../diagrams/sequence-diagrams.md` | ✅ 已完成 | 5 张 Mermaid(D1 happy / D2 路由 / D3 5 类原子写 / D4 失败循环 / D5 跨切面) |

### 8. LICENSE 核实关键发现（影响 §6 风险 R1 升级）

22 项目分布:
```
MIT 标准:     7  (31.8%)   novelforge-agent / show-me-the-story / NovelClaw / ai-novelist / novelist-sqlite / oh-story-claudecode / gpt-author
MIT 非标:     2  (9.1%)    gemini-writer / kimi-writer (强制署名)
AGPL-3.0:     7  (31.8%)   NovelWriter_public / NovelForge / AI-NWA / Author / KoboldAI / InkOS / AI_NovelGenerator
GPL-3.0:      1  (4.5%)    webnovel-writer (强 copyleft,比 AGPL 更严)
BSL-1.1:      1  (4.5%)    NovelGenerator (2022-01-01 前禁商用)
CC-BY+保留:   1  (4.5%)    claude-novel-workflow (模板 OK / prose 严禁)
无 LICENSE:   3  (13.6%)   Long-Novel-GPT / xt-webnovel-writing / autonovel → 默认 All Rights Reserved
```

**最高风险三项目处置**:
1. **NovelGenerator (BSL-1.1)** — **完全排除生产融合**;2029-01-01 后重评
2. **AGPL 7 项目组** — **零代码复用 + 仅设计参考**;如 SaaS 部署须整作品 AGPL-3.0 或谈商业授权(NovelForge + AI-NWA 明确提供)
3. **webnovel-writer (GPL-3.0)** — **整模块重写**;静态链接强制整仓 GPL

**强制校验规则**(已写入 `../fusion-manifest.schema.md` §7 规则 #2):任何 `reuse != "none" | "idea-only"` 且 `license.spdx_id ∈ {AGPL-*, GPL-3.0*, BSL-*}` 的 manifest 行 → 父仓 `check_fusion_manifest.py` 自动 HARD-reject。

> `check_fusion_manifest.py` 来自父仓 skill-evolution-studio — novel-fusion 框架不内置此检查器;需在 skill-evolution-studio 仓内运行 `cd skill-evolution-studio && PYTHONIOENCODING=utf-8 python scripts/check_fusion_manifest.py`。

### 9. AI-tic 合并关键发现（影响 §6 风险 R2）

来源数:novelforge 15 + xt 25(18+7)+ autonovel ~27 = 67 → 合并后 **59 行**(8 类别):
```
HARD: 26 规则 (44%)   ← 自动 reject 触发 Reviser
SOFT: 31 规则 (53%)   ← 触发告警 + Reviser;超阈值才 reject
INFO:  2 规则 (3%)    ← 仅遥测
```

**跨源 3 源重叠最强**:show-vs-tell(`over-explain` / `explainer-narration` / `epiphany-at-end`)+ 节奏(`staccato-single-sentence-chain` / `triadic-listing`)+ 词汇 slop

**xt 独有最强**:world/character/plot metalevel(`world-no-autonomous-life` / `npc-functional-only` / `soul-absence` / `excitement-chain-too-complete` / `quality-curve-too-stable` / `opening-no-hook` / `metaleak-narrator`)

**覆盖缺口 10 条**(novel-fusion V1.3 应补):
1. `character.pronoun-consistency` 2. `dialogue.tag-minimal` 3. `pov.no-mid-chapter-switch` 4. `naming.chapter-title-variety` 5. `filler.sensory-gesture-loop` 6. `narrative.moral-ambiguity-required` 7. `continuity.power-stage-monotonic-or-earned` 8. `foreshadow.payoff-required` 9. `dialogue.as-you-know-ban` 10. `style.voice-drift-check`

**父仓 `.claude/rules.json` patch**(已写进 `../ai-tic-unified-rule-table.md` §7):新增 `evolution_factory.novel_fusion.ai_tic_caps` 段,含硬上限 / 软阈值 / INFO 计数 / 类别权重 / 引用本表路径。详见 `../rules-json-patch/README.md`。

> `.claude/rules.json` 与 `check_fusion_manifest.py` 来自父仓 skill-evolution-studio — novel-fusion 框架不内置;规则 patch 必须在父仓内 apply。

## 实施路径

详见 `../novel-fusion-design.md` §6 分阶段实施路线图（父仓原版路径已废弃，novel-fusion 框架不内置此路径）：

- **Phase 0**（当前 sprint）：LICENSE 核实 + fusion manifest schema + 本 ADR 通过
- **Phase 1**（V1.3, 4 周）：L1 Provider + L2 Memory + L3 Workflow + AI-tic 合并
- **Phase 2**（V1.4, 4 周）：L4 Agent Pool + L5 Quality Gate + Opus 双人格
- **Phase 3**（V1.5, 4 周）：L6 Editor + 可观测工件 + 钩子系统
- **Phase 4**（V1.6, 6 周）：Web + 单二进制 + Electron + Skill-MCP 四形态交付
- **Phase 5**（V1.7, 4 周）：出版流水线（LaTeX + EPUB + TTS + 封面）

**总计**：22 周 ≈ 5 个月从决策到全形态交付。

## 待决开放问题（需 V1.2 决策圈回答）

1. ~~是否立即开工？需本 ADR 通过 + LICENSE 表双签~~ ✅ Phase 0 已交付
2. KoboldAI-Client 处理方式：**剔除**(LICENSE 核实确认 AGPL-3.0,无商业逃生)→ 仅参考 World Info/Memory 机制,不进生产
3. Go 单二进制 vs Rust+Tauri？
4. 双形态编译策略：双语言核心 vs 单语言核心+包装？
5. 是否复用 InkOS 的 Studio + Play？**LICENSE 已确认 AGPL-3.0** → 必须整作品 AGPL 或联系作者
6. Neo4j 默认开启还是关闭（NovelForge 核心特性）？
7. ~~AI-tic 词表合并后条数？触发频率如何分级？~~ ✅ 59 行 / 8 类 / HARD 26 / SOFT 31 / INFO 2
8. **新增**：是否授权谈判 NovelForge + AI-NWA 商业授权？预算？
9. **新增**：是否把"AGPL/GPL/BSL 零代码复用"硬规则直接写进父仓 `.claude/rules.json` 的 `evolution_factory.fusion_license_policy` 段？— 详见 `../rules-json-patch/README.md`
10. **新增**：AI-tic 59 行的父仓 rules.json patch 是否本 sprint 落地？— 详见 `../rules-json-patch/README.md`
11. **新增**：10 项覆盖缺口是否进 V1.3 首批？

## 风险摘要

| # | 风险 | 概率 | 影响 |
|---|---|---|---|
| R1 | LICENSE 污染 | 中 | 高 |
| R2 | 8 维评审运行成本 | 高 | 中 |
| R3 | 长程 100+ 章伏笔管理 | 中 | 高 |
| R4 | 多 LLM 协议差异 | 高 | 中 |
| R5 | 双形态同步成本 | 中 | 中 |
| R6 | 评审 loop 失控 | 中 | 高 |
| R7 | 用户认知负担 | 高 | 中 |
| R8 | 22 项目集成维护负担 | 中 | 高 |

## 引用

- 主设计文档：`../novel-fusion-design.md`（novel-fusion 框架仓；父仓原路径 `docs/fusion/novel-fusion-design.md` 已废弃）
- 父仓工厂挂载 ADR：`../../docs/architecture/adr/009-evolution-factory-mounting.md`  [外部依赖: skill-evolution-studio 仓库的 ADR — novel-fusion 框架不内置此 ADR;需在 skill-evolution-studio 仓内阅读]
- 父仓 6 模块复用：`../../docs/architecture/adr/010-factory-6-module-reuse.md`  [外部依赖: skill-evolution-studio 仓库的 ADR — novel-fusion 框架不内置此 ADR;需在 skill-evolution-studio 仓内阅读]
- 父仓 Skill Repo 三层布局：`../../docs/architecture/adr/011-skill-repo-three-tier-layout.md`  [外部依赖: skill-evolution-studio 仓库的 ADR — novel-fusion 框架不内置此 ADR;需在 skill-evolution-studio 仓内阅读]
- 父仓 Fusion 任务生命周期：`../../docs/runbooks/fusion-task-lifecycle.md`  [dropped: 父仓专属 runbook,novel-fusion 框架不引用]
- 父仓 Fusion 子角色契约：`../../docs/FACTORY-CONVENTION.md`  [外部依赖: skill-evolution-studio 仓库的 FACTORY-CONVENTION — novel-fusion 框架不内置此契约;需在 skill-evolution-studio 仓内阅读]
- novel-fusion 框架仓配套文件：
  - `../license-audit.md`
  - `../fusion-manifest.schema.md`
  - `../ai-tic-unified-rule-table.md`
  - `../diagrams/sequence-diagrams.md`
  - `../rules-json-patch/README.md`
  - `./0002-novel-fusion-phase1-implementation.md` (Phase 1 实施 ADR)
