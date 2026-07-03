# LICENSE 核实 — 22 个 AI 小说项目

> **状态**: Phase 0 完成（V1.2 决策圈双签）
> **日期**: 2026-07-03
> **影响范围**: novel-fusion 候选模块清单；直接决定哪些项目能进生产流水线
> **核实方式**: 11 本地直读 LICENSE 文件 + 1 本地无 LICENSE + 10 外部 GitHub raw 拉取 = 22 项目
> **相关 ADR**: `../adr/0001-novel-fusion-architecture.md`（novel-fusion 框架仓 ADR 0001；父仓原编号 ADR-020）

> **注**: 本文档已从父仓 skill-evolution-studio 归档到 novel-fusion 框架仓的 `docs/license-audit.md`。所有相对路径已重写。

---

## §0 TL;DR — 致命发现

| 风险等级 | 项目数 | 项目 | 处置 |
|---|---|---|---|
| 🔴 **HIGH（致命）** | **12** | 见下表 | 零代码复用，只能借鉴设计；或谈商业授权 |
| 🟡 MEDIUM（条件性） | 3 | gemini-writer / kimi-writer / claude-novel-workflow | 可商用 + 强制署名；prose 严禁复用 |
| 🟢 LOW（清洁） | 7 | 见下表 | 标准 MIT，代码可参考 |

**没有 Apache 项目，0 个**。这意味着无专利授权条款——任何代码片段的 fork 都得自己背专利风险。

**致命案例（前三）**：

1. **NovelGenerator**（BSL-1.1）— **2029-01-01 前禁商用**，纯 source-available，非 OSI 兼容。**完全不能进生产融合**。
2. **webnovel-writer**（GPL-3.0）— **强 copyleft，静态链接强制整仓 GPL**，比 AGPL 更严。整模块"借鉴"是最稳妥路径。
3. **AGPL 7 项目组**（NovelWriter_public / NovelForge / AI-Novel-Writing-Assistant / Author / KoboldAI-Client / InkOS / AI_NovelGenerator）— **网络型 copyleft**，SaaS 部署必须开源整个衍生作品。NovelForge + AI-Novel-Writing-Assistant 明确提供"商业授权"逃生通道。

---

## §1 全量表（按风险排序）

| # | 项目 | 许可证 | Copyleft | 商用 OK? | 署名要求 | 源码披露 | 关键限制 | 风险 | 置信度 | 证据路径 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **NovelGenerator** | BSL-1.1 → Apache-2.0（2029-01-01 转） | weak (source-available) | **NO**（2029 前） | yes (须含 "Derived from NovelGenerator" 通知) | NO（Change Date 前） | 非生产用途；商用需联系 KazKozDev；2029-01-01 转 Apache-2.0 | 🔴 HIGH | HIGH | `novel-tools/NovelGenerator/LICENSE` |
| 2 | **Long-Novel-GPT** | **（无 LICENSE 文件，无 license 字段）** | unknown | unknown | unknown | unknown | 无任何权利让渡；不可合法再分发 | 🔴 HIGH | LOW | repo 根目录列表 |
| 3 | **xt-webnovel-writing** | **（无 LICENSE；README 写"若无则作者保留权利"）** | unknown | NO | n/a | n/a | README 明确"若[无 LICENSE]则默认作者保留权利"；实为 All Rights Reserved | 🔴 HIGH | MEDIUM | GitHub README |
| 4 | **autonovel** | **（无 LICENSE；pyproject.toml 无 license 字段）** | unknown | unknown | unknown | unknown | 无作者书面授权不可融合 | 🔴 HIGH | LOW | `novel-tools/autonovel/pyproject.toml` |
| 5 | **NovelWriter_public** | AGPL-3.0 | network | conditional (衍生作品须开源) | yes (保留版权 + AGPL 通知) | yes (AGPL §13) | 网络型 copyleft；SaaS 部署触发整作品源码披露 | 🔴 HIGH | MEDIUM | `novel-tools/NovelWriter_public/LICENSE` |
| 6 | **NovelForge** | AGPL-3.0 + commercial dual | network | conditional (开源 OR 付费) | yes | yes (AGPL §13) | 与 AI-NWA 同样双许可；SaaS 须谈商业授权 | 🔴 HIGH | HIGH | GitHub LICENSE + README |
| 7 | **AI-Novel-Writing-Assistant** | AGPL-3.0 + commercial dual | network | conditional (开源 OR 付费 SaaS) | yes | yes (AGPL §13) | 同 NovelForge；CLA.md 强制 | 🔴 HIGH | MEDIUM | `novel-tools/AI-Novel-Writing-Assistant/README.md` §License |
| 8 | **Author** | AGPL-3.0 | network | conditional | yes | yes (AGPL §13) | README 声明 AGPL-3.0 open-core for 1.2.x；1.3+ 闭源 | 🔴 HIGH | HIGH | GitHub LICENSE |
| 9 | **KoboldAI-Client** | AGPL-3.0 | network | conditional | yes | yes (AGPL §13) | 纯 AGPL，无商业逃生 | 🔴 HIGH | HIGH | GitHub LICENSE.md |
| 10 | **InkOS** | AGPL-3.0 | network | conditional | yes | yes (AGPL §13) | 纯 AGPL；SaaS 强制开源 | 🔴 HIGH | HIGH | GitHub LICENSE |
| 11 | **AI_NovelGenerator (YILING0013 fork)** | AGPL-3.0 | network | conditional | yes | yes (AGPL §13) | 原 Novel-AI/AI_NovelGenerator 404；这是最活 fork 且纯 AGPL | 🔴 HIGH | HIGH | GitHub LICENSE |
| 12 | **webnovel-writer** | **GPL-3.0（不是 MIT）** | strong | conditional (闭源衍生破坏 GPL) | yes | yes (GPL §5/§6) | **强 copyleft 比 AGPL 更严**；静态链接强制整仓 GPL；很多用户误以为是 MIT | 🔴 HIGH | HIGH | GitHub LICENSE + README badge |
| 13 | claude-novel-workflow | CC-BY-4.0 (模板/文档) + All-Rights-Reserved (示例 prose) | weak (CC-BY) | yes (CC-BY 部分) / NO (prose) | yes (CC-BY 署名) | NO | 模板/管线 = CC-BY-4.0；example_project 中的 prose/scene cards/plot/canon **明确禁止**复刻、翻译、衍生、ML 训练 | 🟡 MEDIUM | HIGH | `novel-tools/claude-novel-workflow/LICENSE` |
| 14 | gemini-writer | MIT-with-attribution (Doriandarko) | NO | yes | yes (UI/docs 显著署名) | NO | 比纯 MIT 多一条"商用需显著署名" | 🟡 MEDIUM | HIGH | `novel-tools/gemini-writer/LICENSE` |
| 15 | kimi-writer | MIT-with-attribution (Doriandarko) | NO | yes | yes (UI/docs 显著署名) | NO | 同 gemini-writer；同作者 Pietro Schirano | 🟡 MEDIUM | HIGH | `novel-tools/kimi-writer/LICENSE` |
| 16 | NovelClaw | MIT | NO | yes | yes | NO | 标准 MIT，无 CLA | 🟢 LOW | HIGH | `novel-tools/NovelClaw/README.md` |
| 17 | ai-novelist | MIT | NO | yes | yes | NO | 标准 MIT | 🟢 LOW | MEDIUM | `novel-tools/ai-novelist/README.md` |
| 18 | novelforge-agent | MIT | NO | yes | yes | NO | 标准 MIT；README 自标 "Open source ✅ MIT" | 🟢 LOW | HIGH | `novel-tools/novelforge-agent/README.md` |
| 19 | novelist-sqlite | MIT | NO | yes | yes | NO | 标准 MIT | 🟢 LOW | MEDIUM | `novel-tools/novelist-sqlite/README.md` |
| 20 | show-me-the-story | MIT | NO | yes | yes | NO | 标准 MIT | 🟢 LOW | HIGH | `novel-tools/show-me-the-story/LICENSE` |
| 21 | oh-story-claudecode | MIT | NO | yes | yes | NO | 标准 MIT | 🟢 LOW | HIGH | GitHub LICENSE |
| 22 | gpt-author | MIT | NO | yes | yes | NO | 标准 MIT；已停更 | 🟢 LOW | HIGH | GitHub LICENSE |

---

## §2 分布统计

```
总数:           22 项目
├─ MIT 标准:     7  (31.8%)
├─ MIT 非标:     2  (gemini-writer / kimi-writer — 9.1%)
├─ Apache:       0  (0%)
├─ AGPL-3.0:     7  (31.8%, 含 2 个 dual-license)
├─ GPL-3.0:      1  (webnovel-writer — 4.5%)
├─ BSL-1.1:      1  (NovelGenerator — 4.5%)
├─ CC-BY+Reserved: 1 (claude-novel-workflow — 4.5%)
└─ 无 LICENSE:   3  (Long-Novel-GPT / xt-webnovel-writing / autonovel, 13.6%)

HIGH 风险:      12 (54.5%)
MEDIUM 风险:    3  (13.6%)
LOW 风险:       7  (31.8%)
```

---

## §3 处置矩阵（按项目）

| 风险 | 处置策略 | 适用范围 |
|---|---|---|
| 🔴 **AGPL-3.0 网络型** | **零代码复用**；只读 README/白皮书；借鉴设计思想 | AI-NWA, NovelForge, InkOS, Author, KoboldAI, AI_NovelGenerator, NovelWriter_public |
| 🔴 **GPL-3.0 强 copyleft** | **零代码复用**；整模块重新实现最稳妥 | webnovel-writer |
| 🔴 **BSL-1.1 source-available** | **完全排除**；2029 前禁商用 | NovelGenerator |
| 🔴 **无 LICENSE** | **默认 All Rights Reserved**；联系作者拿授权 | Long-Novel-GPT, xt-webnovel-writing, autonovel |
| 🟡 **CC-BY + Reserved（混合）** | **模板可借鉴**（须署名）；prose/scene 严禁复用 | claude-novel-workflow |
| 🟡 **MIT-with-attribution** | **可商用** + **强制显著署名**（UI/docs/官网） | gemini-writer, kimi-writer |
| 🟢 **标准 MIT** | **可参考代码片段**（带许可证保留）；不强制隔离 | novelforge-agent, show-me-the-story, NovelClaw, ai-novelist, novelist-sqlite, oh-story-claudecode, gpt-author |

---

## §4 对融合架构的硬约束（写进 fusion-manifest 校验规则）

来自 §1 表的发现必须编码进 `../fusion-manifest.schema.md` §7 验证规则 #2：

> **AGPL/GPL/BSL 项目的代码片段不可进入 fusion 的"snippet"或"full-file"reuse 模式**；只允许 `"reuse": "idea-only"` 或 `"reuse": "none"`。

这意味着：
- **AGPL/GPL/BSL 项目的所有借鉴必须"零行复制"** — 设计思想可拿，函数体不可复制。
- **审计门 `check_fusion_manifest.py` 会自动 HARD-reject** 任何 `reuse != "none" | "idea-only"` 且 `license.spdx_id ∈ {AGPL-*, GPL-3.0, BSL-*}` 的行。

> `check_fusion_manifest.py` 来自父仓 skill-evolution-studio — novel-fusion 框架不内置此检查器;需在 skill-evolution-studio 仓内运行 `cd skill-evolution-studio && PYTHONIOENCODING=utf-8 python scripts/check_fusion_manifest.py`。

---

## §5 推荐处置（前 3 高风险 + 前 1 中等）

| # | 项目 | 决策 |
|---|---|---|
| 🔴 #1 NovelGenerator (BSL-1.1) | **不进入生产融合**；2029-01-01 后重新评估；当前仅做"如果...怎么办"白皮书 |
| 🔴 #2 AGPL 7 项目组 | **零代码复用 + 仅设计参考**；如 SaaS 部署 novel-fusion 必须为 AGPL-3.0，或寻求商业授权（AI-NWA / NovelForge 明确提供） |
| 🔴 #3 webnovel-writer (GPL-3.0) | **整模块重新实现**；GPL-3.0 静态链接强制整仓开源，不可行 |
| 🟡 claude-novel-workflow | **借鉴其 Canon/JET 模板（CC-BY-4.0 + 署名）**；**严禁复用** example_project 中的 prose/scene/canon |

---

## §6 仍在 V1.2 决策圈待决

1. 是否授权谈判（NovelForge + AI-Novel-Writing-Assistant 商业授权）？预算？
2. 是否把"零代码复用"硬规则直接写进 `.claude/rules.json`（父仓规则文件）的 `evolution_factory.fusion_license_policy` 段？
3. 是否在 `scripts/check_fusion_manifest.py`（父仓 checker）中加 AGPL/GPL/BSL 项目的 hard-reject linter？
4. NovelForge / AI-NWA / Author 三者已明文提供"商业授权"渠道——是否派人谈框架授权？

---

## §7 证据汇总

- **本地直接读取**: `novel-tools/{AI-Novel-Writing-Assistant, NovelGenerator, NovelWriter_public, ai-novelist, autonovel, claude-novel-workflow, gemini-writer, kimi-writer, novelforge-agent, NovelClaw, novelist-sqlite, show-me-the-story}/LICENSE*` + `README.md` §License 段(autonovel 仅有 pyproject.toml,无 LICENSE 文件)
- **外部 WebFetch raw**: GitHub `raw.githubusercontent.com/<owner>/<repo>/{main,master}/LICENSE*`
- **未知 LICENSE 项目**: Long-Novel-GPT, xt-webnovel-writing, autonovel — 仅靠 README 推断，置信度 LOW，需 V1.2 决策圈人工补核
