# ADR-0096: Open Design 借鉴 — 三轴内容分离 + 风格契约 + 反俗套检测

**状态:** 已批准 — 按推荐决策落地
**决策:** 2026-07-07 · 三轴严格分离 + WRITING.md 放顶层 + craft 独立管理
**日期:** 2026-07-07
**驱动来源:** `D:\5- 项目\000-Nico\02插件\open-design-main` 深度调研
**影响范围:** `packages/skill-pack/`, `packages/quality-gate/`, `packages/agent-pool/`, 文档
**版本:** V1.2 (规划)

---

## 1. 问题背景

Novel-fusion V2.8 已完成 billing + telemetry + SOC2，当前 41/43 acceptance gates 通过。V1.2 是下一个规划窗口。

通过对 [Open Design](https://github.com/op7418/open-design) (v0.11.0, Apache-2.0) 的全量调研，发现以下差距：

| 维度 | Open Design | Novel-fusion 现状 | 严重度 |
|------|------------|-------------------|--------|
| 内容轴分离 | Skill × Design System × Craft 三轴正交 | Skill + genre/voice 扁平混合 | 高 |
| 风格契约 | `DESIGN.md` 9段 Schema，可注入 LLM | 无正式风格锚点文档 | 高 |
| 反 AI 俗套 | 7 卡片罪 P0/P1/P2 可自动检测 | 无等效检测 | 高 |
| 技能输入 UI | Typed form + live sliders | 纯自由文本 | 中 |
| 批评迭代 | Critique Theater + Devloop 自动重试 | 线性单向状态机 | 低 |

---

## 2. 核心设计：三轴内容分离

### 2.1 架构映射

```
Open Design                    Novel-fusion
─────────────────────────────────────────────────────────
SKILL.md (artifact shape)      Skill (narrative structure)
  od.mode: prototype|deck        skill.genre: three-act|hero-journey|nonlinear
  od.inputs/parameters           skill.inputs/parameters

DESIGN.md (brand, 9 sections)   WRITING.md (voice, 9 sections)
  Visual Theme & Atmosphere       Voice & Prose Rhythm
  Color Palette                   Sentence Architecture
  Typography Rules                Dialogue & Attribution
  ...                             Pacing & Tension
                                  Sensory & Physical Detail
                                  Interiority
                                  Narrative Distance
                                  Do's and Don'ts
                                  Agent Writing Guide

craft/*.md (universal)          craft/*.md (universal prose)
  typography                      dialogue-attribution
  color                           pacing
  anti-ai-slop                    sentence-variation
  accessibility                   pov-consistency
  ...                             anti-ai-slop-prose
```

### 2.2 新增目录结构

```
novel-fusion/
├── writing-systems/                    # 新增 · 等效于 design-systems/
│   ├── README.md
│   ├── default/WRITING.md              # 默认风格（中性叙事）
│   ├── cormac-mccarthy/WRITING.md
│   ├── ernest-hemingway/WRITING.md
│   ├── ursula-le-guin/WRITING.md
│   ├── 硬科幻/WRITING.md
│   ├── 哥特文学/WRITING.md
│   └── 类型风格/
│       ├── 三幕式/WRITING.md
│       └── 英雄之旅/WRITING.md
│
├── craft/                              # 新增 · 等效于 craft/
│   ├── README.md
│   ├── anti-ai-slop-prose.md           # 小说版反俗套（核心）
│   ├── dialogue-attribution.md         # 对话标签规则
│   ├── pacing.md                       # 节奏控制
│   ├── sentence-variation.md           # 句式变化
│   ├── pov-consistency.md              # POV 一致性
│   └── interiority.md                  # 内心描写
│
└── packages/skill-pack/
    └── references/                     # 重构为 skill 文件夹
        ├── skills/                     # 叙事结构技能
        │   ├── three-act/
        │   │   └── SKILL.md
        │   ├── hero-journey/
        │   │   └── SKILL.md
        │   └── non-linear/
        │       └── SKILL.md
        └── writing-systems/            # 软链接到顶层 writing-systems/
```

---

## 3. WRITING.md Schema（9段式）

### 3.1 完整 Schema

```markdown
# <Author/Genre/风格名称>

> Category: <Creative & Artistic | Genre Fiction | Literary Fiction>
> 此风格的核心特征一句话描述

## 1. Voice & Prose Rhythm

<描述 narrator 的声音特征：是第一人称亲密？是全知俯视？是冷峻零度？句子的平均长度偏好？使用复合句还是短句为主？>

- **Narrative distance:** <close / medium / distant / omniscient>
- **Sentence rhythm:** <varied / terse / flowing / fragmented>
- **Tone:** <objective / lyrical / dark / playful / clinical>

## 2. Sentence Architecture

<句子构建偏好：松散句、掉尾句、简短陈述句的比例；修辞手法偏好（隐喻、明喻、省略、并列）；标点使用习惯（分号、冒号、破折号）>

## 3. Dialogue & Attribution

<对话风格：是揭示性独白？直接引语？内心独白？对话标签的使用频率？是否使用方言、口音？是否省略标签？>

- **Dialogue type:** <direct / indirect / interior monologue / mixed>
- **Tag frequency:** <always / minimal / never>
- **Speech patterns:** <formal / colloquial / dialect / none>

## 4. Pacing & Tension

<章节节奏：长慢镜头描写 vs 快节奏对话；高潮前后的密度变化；场景切换频率；时间线处理方式>

- **Scene pacing:** <expansive / compressed / alternating>
- **Chapter rhythm:** <long + slow / short + punchy / varied>
- **Time treatment:** <chronological / non-linear / layered>

## 5. Sensory & Physical Detail

<感官细节密度：视觉为主？触觉/嗅觉/听觉？身体感受？环境描写的粒度；是否使用色彩词；自然意象频率>

- **Sensory focus:** <visual / tactile / olfactory / mixed>
- **Physical anchoring:** <high / medium / minimal>
- **Environment detail:** <atmospheric / sparse / absent>

## 6. Interiority & Interior Monologue

<内心描写：是否允许内心独白？自由间接话语比例；心理时间 vs 物理时间；情感描写的显隐>

- **Interiority depth:** <deep / surface / none>
- **Free indirect:** <frequent / occasional / rare>
- **Emotional explicitness:** <explicit / show-through-action / withheld>

## 7. Narrative Distance

<叙事距离：读者与角色的心理距离；作者声音的显隐；是否使用反讽；元叙事元素>

- **Distance type:** <close-first / close-third / omniscient / variable>
- **Author voice:** <invisible / slightly-present / intrusive>
- **Irony:** <absent / subtle / overt>

## 8. Do's and Don'ts

**Do:**
- <具体可执行的行为规则，如 "用动作而非形容词表现情感" >
- <...>

**Don't:**
- <具体避免的模式，如 "不用 'was + -ing' 的弱动词结构" >
- <...>

## 9. Agent Writing Guide

<给 AI writer 的具体指令：system prompt 如何注入；哪些是硬约束（绝对不能违反）vs 软指导（尽量遵循）；示例段落>

```
SYSTEM PROMPT FRAGMENT:
你是一个用 <Author> 风格写作的作家。核心规则：
1. [硬约束]
2. [硬约束]
3. [软指导]
```

---

### 3.2 示例：Cormac McCarthy 风格片段

```markdown
# Cormac McCarthy

> Category: Literary Fiction
> Sparse, brutal, biblical prose with minimal punctuation and deep moral ambiguity.

## 1. Voice & Prose Rhythm
- **Narrative distance:** Close third, but emotionally withholding
- **Sentence rhythm:** Terse. Long passages of short declarative sentences.
  Compound sentences rare; when they appear, they carry moral weight.
- **Tone:** Biblical, brutal, morally absolute without judgment

## 2. Sentence Architecture
- No quotation marks around dialogue
- Rare use of adjectives and adverbs
- Commas used sparingly; em-dashes for interruption
- Paragraphs often single-sentence or single-word

## 3. Dialogue & Attribution
- No dialogue tags whatsoever — speaker identified by context or a simple tag before/after
- Dialect rendered phonetically but not stereotyped
- Dialogue carries moral weight; trivial conversation absent

## 4. Pacing & Tension
- Violence is sudden and unadorned
- Long passages of physical description precede sudden action
- Silence is weighted; absence of speech is meaningful

## 5. Sensory & Physical Detail
- Landscape is a character — desert, blood, fire
- Color words rare: red, black, white only
- Body horror present but never gratuitous

## 6. Interiority
- Deep interiority via external action — thoughts shown through what characters do
- No access to characters' feelings directly; readers must infer

## 7. Narrative Distance
- Omniscient narrator who withdraws at key moments
- Moral universe is absolute but never explained
- No ironic distance — events simply are

## 8. Do's and Don'ts
**Do:**
- Use 1–3 word paragraphs for impact
- Let landscape carry emotional weight
- End scenes onimage, not summary

**Don't:**
- Use adverbs (删除所有 -ly 副词)
- Use "was + verb-ing" constructions
- Explain a character's emotions — show through action
- Use quotation marks for speech

## 9. Agent Writing Guide
```

---

## 4. 反 AI 俗套检测（Anti-AI-Slop Prose）

### 4.1 P0 规则（必须修复，等效于 lint 报错）

| # | 规则名称 | 模式 | 检测方式 |
|---|---------|------|---------|
| S01 | 副词堆砌 | 对话标签中出现 `quickly`, `angrily`, `sadly`, `happily` 等 -ly 副词 | 正则：`\bsaids?\s+\w+ly\b` |
| S02 | 弱动词 | `was walking`, `were running`, `had been thinking` | 正则：`\b(was|were|had been|seemed to|appeared to)\s+\w+ing\b` |
| S03 | Filter words | `I saw that`, `I heard him say`, `I noticed`, `I realized` 直接接感知内容 | 词表匹配 + 位置检测 |
| S04 | 套路反应 | `heart sank`, `eyes widened`, `blood boiled`, `time stood still` | 词组哈希匹配 |
| S05 | 说明而非展示 | `He was angry`, `She felt scared` 直接情感陈述 | 情感词 + be-动词共现检测 |
| S06 | 无锚点情感 | 抽象情感词（sadness, fear, joy）无感官细节支撑 | 情感词密度 + 感官词密度对比 |
| S07 | 机械连接 | 连续 3 段以上以 `Then`/`After that`/`Next` 开头 | 行首词统计 |

### 4.2 P1 规则（应该修复，warning）

| # | 规则名称 | 描述 |
|---|---------|------|
| S08 | 副词密度 | 全章 -ly 副词占比超过 5% |
| S09 | 句式单一 | 连续 10 句以上无句型变化（简单句/复合句比例失衡） |
| S10 | 对话标签单调 | 超过 60% 的对话标签只有 "said" |
| S11 | 介词短语堆砌 | 超过 3 层嵌套的介词短语 |

### 4.3 P2 规则（建议修复，info）

| # | 规则名称 | 描述 |
|---|---------|------|
| S12 | 被动语态滥用 | 被动语态占比超过 15% |
| S13 | 抽象名词过多 | 概念性名词（concept, idea, feeling）密度过高 |
| S14 | 章节等长 | 所有章节长度标准差小于 5% |

---

## 5. 技能输入 Schema（SKILL.md OD 兼容扩展）

```yaml
---
name: three-act-structure
zh_name: "三幕式结构"
description: |
  Classic three-act narrative structure: Setup · Confrontation · Resolution.
  Trigger keywords: 三幕式, three act, classic structure.
novel:
  mode: structure                   # structure | voice | craft
  inputs:
    - name: genre
      type: enum
      values: [literary, sci-fi, fantasy, thriller, romance]
      default: literary
    - name: protagonist_count
      type: integer
      default: 1
      min: 1
      max: 5
    - name: has_subplot
      type: boolean
      default: false
    - name: target_length
      type: enum
      values: [short-story, novella, novel, epic]
      default: novel
  parameters:
    - name: tension_curve
      type: curve
      default: "pyramid"            # pyramid | rising | episodic | double
      range: [pyramid, rising, episodic, double]
    - name: chapter_count
      type: integer
      default: 20
      min: 3
      max: 100
  craft:
    requires: [dialogue-attribution, pacing, anti-ai-slop-prose]
  writing_system:
    requires: false
---
```

---

## 6. Web UI 汲取（Open Design → Novel-fusion）

### 6.1 Iframe Keep-Alive Pool（来自 `IframeKeepAlivePool.tsx`）

**Open Design 问题：** 每次切换文件预览都销毁重建 iframe，白屏闪动，资源浪费。

**解决方案：** 维护 5 个 iframe 的 LRU 池，park 到 off-screen div，切换时直接 attach，不销毁重建。

**Novel-fusion 迁移：**

```typescript
// packages/web-monolith/frontend/src/components/Preview/PreviewIframePool.vue
// 等效实现：
// - key = `${projectId}\0${fileName}`（null separator 防止路径冲突）
// - DEFAULT_POOL_SIZE = 3（novel-fusion 文件切换频率低于 Open Design）
// - LRU 驱逐策略：inactive 条目仅
// - syncIframeProps diff 算法：只更新实际变化的属性
```

**文件：** `packages/web-monolith/frontend/src/components/Preview/PreviewIframePool.vue`

### 6.2 WritingSystemPicker 双栏 + Live Preview（来自 `DesignSystemPicker.tsx`）

**Open Design：** 左侧可搜索 listbox，右侧实时 iframe srcDoc 预览，悬停即预览，点击选中。Anchor 向上展开防止贴底。

**Novel-fusion 迁移：**

```
┌──────────────────────────────────────────────────────────────┐
│  选择写作风格                                          [×]   │
├─────────────────────────┬────────────────────────────────────┤
│  [🔍 搜索风格...]       │  实时预览面板                       │
│                         │                                    │
│  ▼ 文学风格             │  她站在窗前，看着                    │
│    ○ Cormac McCarthy   │  窗外的雨。                         │
│    ○ Ernest Hemingway  │  雨滴顺着玻璃滑落，                 │
│    ○ Ursula Le Guin    │  像某种无声的倒计时。               │
│                         │                                    │
│  ▼ 类型小说             │  [Voice: 冷峻零度叙事]              │
│    ○ 硬科幻            │  [Sentence: 短句为主，无引号对话]   │
│    ○ 哥特文学          │                                    │
│                         │                                    │
│  ○ 不指定风格           │                                    │
├─────────────────────────┴────────────────────────────────────┤
│                              [取消]  [确认选择]               │
└──────────────────────────────────────────────────────────────┘
```

**实现要点：**
- 预览面板用选中 WRITING.md 的 `Voice & Prose Rhythm` + `Sentence Architecture` 实时渲染一个示例段落
- 悬停 listbox 条目时预览同步更新（无需点击）
- 搜索框实时过滤，支持中文和英文名称
- 确认后写入 `project.writing_system_id`，后续生成时注入 LLM system prompt

**文件：** `packages/web-monolith/frontend/src/components/WritingSystem/WritingSystemPicker.vue`

### 6.3 Direction Cards 风格方向选择器（来自 `QuestionForm.tsx` direction-cards）

**Open Design：** 渲染富卡片，带字体示例、色板、情绪描述。用户视觉化选择而非阅读标签。

**Novel-fusion 等效：** 用于项目初始化时的"风格方向"选择。

```
┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐
│  Cormac McCarthy│  │    Hemingway    │  │   Ursula Le Guin│
│   冷峻零度叙事   │  │   简洁硬朗      │  │   诗意自然主义   │
│  [字体预览]     │  │  [字体预览]     │  │  [字体预览]      │
│  ░░░░░░░░░░░   │  │  ░░░░░░░░░░░   │  │  ░░░░░░░░░░░   │
└─────────────────┘  └─────────────────┘  └─────────────────┘
```

**文件：** `packages/web-monolith/frontend/src/components/WritingSystem/DirectionCards.vue`

### 6.4 状态管理简化（评估项，非必须实施）

**Open Design：** 无 Pinia/Zustand/Redux。localStorage 单源 blob + daemon HTTP 同步 + React Context。

**Novel-fusion 现状：** Pinia store 若干 + localStorage 若干 + 后端 API 若干，三套状态来源。

**评估方向：** 是否可以合并为单向数据流：
- **持久层：** localStorage（用户偏好、项目配置）
- **Authoritative 层：** 后端 API（项目数据、生成状态）
- **View 层：** Pinia（只负责从上述两层拉取、组合、触发更新）

---

## 7. 实施计划

### 7.1 阶段划分

```
V1.2 后端奠基（7月底）
├── 7.1.1 新增 writing-systems/default/WRITING.md（默认风格）
├── 7.1.2 新增 writing-systems/cormac-mccarthy/WRITING.md
├── 7.1.3 新增 writing-systems/ernest-hemingway/WRITING.md
├── 7.1.4 新增 craft/anti-ai-slop-prose.md（7条P0规则）
├── 7.1.5 quality-gate 新增 7 条 prose-style 检查器（S01-S07）
└── 7.1.6 文档：writing-style-schema.md

V1.3 中台建设（8月中）
├── 7.2.1 扩展 writing-systems 到 5-8 个风格
├── 7.2.2 craft/ 新增 3-5 个 universal prose rules
├── 7.2.3 skill-pack references/ 重构为三轴目录结构
├── 7.2.4 SKILL.md 增加 novel.inputs/parameters 支持
└── 7.2.5 新增 .novel-fusion/rules.json（craft 独立规则源）

V1.4 前端实现（8月底）
├── 7.3.1 PreviewIframePool.vue（iframe 池化）
├── 7.3.2 WritingSystemPicker.vue（双栏 + live preview）
├── 7.3.3 DirectionCards.vue（风格方向卡片）
├── 7.3.4 风格选择器后端 API（GET /writing-systems, PUT /projects/:id/writing-system）
├── 7.3.5 状态机改造：critique 打回 → devloop
└── 7.3.6 状态管理简化评估（可选）
```

### 7.2 任务依赖关系

```
7.1.1 ──┬── 7.1.2 ── 7.1.3 ──┐
        │                      │
        └── 7.1.4 ──┬── 7.1.5 │── 7.1.6
                   │
                   └── 7.2.1 ── 7.2.2 ── 7.2.3 ── 7.2.4 ── 7.2.5
                                                          │
                           7.3.1 ── 7.3.2 ── 7.3.3 ────┘
                           7.3.4 ─────────────────────────┘
                           7.3.5 ─────────────────────────┘
                           7.3.6 (独立评估)
```

### 依赖关系

```
6.1 ──┬── 6.2 ── 6.3 ──┐
      │                 │
      └── 6.4 ──┬── 6.5 │── 6.6
                │
                └── 6.7 ── 6.8 ── 6.9 ── 6.10 ── 6.11 ── 6.12 ── 6.13
```

---

## 8. 关键决策点

### 决策点 A：三轴 vs 两轴混合

**选项 A（推荐）：** 严格三轴分离
- `skills/` = 叙事结构（与品牌无关）
- `writing-systems/` = 风格契约（LLM 可注入）
- `craft/` = 通用写作规则

**选项 B：** 两轴混合（当前 skill-pack 近似如此）
- `skills/` = 结构 + 风格 + 规则全部混合
- 简单但无法复用风格契约

→ **推荐 A**：长期可维护性更好，风格契约可独立演进。

### 决策点 B：WRITING.md Schema 位置

**选项 A：** `novel-fusion/writing-systems/`（顶层，与 design-systems 平行）
**选项 B：** `packages/skill-pack/writing-systems/`（包内）

→ **推荐 A**：风格契约是项目级资产，不属于单个 Python 包。

### 决策点 C：craft/ 与 skill-evolution-studio 的边界

Skill-evolution-studio 的 `.claude/rules.json` 是其自身 rules 的单一来源。Novel-fusion 的 craft rules 是否也写入 `rules.json`？

→ **推荐**：Novel-fusion 的 craft rules 独立管理，写入 `novel-fusion/.novel-fusion/rules.json`。理由：novel-fusion 是独立部署的 repo，不应强耦合 skill-evolution-studio 的 rule 格式。

---

## 9. 测试策略

### 单元测试

```bash
# 风格契约 Schema 验证
pytest tests/test_writing_system_schema.py -v

# 反俗套检测
pytest tests/test_anti_ai_slop.py -v

# 技能输入解析
pytest tests/test_skill_inputs.py -v
```

### 集成测试

```bash
# 完整写作流程：三轴注入 → 生成 → 检测
pytest tests/integration/test_three_axis_writing_flow.py -v
```

### Golden Fixture

```bash
# 使用 Cormac McCarthy 风格生成测试段落
pytest tests/fixtures/cormac_mccarthy_golden.md
```

---

## 10. 风险与缓解

| 风险 | 影响 | 缓解 |
|------|------|------|
| 三轴分离后 skill-pack 破坏性重构 | 高 | V1.2 第一个 commit 即做目录重组，CI 验证 41/43 gates 不降 |
| WRITING.md Schema 过于复杂作者不填写 | 中 | 提供 generator skill 从 sample text 自动生成 WRITING.md |
| 反俗套检测误报高 | 中 | P0 规则必须人工确认样本召回率 > 80% 才合入 |
| 与 skill-evolution-studio 的 rule 格式分化 | 低 | V1.2 后考虑统一 rule 格式 ADR |

---

## 11. 影响范围

| 文件/目录 | 变更类型 | 阶段 |
|-----------|---------|------|
| `novel-fusion/writing-systems/` | 新增 | V1.2 |
| `novel-fusion/craft/` | 新增 | V1.2 |
| `packages/skill-pack/references/` | 重构 | V1.3 |
| `packages/quality-gate/src/` | 扩展（S01-S07） | V1.2 |
| `docs/writing-style-schema.md` | 新增 | V1.2 |
| `.novel-fusion/rules.json` | 新增 | V1.3 |
| `packages/web-monolith/frontend/src/components/Preview/PreviewIframePool.vue` | 新增 | V1.4 |
| `packages/web-monolith/frontend/src/components/WritingSystem/WritingSystemPicker.vue` | 新增 | V1.4 |
| `packages/web-monolith/frontend/src/components/WritingSystem/DirectionCards.vue` | 新增 | V1.4 |
| `packages/web-monolith/src/web_monolith/routes/writing_systems.py` | 新增 API | V1.4 |
| `docs/adr/0096-open-design-absorption.md` | 新增（本文件） | — |

**不涉及：** `workflow-engine/` 核心状态转换逻辑、`agent-pool/` 角色调度逻辑、`web-monolith/` 现有 API 结构（仅扩展，不重构）
