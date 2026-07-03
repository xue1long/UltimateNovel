# Novel-Fusion × UltimateNovel · 竞争分析（Phase 1-5 实施决策稿）

> **版本**: v1.0 · **日期**: 2026-07-03
> **对比对象**: novel-fusion（8 层栈 + 22 来源项目）与 UltimateNovel（11 仓库 + 2 独家模块）
> **目的**: 回答 Phase 1-5 应吸收 UltimateNovel 哪些主张、哪些已在 novel-fusion 覆盖之内

## §0 摘要

novel-fusion 当前对 UltimateNovel 的核心主张覆盖约 80%：11 个引用仓库中 10 个已纳入 22 项目融合池（KoboldAI-Client 作为底模参考层留底，neuro-book 此前未单独收录）；UltimateNovel 真正独占的只有 NKB（全域结构化知识库）和 SELF-EVOLVE（自我进化引擎）两个模块。经逐项比对，本文档识别出 **5 个真正缺口** 与 **4 个伪缺口**，建议 Phase 1-5 选择性吸收 5 个缺口（neuro-book 轻量后端 / theme_agent 题材分析 / 静态资产与世界线分支 / obsidian-bridge / scheduler.py 日更定时器），**不整体采纳 UltimateNovel 的目录结构与营销话术**——后者 marketing 味较重，且其 NKB 八大库与 SELF-EVOLVE 六大机制在 novel-fusion 8 层栈下可被 L2 Memory + L5 Quality Gate + L7 Skill Pack 重新切分，无需另起炉灶。

## §1 UltimateNovel 主张概览

UltimateNovel 在 `D:\下载\UltimateNovel 终极AI小说系统｜完整定稿方案（含全部开源仓库溯源）.md` 中提出融合 11 个 GitHub 仓库（AI_NovelGenerator / webnovel-writer / InkOS / oh-story-claudecode / xt-webnovel-writing / Long-Novel-GPT / gpt-author / NovelForge / Author / KoboldAI-Client / neuro-book），并独创新增 2 个模块：**NKB**（八大知识库：世界观/人物/势力/功法/伏笔/素材/进化 BUG/外部参考）与 **SELF-EVOLVE**（六机制：8 维评分复盘/错误沉淀/Prompt 迭代/文风自适应/影子测试/世界观补全）。其四层架构为「强约束设定底层 + NKB+动态记忆双库 + 六 Agent 流水线 + 云端/本地双推理引擎」，并主张「唯一同时拥有 NKB+分层记忆+多 Agent+自我进化」「唯一百万字稳定」「唯一兼顾小白界面+工业化量产+本地离线」三大独家卖点。

## §2 对照表

| UltimateNovel 主张 | novel-fusion 现状 | 缺口 | 处理建议 |
|---|---|---|---|
| 百万字分层记忆（webnovel-writer） | L2 Memory 5 类存储 + Foreshadow Ledger（planted→building→paid） | 无 | 伪缺口（§4.1） |
| 多 Agent 分工（InkOS 10-agent） | L4 Agent Pool 10 角色 + 3 融合特有角色（SlopJudge / CanonGuard / ParallelProseCritic） | 部分 | 伪缺口（§4.3） |
| 7 大真相锁定文件（InkOS） | L2 Markdown Canon + claude-novel-workflow Canon 文件族 | 无 | 已覆盖 |
| 题材爆款分析（oh-story-claudecode） | 未单独抽取 agent；仅作为扫榜/拆文方法论存在 | **有** | **真缺口（§3.2）** |
| JSON Schema 强校验（NovelForge） | L5 8 维接受门 + `fusion-manifest.schema.md` | 无 | 已覆盖 |
| 极简本地 Markdown 后端（neuro-book） | L6 仅 Tiptap + Monaco；未提供 markdown-only fallback | **有** | **真缺口（§3.1）** |
| 静态资产 + 世界线分支 | L2 仅 5 类动态存储；无版本快照/世界线分支 | **有** | **真缺口（§3.3）** |
| Obsidian 双向双链（NovelForge） | L7 未实现 external vault sync | **有** | **真缺口（§3.4）** |
| 自动日更定时连载 | L8 仅覆盖 LaTeX/EPUB/TTS/封面；缺 scheduler.py | **有** | **真缺口（§3.5）** |
| 极低 Token 60% 节省（Long-Novel-GPT） | L3 workflow-engine 未落地 compression 子模块 | 部分 | 伪缺口（§4.2） |
| 本地 Ollama 离线（KoboldAI） | L1 llm-adapter 已含 ollama provider（cheap 档） | 无 | 已覆盖 |
| 自我进化引擎 | L5 Quality Gate + 父仓 ADR-018 SkillOpt trainer | 部分 | 伪缺口（§4.3） |

## §3 5 个真正缺口

### 3.1 neuro-book（L6 markdown-only backend）

- **来源项目**：neuro-book（社区轻量项目，无公开 GitHub 主页）
- **现状缺口**：novel-fusion L6 仅有 Tiptap + Monaco 两形态，缺 markdown-only fallback；用户在受限环境（CI / 纯文本编辑器 / 服务器部署）下无降级路径
- **落地 Layer**：L6 Presentation / Editor → 新增 `markdown_backend.py` 子模块
- **实施成本**：低（1 周，参考 `claude-novel-workflow` 的纯 MD 渲染约定）
- **风险**：低；与 L6 既有 Tiptap 形态并行，不破坏主线
- **决策**：**采纳**。Phase 1 完成 L1/L2/L3 后立即启动，作为 L6 的「第三条腿」

### 3.2 theme_agent（L4 Agent pool, webnovel hot-topic analysis）

- **来源项目**：oh-story-claudecode（worldwonderer, 3.6k★）+ UltimateNovel 自研扩展
- **现状缺口**：novel-fusion L4 10-agent 池已含 Planner / Composer / Architect 等，但**缺专门的题材策划 Agent**——扫榜数据、爆款节奏定位、爽点解析目前仅作为方法论散落在 §2.3 横切中
- **落地 Layer**：L4 Agent Pool → 新增第 11 角色 `theme_agent`
- **实施成本**：中（2 周，需接外部榜单数据源；UltimateNovel 路径仅参考设计）
- **风险**：中；榜单爬取有反爬与平台协议风险，须评估各站点 TOS
- **决策**：**采纳**。Phase 2 实施，与 SlopJudge / CanonGuard / ParallelProseCritic 三融合特有角色并列

### 3.3 静态资产 + 世界线分支（L2 Memory 扩展）

- **来源项目**：UltimateNovel NKB 八大库（世界观/人物/势力/功法/伏笔/素材/进化 BUG/外部参考）+ NovelForge Obsidian 双向联动
- **现状缺口**：novel-fusion L2 仅 5 类动态存储（JSON State / SQLite TS / Markdown Canon / Vector Store / Foreshadow Ledger），**缺静态资产沉淀与世界线分支机制**——UltimateNovel NKB 主张的「修改一处、全书自动校验冲突」需要 git-like 分支抽象
- **落地 Layer**：L2 Memory → 新增 `static_assets.py`（8 类静态资产）+ `worldline.py`（分支管理）
- **实施成本**：中-高（3 周；分支合并算法是核心难点）
- **风险**：中；分支合并可能与 `atomic_write` 的不对称边界冲突，需先扩展 L2 5 类存储语义
- **决策**：**采纳**。Phase 3 实施，作为 L2 的扩展而非替代——避免与既有 Foreshadow Ledger 重复

### 3.4 obsidian-bridge（L7 Skill pack, external vault sync）

- **来源项目**：NovelForge（RhythmicWave, 982★）的 Obsidian 双向双链 + UltimateNovel `kb_obsidian_sync.py`
- **现状缺口**：novel-fusion L7 Skill Pack 框架已就绪（webnovel-writer + InkOS + novelforge-agent + Author），但**未实现与外部 Obsidian vault 的双向同步**——作者常用 Obsidian 管理素材与设定，本地写作系统需双向链接
- **落地 Layer**：L7 Skill / Plugin Layer → 新增 `obsidian-bridge` skill pack
- **实施成本**：低-中（2 周；Obsidian 已有 Dataview / Templater 插件 API）
- **风险**：低；纯单向读 + 单向写足够避免冲突；双向冲突合并留 Phase 6+ 迭代
- **决策**：**采纳**。Phase 4 实施，作为 L7 首个 external-vsync 范例

### 3.5 scheduler.py（L8 Publishing, cron-based daily updates）

- **来源项目**：UltimateNovel `backend/core/scheduler.py`（自研）
- **现状缺口**：novel-fusion L8 Publishing Pipeline 仅覆盖 LaTeX / EPUB / TTS / 封面 / 落地页生成器，**缺定时连载调度**——网文平台的「每日 0 点自动更新」需求无落地路径
- **落地 Layer**：L8 Publishing → 新增 `scheduler.py`（cron 解析 + 任务队列 + 重试）
- **实施成本**：低（1 周；可复用 Python `croniter` + APScheduler）
- **风险**：低；本地 cron 不影响 V1.1 baseline
- **决策**：**采纳**。Phase 5 实施，作为 L8 出版流水线的「自动化收尾」

## §4 4 个伪缺口

下列 UltimateNovel 主张看似 novel-fusion 未覆盖，实则已通过其他 Layer 或既有项目达成。**避免重复造轮子**：

- **§4.1「唯一百万字不崩」**：webnovel-writer 已在 §0 输入中标注为 ★★★★，其人物状态快照 + 全文一致性自检机制已被 novel-fusion L2 Memory 的 Foreshadow Ledger 继承（planted→building→paid→overdue 生命周期见 `./novel-fusion-design.md` §L2）。novel-fusion 无需再自建一套等价机制。
- **§4.2「极低 Token 60% 节省」**：Long-Novel-GPT 的层级低 Token 算法是 §0 输入项目之一（★☆），其压缩思想已被 L3 workflow-engine 吸收并落入 `./adr/0002-novel-fusion-phase1-implementation.md` §2 的 `compression` 子模块设计（沿用父仓 ADR-003 + webnovel-writer）。Phase 1 L3 落地时一并实现，**无需单独建 compress_engine.py**。
- **§4.3「唯一同时拥有 NKB + 分层记忆 + Agent + 自进化」**：novel-fusion 8 层栈已天然包含这四要素——L2 = 分层记忆，L4 = Agent Pool，L5/L7 = 自我进化（结合父仓 ADR-018 SkillOpt trainer 实现）。UltimateNovel 的 SELF-EVOLVE 六机制可被 L5 Quality Gate（8 维评分）+ L7 Skill Pack（Prompt 迭代）+ 父仓 SkillOpt trainer（影子测试）三处拼装完成，**无需独立的 `evolution_engine/` 目录**。
- **§4.4「唯一兼顾小白界面 + 工业化量产 + 本地离线」**：novel-fusion §2.2 四个适配面（Web 单体 / 单二进制 CLI / Electron 桌面 / Skill Pack）+ L1 llm-adapter 已支持 5 类 provider（MiniMax / OpenAI / Claude / Qwen / Ollama / stub）。Web 适配面对应小白，单二进制 + Skill Pack 对应工业化量产，Ollama provider 对应本地离线——**UltimateNovel 主张的「唯一」并不成立**。

## §5 novel-fusion 独有（reverse-mention）

UltimateNovel 完全未提及、但 novel-fusion 已落地的关键能力：

- **Fusion Manifest Schema**（`./fusion-manifest.schema.md`）：每个融合模块带 `lineage: [project_id, ...]` 字段，UltimateNovel 仅有「借鉴吸收」散文式描述，缺结构化追溯
- **LICENSE 核实**（`./license-audit.md`）：Phase 0 强制完成 22 项目许可证审计（AGPL-3.0 / MIT / 无 LICENSE 三档分类），UltimateNovel 仅在尾部列出 11 仓库链接，未处理 AGPL 污染与无 LICENSE 项目（如 xt-webnovel-writing）
- **rules.json patch**（`./rules-json-patch/README.md`）：所有阈值从父仓 `.claude/rules.json` 注入，零硬编码——UltimateNovel 目录结构中所有 `*.py` 均为硬编码阈值
- **2 轮 audit**：novel-fusion 走父仓 ADR-009 factory mounting 流程，executor + auditor 双角色独立审计；UltimateNovel 仅单层 `audit_agent.py`
- **9 决策材料**：novel-fusion 配套 ADR-0001 + ADR-0002 + 主设计 + LICENSE 审计 + Manifest Schema + AI-tic 规则表 + 时序图 + rules.json patch + 风险评估 9 份结构化决策材料；UltimateNovel 仅 1 份「完整定稿方案」散文

## §6 吸收时间表

| Phase | 时长 | 吸收内容 | 落地层 | 来源 |
|---|---|---|---|---|
| Phase 1 完成后 | +1 周 | neuro-book markdown backend | L6 | neuro-book |
| Phase 2 | 2 周 | theme_agent（题材策划） | L4 | oh-story-claudecode + UltimateNovel |
| Phase 3 | 3 周 | 静态资产 8 类 + 世界线分支 | L2 | UltimateNovel NKB + NovelForge |
| Phase 4 | 2 周 | obsidian-bridge skill pack | L7 | NovelForge + UltimateNovel `kb_obsidian_sync.py` |
| Phase 5 | 1 周 | scheduler.py（cron 日更） | L8 | UltimateNovel `backend/core/scheduler.py` |
| **合计** | **9 周** | 5 个真缺口吸收 | — | — |

Phase 1-5 主线工期不变（22 周），5 个缺口以「附加工时」形式分摊到对应 sprint 尾段。

## §7 决策依据

不整体采纳 UltimateNovel 的三个核心理由：

- **Marketing 风险**：UltimateNovel 全文充斥「唯一」「全网最全」「碾压所有开源」等营销话术，且文档自注「（注：部分内容可能由 AI 生成）」。若直接采纳其目录结构与 slogan，会把 novel-fusion 从「严肃工程融合」降格为「开源聚合营销项目」，损害 22 来源项目原作者的署名质量。
- **License 风险**：UltimateNovel 声称「借鉴吸收」11 仓库，但未区分「设计参考」「代码片段」「全文件复用」三档；xt-webnovel-writing 根本无 LICENSE（README 默认 All Rights Reserved），若直接 fork 代码将面临法律纠纷。novel-fusion 通过 `./license-audit.md` 三档分类 + Phase 0 决策圈核实，已规避此风险。
- **已重复造轮子**：UltimateNovel 自研的 `evolution_engine/`（六机制）与 `knowledge_base/`（八大库）在 novel-fusion 8 层栈下可被 L2/L4/L5/L7 拆解吸收，无需新建目录。例如 SELF-EVOLVE 的「8 维评分」= L5 novelforge-agent 8-dim review；「Prompt 迭代」= L7 Skill Pack `skill.invoke()`；「影子测试」= 父仓 ADR-018 SkillOpt trainer；「错误沉淀」= L2 `追踪/threads.json` Foreshadow Ledger。强行合并会引入与 8 层栈正交的「第 9 层」，破坏单规则源约定。

## §8 引用

- novel-fusion 主设计：`./novel-fusion-design.md`（22 项目融合 + 8 层栈 + 4 适配面）
- novel-fusion ADR-0001：`./adr/0001-novel-fusion-architecture.md`
- novel-fusion ADR-0002：`./adr/0002-novel-fusion-phase1-implementation.md`
- novel-fusion LICENSE 审计：`./license-audit.md`
- novel-fusion Manifest Schema：`./fusion-manifest.schema.md`
- novel-fusion AI-tic 规则表：`./ai-tic-unified-rule-table.md`
- novel-fusion 时序图：`./diagrams/sequence-diagrams.md`
- novel-fusion rules.json patch：`./rules-json-patch/README.md`
- UltimateNovel 原文：`D:\下载\UltimateNovel 终极AI小说系统｜完整定稿方案（含全部开源仓库溯源）.md`
- UltimateNovel 引用的 11 仓库地址见原文第一至第十一节

---

> **作者注**：本文档作为 novel-fusion Phase 1-5 实施的「外部参考决策包」，不替代 ADR-0001 / ADR-0002 的实施设计。所有「采纳」结论需在 V1.2 决策圈评审 5 个真缺口时再行核实 LICENSE 风险与工时估算。