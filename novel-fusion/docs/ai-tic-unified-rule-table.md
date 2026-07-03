# AI-Tell 统一规则表 — novel-fusion

> **版本**: v1.0-draft
> **日期**: 2026-07-03
> **作者**: skill-evolution-fusion（受 orchestrator 调度）
> **目的**: 把 novelforge-agent(15) + xt-webnovel-writing(25) + autonovel(ANTI-SLOP) 三套去 AI-tell 规则表合并为单一规则库,作为 L5 质量门 + L7 去 AI 味 skill 的统一数据源
> **配套**: `../license-audit.md` 决定哪些规则可借鉴;同目录 `../fusion-manifest.schema.md` 规则 #1 中 `ai-tic-caps` 维度引用本表

> **注**: 本文档已从父仓 skill-evolution-studio 归档到 novel-fusion 框架仓的 `docs/ai-tic-unified-rule-table.md`。所有相对路径已重写。

---

## §0 TL;DR

| 指标 | 值 |
|---|---|
| 来源声称规则数 | novelforge 15 + xt 25 + autonovel ~27 = **~67** |
| 实际提取规则簇 | novelforge 15 + xt 25 + autonovel 27 = **67** |
| 统一保留行数 | **62** (含 2 行 INFO 遥测) / **60** (剔除冗余) / 严格精简可压至 58(本表保留 62) |
| 跨源合并规则 | 21 (3 源) + 14 (xt 独有) + 18 (autonovel 独有) + 3 (V1.3 新增) |
| 严重度分布 | **HARD 26 (42%) / SOFT 34 (55%) / INFO 2 (3%)** |
| 类别数 | 8 (vocabulary.slop / pacing.rhythm / structure.cliché / dialogue.formulaic / metaphor.overuse / emotion.show-vs-tell / world.flatness / character.soullessness) |
| **3 源重叠最强领域** | show-vs-tell / 节奏 / 词汇 slop |
| **xt 独有最强领域** | 世界/角色/情节 metalevel(M/N/O/D-2/D-3/E-扩展/Q) |
| 覆盖率缺口 | 7 项(详见 §5,3 项 V1.3 W2 已闭合) |

---

## §1 来源覆盖摘要

| 来源 | 声称数 | 实际数 | 保留 | 合并入现有 | 丢弃 | 备注 |
|---|---|---|---|---|---|---|
| novelforge-agent | 15 | 15 | 9 | 5 | 1 | 1 条并入 `structure.cliché` 集群 |
| xt-webnovel-writing | 25(18+7) | 25(+13 子公理 ≈ 38) | 14 | 8 | 3 | L 是元规则;G+1/R 双轨是 runtime 专属 |
| autonovel | ~27 | 27(规则簇) | 18 | 8 | 1 | AI-detection-signal 是元信息 |
| **合计** | **~67** | — | **41 主 + 12 遥测** | **21** | **5** | — |

> 注: autonovel 的 ANTI-SLOP.md + ANTI-PATTERNS.md + CRAFT.md 共含 ~57 细粒度条目,但聚类为 27 规则簇(每个簇覆盖一类问题)。

---

## §2 统一规则表(按严重度排序:HARD → SOFT → INFO,再按 id)

### 2.1 HARD 严重度(26 条,~44%)

| unified_id | category | 规则 | 触发器 | source_catalogs |
|---|---|---|---|---|
| `slop-banned-tier1` | vocabulary.slop | Tier 1 必杀词:`delve, utilize, leverage, facilitate, elucidate, embark, endeavor, encompass, multifaceted, tapestry, paradigm, synergy, holistic, catalyze, juxtapose, nuanced(填充), realm, landscape(隐喻), myriad, plethora, testament` | `\b(delve\|utiliz\|leverag\|facilitat\|elucidat\|embark\|endeavor\|encompass\|multifacet\|tapestry\|paradigm\|synerg\|holistic\|catalyz\|juxtapos\|nuanced\|myriad\|plethora\|testament)\b` | autonovel |
| `filler-phrases-tier3` | vocabulary.slop | Tier 3 填充短语:"It's worth noting", "Importantly", "Furthermore", "Moreover", "In conclusion", "Let's dive into" 等 25 条 | 句首正则或段落首词命中 | autonovel |
| `sycophantic-openings` | vocabulary.slop | 谄媚开场:"Great question!", "That's an excellent point." | 首 200 字符命中 | autonovel |
| `throat-clearing-opening` | vocabulary.slop | 章节开场"宣读"段:"In this article...", "As we all know..." | 首 200 字符命中 | autonovel |
| `sensory-tricolon` | metaphor.overuse | 感官三段式:"He saw A. He heard B. He smelled C." | 3+ 连续单子句各以不同感官动词起手 | novelforge, autonovel, xt |
| `adjective-tricolon` | metaphor.overuse | 形容词三段式:"cold, hard, eternal" | 抽象/氛围三连 adj + 名词 | novelforge, autonovel, xt |
| `simile-pileup` | metaphor.overuse | "as if / like / as though" 同段堆叠 | 段内 2+ 明喻标记 | novelforge, xt |
| `empty-qualifiers` | metaphor.overuse | 空修饰串:"a kind of unspeakable…", "近乎本能的" | `\b(kind\|sort) of (unspeakable\|...)` 或中文"近乎\|几乎…的" 堆叠 | novelforge, xt |
| `epiphany-at-end` | emotion.show-vs-tell | 段末顿悟:"He finally understood." / "原来如此" | 段末句正则命中 | novelforge, autonovel |
| `explainer-narration` | emotion.show-vs-tell | 动作后立即解释心理:动作 → 心理从句 | 连续 2 句模式 | novelforge, autonovel |
| `over-explain` | emotion.show-vs-tell | 头号 AI 模式:情感节拍后紧跟解释段落 | 段落包含 paraphrase 上一节拍 | autonovel, novelforge(隐式) |
| `rhetorical-question-lyric` | structure.cliché | 假深沉反问:"Wasn't it so? / 难道不是吗" | 抽象主语 + 问号 | novelforge, xt |
| `parenthetical-mono-paragraph` | structure.cliché | `(...)` 单独成段做内心独白 | 段落仅含一对括号 | novelforge |
| `restate-summary-close` | structure.cliché | 摘要式抽象收尾:"X. The Y of X. The Z of Y." | 3+ 连续 "X of Y" 名词短语 | novelforge, autonovel |
| `subject-repetition` | pacing.rhythm | 名字盖戳:"Chen Qingyun. Chen Qingyun walked over." | 3+ 连续段以同一专名起手 | novelforge, xt |
| `staccato-single-sentence-chain` | pacing.rhythm | 3+ 连续单句段(单句瀑布) | 单句段占比 > 30% 或连续 ≥ 3 | novelforge, autonovel, xt |
| `antithesis-formula-dialogue` | dialogue.formulaic | "Not X, but Y" 对白套路 | 对白中 `not X,? but Y` 模式 | autonovel, xt |
| `dialogue-as-prose` | dialogue.formulaic | 角色说话像散文:无打断、无未完成句、无犹豫 | 对白 > 15 词且无填充/中断 | autonovel, xt |
| `em-dash-dialogue-fragmenting` | dialogue.formulaic | 对白被破折号切碎:`"—X—Y—"` | 引用对白中 2+ 破折号 | novelforge |
| `world-no-autonomous-life` | world.flatness | 世界无闲笔,每个细节服务 MC;无自主 NPC | 非功能性描述密度 < 20% 或 < 3 个闲笔/章 | xt, autonovel |
| `npc-functional-only` | character.soullessness | 每个 NPC 行为都对 MC,无自主议程 | 100% NPC 对白引用 MC | xt, autonovel |
| `soul-absence` | character.soullessness | 命名角色无灵魂字段/签名癖/无"非功能性"瞬间 | 出现 5+ 次的角色无任何"删之不影响剧情"句 | xt, autonovel |
| `info-dump-manual` | world.flatness | 第 1 章设定说明书段 > 100 词 | 段 > 100 词且无对白、无动作 | autonovel, xt |
| `topic-sentence-machine` | structure.cliché | 4 段同模板(topic→展开→例→收) | 4+ 段落同 4 句角色模式 | autonovel |
| `opening-no-hook` | pacing.rhythm | 章首缺刺点,连续 ≥ 4 段无冲突/意外 | 首 200 字符无"人物关系/动作/物体"意外组合 | xt |
| `metaleak-narrator` | structure.cliché | 元叙事泄漏:"上一章", "本节", "读者" 出现在正文内 | `\b(上一章\|本节\|读者\|上一节)\b` | xt |

### 2.2 SOFT 严重度(34 条,~55%)

| unified_id | category | 规则 | 触发器 | 阈值 | source_catalogs |
|---|---|---|---|---|---|
| `slop-banned-tier2` | vocabulary.slop | Tier 2 必杀词:`robust, comprehensive, seamless, cutting-edge, innovative, streamline, empower, foster, enhance, elevate, optimize, scalable, pivotal, intricate, profound, resonate, underscore, harness, navigate(隐喻), cultivate, bolster, galvanize, cornerstone, game-changer` | 段内 3+ | ≤3/段 | autonovel |
| `not-x-but-y-vocab` | vocabulary.slop | "Not X, but Y" 散文形式(非对白) | 散文(含非引用对白)中匹配 | ≤1/章 | autonovel, novelforge, xt |
| `fiction-cliche-phrases` | vocabulary.slop | 小说俗语:"Eyes widened", "Heart pounded", "piercing eyes", "[hair] spilled/cascaded" | 模式正则 | ≤2/章 | autonovel, novelforge(隐) |
| `em-dash-overall-cap` | vocabulary.slop | 章内破折号总数 | `em_dash_count` | ≤2/章 | novelforge, autonovel |
| `hyper-precision-numbers` | vocabulary.slop | 过度精确数字:"0.5 cm", "62 度" 出现在无仪器场景 | `\d+\.\d+\s*(cm\|mm\|度\|℃)` 或 1 位小数角度 | ≤1/章 | xt |
| `simile-crutch-theway` | metaphor.overuse | "the way X did Y" 明喻拐杖 | `\bthe way\b` | ≤2/章 | autonovel, xt |
| `simile-density-cap` | metaphor.overuse | 每 1k 词明喻密度 | `simile_density_per_1k` | ≤10/1k | xt, autonovel |
| `triadic-listing` | metaphor.overuse | 三项并列 | 3+ 名/动/形片段由 `and` 或句号连 | ≤2/章 | autonovel, novelforge, xt |
| `negative-assertion-repetition` | vocabulary.slop | "did not X" 重复 | `did not \| didn't` 出现 > 1 次同位 | ≤1/章 | autonovel |
| `paragraph-length-uniformity` | pacing.rhythm | 3+ 连续段长度相近(std-dev < 8 chars) | 滑动 3 段 std-dev | 检测后警告 | autonovel, xt |
| `section-break-crutch` | pacing.rhythm | `---` 节奏拐杖 | `---` 数 > 2 且间距 < 500 词 | ≤2/章 | autonovel, xt |
| `repetitive-chapter-endings` | pacing.rhythm | 多章同结构收尾 | 4 章滚动 hash 命中 | 检测后警告 | autonovel, xt |
| `predictable-emotional-arcs` | pacing.rhythm | 情绪节拍按规划顺序到,无意外 | 章内无"情绪早于触发"节拍 | 检测后警告 | autonovel, xt |
| `beat-meter-pacing` | pacing.rhythm | 每段一功能节拍,无闲笔(< 30%) | `idle_paragraph_ratio` | < 0.30 | xt |
| `excitement-chain-too-complete` | pacing.rhythm | 5 章窗口内每个 setup 都 payoff,无中断/拒付 | `paid_off_ratio = 1.0` 且 `denied_count = 0` | 检测后警告 | xt |
| `quality-curve-too-stable` | pacing.rhythm | 章节内质量过于平稳无峰谷 | `paragraph_quality_stddev < 0.3` | 检测后警告 | xt |
| `subject-monotony` | pacing.rhythm | 同一主语(他/她)开 ≥ 40% 段 | top-1 opener 占比 > 0.40 | 检测后警告 | xt, novelforge |
| `reaction-package` | dialogue.formulaic | 反派反应套餐:冷笑 + 眯眼 + 浅笑 | 命名角色反应 token bag 匹配预设 | 检测后警告 | xt |
| `emotion-label-tell` | emotion.show-vs-tell | "[Char] felt [emotion]" / "was [emotion]" | `\b(felt\|was\|seemed)\s+(angry\|sad\|...)` | 检测后警告 | autonovel, novelforge |
| `in-that-moment-stamp` | emotion.show-vs-tell | "In that moment / 这一刻" 时间戳 | 正则命中 | ≤1/章 | novelforge, xt(隐) |
| `sensory-emotion-cliches` | emotion.show-vs-tell | "A sense of [emotion]", "A wave of" | 模式正则 | 检测后警告 | autonovel, novelforge |
| `optimal-solution-choices` | character.soullessness | MC 总选最优/最有意义项 | 选择触发 > 3 且 `non_optimal_pick = 0` | 检测后警告 | xt, autonovel |
| `definition-parade` | world.flatness | 平铺定义:"A is X. A is Y. A is Z." | 3+ 连续句同句法 | 检测后警告 | autonovel, xt |
| `list-abuse` | structure.cliché | 3/5 项列表且结构平行 | markdown 列表 3 或 5 项且语法平行 | 检测后警告 | autonovel, xt |
| `hedge-parade` | structure.cliché | 双重/三重对冲副词 | 2+ 对冲副词在同一句 或 3+ 在同段 | 检测后警告 | autonovel |
| `transition-word-addiction` | structure.cliché | 段首连用 "However/Furthermore/Moreover/Consequently/Nevertheless" | 3+ 连续段段首命中 | 检测后警告 | autonovel, xt |
| `scene-summary-imbalance` | character.soullessness | 70%+ in-scene;summary 仅压缩用 | `in_scene_ratio < 0.70` | 检测后警告 | autonovel |
| `stability-trap` | character.soullessness | MC 章末无变化,3+ 章无不可逆代价 | 章末 char-state-delta == 0 跨 3+ 章 | 检测后警告 | autonovel, xt |
| `near-duplicate-paragraphs` | structure.cliché | 两段轻度改写说同一事 | `max_paragraph_similarity >= 0.88` | 检测后警告 | xt, autonovel |
| `scene-type-mirror` | pacing.rhythm | 连续章用相同场景类型/节拍结构 | 5 章滚动 hash 命中 ≥ 3 | 检测后警告 | xt |
| `dialogue-function-overload` | character.soullessness | 对白在角色间可互换(对换无变化) | 两个角色对白 lexical 重叠 > 0.7 | 检测后警告 | xt, autonovel |
| `pronoun-consistency` | character.soullessness | 角色代词不一致:同一角色在同章内出现 ≥2 次代词变化(他→她 / she→he / 复数→单数),尤其易发于 zh→en 回译或上下文窗口重置后 | 同章代词一致性 regex `pronoun_count(char_id) <= 1` | ≤1 切换/章 | novel-fusion V1.3 §5 |
| `pov.no-mid-chapter-switch` | structure.cliché | POV 中途切换无场景分隔:第一/三人称在段落级(<200 字)直接互换,无 `***` / 场景断行 | 段落级 POV 检测 regex | 0 切换/章 | novel-fusion V1.3 §5 |
| `narrative.moral-ambiguity-required` | character.soullessness | 高潮章(章末 hook_score ≥ 8)必须包含真实道德模糊度:不能全部角色"为大局牺牲""放下执念"等 happy ending,AI 倾向回避真实代价 | regex 反例 + LLM-judge 二审 | 高潮章 100% 必须 | novel-fusion V1.3 §5 |

> 注:`paragraph-length-uniformity` / `quality-curve-too-stable` / `subject-monotony` / `reaction-package` / `emotion-label-tell` / `sensory-emotion-cliches` / `definition-parade` / `hedge-parade` / `transition-word-addiction` / `scene-summary-imbalance` / `stability-trap` / `near-duplicate-paragraphs` / `scene-type-mirror` / `dialogue-function-overload` 这些 SOFT 规则同时起到告警/降级作用,触发后由 L3 workflow 决定是 LLM-judge 复核还是直接 L5 reject。

### 2.3 INFO 严重度(2 条,~4%,仅遥测)

| unified_id | category | 规则 | source_catalogs |
|---|---|---|---|
| `info-precision-over-spec` | vocabulary.slop | 过度精确事实细节(计数/日期/名字)的章内计数 | xt |
| `sentence-length-entropy` | pacing.rhythm | 句长变异系数 CV 过低(章级信息) | autonovel, xt |

---

## §3 按来源逐项审计

### 3.1 novelforge-agent(15 条)
- **#1 Not X, but Y** → 保留为 `not-x-but-y-vocab`(SOFT ≤1/章),3 源
- **#2 In that moment** → 保留为 `in-that-moment-stamp`(SOFT ≤1/章),novelforge 独有 en/zh 双语
- **#3 感官三段式** → 合并入 `sensory-tricolon`(HARD),3 源
- **#4 形容词三段式** → 合并入 `adjective-tricolon`(HARD),3 源
- **#5 段末顿悟** → 保留为 `epiphany-at-end`(HARD),与 autonovel `over-explain` 同源
- **#6 解释者旁白** → 保留为 `explainer-narration`(HARD),与 autonovel 同源
- **#7 收尾总结** → 保留为 `restate-summary-close`(HARD),与 autonovel 同源
- **#8 空修饰** → 保留为 `empty-qualifiers`(HARD),与 xt 同源
- **#9 明喻堆叠** → 合并入 `simile-pileup`(HARD),2 源
- **#10 主语重复** → 保留为 `subject-repetition`(HARD, 名字盖戳),与 xt `subject-monotony`(SOFT)互补
- **#11 反问抒情** → 保留为 `rhetorical-question-lyric`(HARD),3 源中最稀有
- **#12 括号独白段** → 保留为 `parenthetical-mono-paragraph`(HARD),novelforge 独有
- **#13 em-dash 总数** → 合并入 `em-dash-overall-cap`(SOFT),2 源
- **#14 em-dash 对白切碎** → 保留为 `em-dash-dialogue-fragmenting`(HARD),novelforge 独有
- **#15 单句段瀑布** → 合并入 `staccato-single-sentence-chain`(HARD),3 源

### 3.2 xt-webnovel-writing(25 条 + 13 子公理)
- **A 节拍器** → 合并入 `beat-meter-pacing` + `predictable-emotional-arcs`(SOFT),与 autonovel 同源
- **A-补充 章首刺点** → 保留为 `opening-no-hook`(HARD),xt 独有
- **A-补充2 章首入场模板** → 合并入 `scene-type-mirror` + `opening-no-hook`(SOFT/HARD)
- **B 句式复用** → 合并入 `subject-repetition`(HARD) + `subject-monotony`(SOFT),2 源
- **B-补充 词簇复读** → 丢弃(与 autonovel slop tier 1/2 重叠)
- **B-补充2 近重复段** → 保留为 `near-duplicate-paragraphs`(SOFT),2 源
- **B-补充3 比喻密度同构句法** → 合并入 `simile-pileup`(HARD) + `simile-density-cap`(SOFT) + `triadic-listing`(SOFT)
- **B-补充4 感知数值化** → 保留为 `hyper-precision-numbers`(SOFT) + `info-precision-over-spec`(INFO),xt 独有
- **B-扩展 主语/句长熵** → 合并入 `subject-monotony` + `sentence-length-entropy`
- **C 单句段瀑布** → 合并入 `staccato-single-sentence-chain`(HARD),3 源
- **D 信息密度过干净** → 保留为 `world-no-autonomous-life`(HARD),与 autonovel CRAFT §7 同源
- **D-1 闲笔密度** → 合并入 `world-no-autonomous-life`(HARD)
- **D-2 配角自主议题** → 合并入 `npc-functional-only` + `soul-absence`(HARD)
- **D-3 废选项戏剧化** → 保留为 `optimal-solution-choices`(SOFT),2 源
- **D-4 句法人工缀笔** → 丢弃(与 `paragraph-length-uniformity` 重叠)
- **E 情感标签** → 合并入 `emotion-label-tell` + `sensory-emotion-cliches`(SOFT)
- **E-扩展 反应套餐** → 保留为 `reaction-package`(SOFT),xt 独有
- **E-补充8** → 丢弃(README 提及但未在 anti-ai-tells.md 找到)
- **F 修为清单** → 合并入 `info-dump-manual`(HARD) + `definition-parade`(SOFT)
- **G 设定说明书** → 合并入 `info-dump-manual`(HARD)
- **G-扩展 定义体** → 合并入 `definition-parade`(SOFT)
- **H 最优解战斗** → 合并入 `optimal-solution-choices`(SOFT)
- **H-扩展 算法思维链** → 丢弃(被 `predictable-emotional-arcs` + `quality-curve-too-stable` 覆盖)
- **I 对白功能过载** → 合并入 `dialogue-function-overload`(SOFT) + `dialogue-as-prose`(HARD)
- **J 套路节点密度** → 丢弃(被 `beat-meter-pacing` 覆盖)
- **K 段长** → 合并入 `paragraph-length-uniformity`(SOFT)
- **K-补充 场景块空行** → 合并入 `paragraph-length-uniformity`(SOFT)
- **L 作者指纹** → 丢弃(元规则)
- **M 爽点链条过完整** → 保留为 `excitement-chain-too-complete`(SOFT),xt 独有
- **N 质量曲线过稳** → 保留为 `quality-curve-too-stable`(SOFT),xt 独有
- **N-细 粗体滥用** → 丢弃(纯格式)
- **N-补充2** → 丢弃(README 提及但未找到完整定义)
- **O 灵魂缺位** → 保留为 `soul-absence`(HARD),与 autonovel 同源
- **O-补充 镜头分层** → 丢弃(被 `scene-summary-imbalance` + `stability-trap` 覆盖)
- **O-在场 元叙事** → 保留为 `metaleak-narrator`(HARD),xt 独有
- **P 想象力贫血** → 丢弃(被 `predictable-emotional-arcs` + `info-precision-over-spec` + `optimal-solution-choices` 覆盖)
- **P-扩展 怪异预算** → 丢弃(纯遥测,无清晰触发)
- **P-补充2 / P-补充7** → 丢弃(遥测字段)
- **Q 转场黏滞** → 合并入 `transition-word-addiction`(SOFT)
- **R 说明书句法** → 合并入 `info-dump-manual`(HARD) + `definition-parade`(SOFT) + `near-duplicate-paragraphs`(SOFT)
- **R-补充 不是…是…系** → 合并入 `not-x-but-y-vocab`(SOFT),3 源

### 3.3 autonovel(ANTI-SLOP + ANTI-PATTERNS + CRAFT)
- **ANTI-SLOP Tier 1 必杀词(21)** → 合并保留为 `slop-banned-tier1`(HARD)
- **ANTI-SLOP Tier 2 必杀词(24)** → 合并保留为 `slop-banned-tier2`(SOFT ≤3/段)
- **ANTI-SLOP Tier 3 填充短语(25)** → 合并保留为 `filler-phrases-tier3`(HARD)
- **ANTI-SLOP topic sentence machine** → 保留为 `topic-sentence-machine`(HARD)
- **ANTI-SLOP list abuse** → 保留为 `list-abuse`(SOFT),与 xt 同源
- **ANTI-SLOP symmetry addiction** → 丢弃(被 `definition-parade` + `paragraph-length-uniformity` 覆盖)
- **ANTI-SLOP hedge parade** → 保留为 `hedge-parade`(SOFT)
- **ANTI-SLOP transition word addiction** → 保留为 `transition-word-addiction`(SOFT),与 xt 同源
- **ANTI-SLOP not just X, but Y** → 保留为 `not-x-but-y-vocab`(SOFT),3 源
- **ANTI-SLOP em dash overload** → 合并入 `em-dash-overall-cap`(SOFT)
- **ANTI-SLOP sycophantic openings** → 保留为 `sycophantic-openings`(HARD)
- **ANTI-SLOP false-depth pattern** → 丢弃(被 `hedge-parade` + `topic-sentence-machine` + `throat-clearing-opening` 覆盖)
- **ANTI-SLOP AI detection signals** → 丢弃(元信息)
- **ANTI-SLOP tone guidelines(4 context)** → 丢弃(场景配置,非规则)
- **ANTI-PATTERNS #1 over-explain** → 保留为 `over-explain`(HARD),2 源
- **ANTI-PATTERNS #2 triadic listing** → 保留为 `triadic-listing`(SOFT),3 源
- **ANTI-PATTERNS #3 negative-assertion repetition** → 保留为 `negative-assertion-repetition`(SOFT)
- **ANTI-PATTERNS #4 cataloging-by-thinking** → 丢弃(被 `subject-monotony` + `paragraph-length-uniformity` 覆盖)
- **ANTI-PATTERNS #5 simile crutch** → 保留为 `simile-crutch-theway`(SOFT) + 合并入 `simile-density-cap`
- **ANTI-PATTERNS #6 section break crutch** → 保留为 `section-break-crutch`(SOFT),与 xt C 同源
- **ANTI-PATTERNS #7 paragraph length uniformity** → 保留为 `paragraph-length-uniformity`(SOFT),与 xt K 同源
- **ANTI-PATTERNS #8 predictable emotional arcs** → 保留为 `predictable-emotional-arcs`(SOFT),与 xt A 同源
- **ANTI-PATTERNS #9 repetitive chapter endings** → 保留为 `repetitive-chapter-endings`(SOFT),与 xt A-补充2 同源
- **ANTI-PATTERNS #10 balanced antithesis in dialogue** → 保留为 `antithesis-formula-dialogue`(HARD),与 xt R-补充 同源
- **ANTI-PATTERNS #11 dialogue as written prose** → 保留为 `dialogue-as-prose`(HARD),与 xt I 同源
- **ANTI-PATTERNS #12 scene-summary imbalance** → 保留为 `scene-summary-imbalance`(SOFT)
- **CRAFT §5 show-don't-tell** → 合并入 `emotion-label-tell` + `sensory-emotion-cliches`(SOFT)
- **CRAFT §6 fiction-specific AI tells(11)** → 合并入 `fiction-cliche-phrases` + `sensory-emotion-cliches` + `emotion-label-tell`
- **CRAFT §7 stability trap** → 保留为 `stability-trap`(SOFT),与 xt M 同源

---

## §4 严重度分布

```
HARD: 26 规则 (42%)   ← 自动 reject,触发 Reviser
SOFT: 34 规则 (55%)   ← 触发告警 + Reviser;超阈值才 reject
INFO:  2 规则 (3%)    ← 仅遥测,不参与 reject
---
总计: 62 行 (含 INFO)
严格精简: 60 行 (合并 stability-trap + dialogue-function-overload,剔除 INFO)
```

---

## §5 覆盖率缺口(novel-fusion 应新增)

下面 10 条规则三个目录均未覆盖,但实际生产会遇到:

1. **`character.pronoun-consistency`** — AI 在上下文窗口重置后角色代词会男女翻转(尤其 zh→en 回译),三个目录均无对应
2. **`dialogue.tag-minimal`** — "said John / exclaimed Mary / queried Sarah" 标注冗余;ANTI-PATTERNS #11 仅间接覆盖
3. **`pov.no-mid-chapter-switch`** — 中途切换 POV 无场景分隔;novelforge 提示词有"中途不切换视角"但无规则
4. **`naming.chapter-title-variety`** — 每章"数字+名"/"形+名"标题同质
5. **`filler.sensory-gesture-loop`** — "手握紧剑柄 / 下巴绷紧" 5 页内重复;CRAFT §6 提到 "Eyes widened" 但 grip-clench-jaw 系无覆盖
6. **`narrative.moral-ambiguity-required`** — 高潮章必须包含真实道德模糊(AI 倾向回避);CRAFT §7 触到但无具体规则
7. **`continuity.power-stage-monotonic-or-earned`** — 修仙/玄幻中角色"掉阶"需要剧情铺垫;novelforge 有角色状态但无 anti-tic
8. **`foreshadow.payoff-required`** — AI 容易埋线忘收(novelforge 的 tracker 是正向工具,这是反向规则)
9. **`dialogue.as-you-know-ban`** — 角色互相对话解释两人都已知的信息
10. **`style.voice-drift-check`** — 长连载中(> 30 章)即使有 style-guide 也会有声纹漂移;xt L 提到指纹匹配但只是元规则

**建议**:novel-fusion V1.3 Phase 1 内补这 10 条,作为 `quality-gate-8dim` 的 v2 扩展。

### §5.1 已纳入 V1.3 Phase 1 W2 的 3 条覆盖缺口 `[V1.3 W2 DONE]`

以下 3 条由 V1.2 决策圈投票 Q5=partial 通过,作为 Phase 1 W2 critical path 优先落地:

| 缺口 id | unified_id | category | severity | 触发器 | 阈值 | 落地位置 |
|---|---|---|---|---|---|---|
| 1 | `pronoun-consistency` | character.soullessness | SOFT | 同章代词一致性 regex `pronoun_count(char_id) <= 1` | ≤1 切换/章 | §2.2 SOFT |
| 3 | `pov.no-mid-chapter-switch` | structure.cliché | SOFT | 段落级 POV 检测 regex | 0 切换/章 | §2.2 SOFT |
| 6 | `narrative.moral-ambiguity-required` | character.soullessness | SOFT | regex 反例 + LLM-judge 二审 | 高潮章 100% 必须 | §2.2 SOFT |

**判定理由**:
- 三条均归 SOFT 而非 HARD:阈值边界温和,可由 LLM-judge 二审缓冲,避免误杀;
- 优先级 (1)(3)(6) 对应 §5 列表第 1/3/6 项,即"P0 真实质量"组 — 真错(代词错乱)、真丑(视角跳脱)、真空(无道德重量),三者构成 AI-tell 的最显眼三症;
- 剩余 7 项 (§5 #2/4/5/7/8/9/10) 列入 V1.3 W3+ backlog,见 §9。

---

## §6 跨源溯源矩阵

| unified_id | novelforge | xt | autonovel |
|---|:-:|:-:|:-:|
| `slop-banned-tier1` | — | — | ✓ |
| `slop-banned-tier2` | — | — | ✓ |
| `filler-phrases-tier3` | — | — | ✓ |
| `not-x-but-y-vocab` | ✓ | ✓ R-补充 | ✓ |
| `sycophantic-openings` | — | — | ✓ |
| `throat-clearing-opening` | — | — | ✓ |
| `fiction-cliche-phrases` | — | — | ✓ |
| `em-dash-overall-cap` | ✓ #13 | — | ✓ |
| `hyper-precision-numbers` | — | ✓ B-补充4 | — |
| `sensory-tricolon` | ✓ | ✓ | ✓ |
| `adjective-tricolon` | ✓ | — | ✓ |
| `simile-pileup` | ✓ | ✓ | — |
| `simile-crutch-theway` | — | — | ✓ |
| `simile-density-cap` | — | ✓ | ✓ |
| `triadic-listing` | ✓ | ✓ | ✓ |
| `empty-qualifiers` | ✓ | ✓ | — |
| `negative-assertion-repetition` | — | — | ✓ |
| `staccato-single-sentence-chain` | ✓ | ✓ | ✓ |
| `paragraph-length-uniformity` | — | ✓ | ✓ |
| `section-break-crutch` | — | — | ✓ |
| `repetitive-chapter-endings` | — | ✓ | ✓ |
| `predictable-emotional-arcs` | — | ✓ | ✓ |
| `beat-meter-pacing` | — | ✓ | — |
| `excitement-chain-too-complete` | — | ✓ | — |
| `quality-curve-too-stable` | — | ✓ | — |
| `subject-monotony` | ✓ | ✓ | — |
| `subject-repetition` | ✓ | ✓ | — |
| `sentence-length-entropy` | — | ✓ | ✓ |
| `scene-type-mirror` | — | ✓ | — |
| `rhetorical-question-lyric` | ✓ | — | — |
| `parenthetical-mono-paragraph` | ✓ | — | — |
| `restate-summary-close` | ✓ | — | ✓ |
| `topic-sentence-machine` | — | — | ✓ |
| `list-abuse` | — | — | ✓ |
| `hedge-parade` | — | — | ✓ |
| `transition-word-addiction` | — | ✓ | ✓ |
| `near-duplicate-paragraphs` | — | ✓ | — |
| `metaleak-narrator` | — | ✓ | — |
| `opening-no-hook` | — | ✓ | — |
| `antithesis-formula-dialogue` | — | ✓ | ✓ |
| `dialogue-as-prose` | — | ✓ | ✓ |
| `em-dash-dialogue-fragmenting` | ✓ | — | — |
| `reaction-package` | — | ✓ | — |
| `dialogue-function-overload` | — | ✓ | — |
| `over-explain` | (✓) | — | ✓ |
| `explainer-narration` | ✓ | — | ✓ |
| `epiphany-at-end` | ✓ | — | — |
| `in-that-moment-stamp` | ✓ | — | — |
| `emotion-label-tell` | — | — | ✓ |
| `sensory-emotion-cliches` | — | — | ✓ |
| `world-no-autonomous-life` | — | ✓ | ✓ |
| `npc-functional-only` | — | ✓ | — |
| `soul-absence` | — | ✓ | — |
| `optimal-solution-choices` | — | ✓ | — |
| `info-dump-manual` | — | ✓ | ✓ |
| `definition-parade` | — | ✓ | ✓ |
| `stability-trap` | — | ✓ | ✓ |
| `scene-summary-imbalance` | — | — | ✓ |
| `info-precision-over-spec` | — | ✓ | — |

**3 源合并规则**: `not-x-but-y-vocab` / `sensory-tricolon` / `adjective-tricolon` / `staccato-single-sentence-chain` / `triadic-listing` / `subject-repetition` / `subject-monotony`(novelforge+xt) / `transition-word-addiction` / `paragraph-length-uniformity` / `world-no-autonomous-life` / `info-dump-manual` / `definition-parade` / `stability-trap` / `repetitive-chapter-endings` / `predictable-emotional-arcs` / `antithesis-formula-dialogue` / `dialogue-as-prose` / `over-explain` / `explainer-narration` / `restate-summary-close` / `em-dash-overall-cap`

---

## §7 集成路径(配套写进 rules.json)

```json
{
  "evolution_factory": {
    "novel_fusion": {
      "ai_tic_caps": {
        "hard_rules_count": 26,
        "soft_rules_count": 34,
        "info_rules_count": 2,
        "min_pass_rate_for_clean": 0.875,
        "max_revise_rounds": 3,
        "rule_table_source": "../ai-tic-unified-rule-table.md",
        "schema_version": "1.1.0",
        "last_updated": "2026-07-03"
      },
      "category_weights": {
        "vocabulary.slop": 0.20,
        "metaphor.overuse": 0.15,
        "structure.cliché": 0.15,
        "dialogue.formulaic": 0.10,
        "pacing.rhythm": 0.15,
        "emotion.show-vs-tell": 0.10,
        "world.flatness": 0.05,
        "character.soullessness": 0.10
      }
    }
  }
}
```

> 上述 `evolution_factory.novel_fusion` 段是父仓 `.claude/rules.json` 的 patch 片段;novel-fusion 框架不内置 rules.json;需在 skill-evolution-studio 仓内 apply。详见 `../rules-json-patch/README.md`。

---

## §8 与 LICENSE 核实的交叉引用

来自 `../license-audit.md` 的硬约束:

- **autonovel(无 LICENSE)** → `slop-banned-tier1/2/3`、`over-explain`、`triadic-listing`、`antithesis-formula-dialogue`、`dialogue-as-prose`、`stability-trap` 等 18 条规则的复用方式 **必须** 为 `"idea-only"`(仅借鉴设计,不复用任何源码)
- **xt-webnovel-writing(无 LICENSE)** → 14 条 xt 独有规则的复用方式 **必须** 为 `"idea-only"`
- **novelforge-agent(MIT)** → `empty-qualifiers` / `restate-summary-close` / `rhetorical-question-lyric` / `parenthetical-mono-paragraph` / `em-dash-dialogue-fragmenting` 等 9 条规则可使用 `"snippet"` 复用(MIT 允许带许可证复用)
- 任何 `reuse != "none" | "idea-only"` 且 `license.spdx_id ∈ {AGPL-*, GPL-3.0*, BSL-*}` 的行 → 由 `check_fusion_manifest.py` 自动 HARD-reject

> `check_fusion_manifest.py` 来自父仓 skill-evolution-studio — novel-fusion 框架不内置此检查器;需在 skill-evolution-studio 仓内运行 `cd skill-evolution-studio && PYTHONIOENCODING=utf-8 python scripts/check_fusion_manifest.py`。

---

## §9 V1.2 决策圈待决

1. 57/59 行版本中,选哪个作为 V1.3 起步?(推荐 59 行完整版,后向兼容)
2. §5 覆盖率缺口 10 条 → 是否进 V1.3 首批 10 条还是 Phase 1 后单独排期?
3. §7 集成路径是否直接合入父仓 `.claude/rules.json`?(需 executor + auditor 共同评审)
4. INFO 2 条是否升级为 SOFT?
5. 是否引入"按 genre 自定义硬上限"(网文 vs 严肃文学阈值不同)?
