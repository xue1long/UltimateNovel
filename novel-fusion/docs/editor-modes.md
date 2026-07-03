---
title: novel-fusion L6 Editor Backends — 3 种编辑器后端选型
version: v1.0-draft
date: 2026-07-03
status: proposal (待 V1.2 决策圈投票,Phase 0 设计阶段)
scope: L6 Presentation / Editor 层 backend 选型与互操作性
inputs:
  - ./novel-fusion-design.md §3 L6
  - ./adr/0002-novel-fusion-phase1-implementation.md §3 L2 Memory
  - ./competitive-analysis.md (草案,可能与本文件并行起草)
related:
  - ./novel-fusion-design.md
  - ./adr/0001-novel-fusion-architecture.md
  - ../../docs/architecture/adr/009-evolution-factory-mounting.md (父仓契约,外部依赖)
---

# novel-fusion L6 Editor Backends — 3 种编辑器后端选型

## 0. 一句话

L6 (Presentation / Editor) 层提供 **3 种编辑器 backend** (Markdown-only / Tiptap 富文本 / DOCX + Word 注释),用户按需切换;**所有 backend 共享同一套 L2 Memory 文件布局** (`设定/*.md` / `大纲/*.md` / `正文/chapters/ch_NNN.md` / `追踪/threads.json`),可中途无损切换。

## 1. 3 种 backend 对照表

| Backend | 灵感来源 | 目标用户 | 文件格式 | 优点 | 缺点 | Phase 落地 |
|---|---|---|---|---|---|---|
| **Markdown-only** | neuro-book (社区) | 重度 git 用户 / 极简作者 | 纯 Markdown 文本 | git-friendly / 零依赖 / diff 直观 / 任意编辑器 | 无富文本 / 无图片内嵌 / 无 DOCX 导出 | **Phase 1 优先** |
| **Tiptap rich text** | Author (YuanShiJiLoong) + ai-novelist | Word 式 UX 偏好者 | ProseMirror JSON + HTML / Markdown 导出 | 富文本 / 图片嵌入 / 内联注释 / 工具栏 | 需 Electron 或 Web 容器 / 配置复杂 | Phase 3 |
| **DOCX + Word comments** | Author 杀手锏 (YuanShiJiLoong) | 专业作者 + 编辑审稿人 | OOXML (.docx) | Word 原生注释 / 编辑审稿流程 / 出版友好 | 转换精度受限 / git diff 困难 | Phase 3 |

> 3 种 backend 互不互斥,用户可在 `fusion-manifest.json → editor.backend` 字段声明;同一 L2 Memory 目录对 3 种 backend 完全透明。

## 2. Markdown-only backend (Phase 1 优先)

**核心理念**: 章节文件就是 `.md` 文本,任何编辑器 (VS Code / Typora / Obsidian) 都能开;git diff 直接显示段落级修改。

**特性清单**:
- **纯文本**: 单个 `.md` 文件 = 一章,无 JSON / 无 base64 编码夹带
- **git-friendly**: 章节级 diff / blame / merge conflict 解决均可用 git 原生能力
- **L2 Memory 完全兼容**: 与 ADR-0002 §3 中定义的 `设定/*.md` / `大纲/*.md` / `正文/chapters/*.md` 1:1 对应,**无任何格式转换**
- **无富文本**: 不支持图片内嵌 (图片以 Markdown 链接 + 外部文件方式引用) / 不支持表格可视化
- **无 DOCX 导出**: 不内置 Word 导出;用户需要时可手动 pandoc 转换
- **元数据**: 通过 YAML frontmatter 记录 chapter_id / 状态 / commit_id

**fusion-manifest 配置示例**:
```json
{
  "module_id": "editor.markdown-only",
  "layer": "L6",
  "public_api": {
    "protocol": "markdown-only",
    "input_schema": "text/markdown",
    "output_schema": "text/markdown"
  },
  "configuration": [
    {"key": "chapter_layout", "value": "正文/chapters/ch_NNN.md"},
    {"key": "frontmatter_keys", "value": ["chapter_id", "state", "commit_id"]},
    {"key": "image_strategy", "value": "external-link"}
  ],
  "lineage": [{"project_id": "neuro-book", "reuse": "idea-only"}]
}
```

**适用场景**: 100k 字以下网文 / 多设备同步 (iCloud / OneDrive) / 与 git 强耦合的工作流。

## 3. Tiptap rich-text backend (Phase 3)

**核心理念**: 借鉴 Author 项目的 Tiptap (基于 ProseMirror) 富文本引擎,提供 Word 式所见即所得体验;底层存储为 ProseMirror JSON,导出为 HTML 或 Markdown。

**特性清单**:
- **富文本**: 标题 / 粗体 / 斜体 / 列表 / 表格 / 脚注完整支持
- **图片嵌入**: base64 内嵌 (单图 ≤ 2MB) 或外链 + 资源文件夹 (`正文/chapters/assets/ch_NNN/`)
- **章节内联注释**: Tiptap mark `comment` 节点;在文档内部以高亮+侧边栏气泡呈现
- **导出**: 一键导出为 HTML (带 CSS) 或 Markdown (供 Markdown-only backend 读取)
- **协作 (可选)**: 通过 Y.js CRDT 支持多端实时合并 (Phase 4 评估)
- **存储策略**: 默认存为 `.json` (ProseMirror schema) + 镜像导出 `.md` 供 L2 Memory 索引

**fusion-manifest 配置示例**:
```json
{
  "module_id": "editor.tiptap",
  "layer": "L6",
  "public_api": {
    "protocol": "tiptap-json+html",
    "input_schema": "application/json (ProseMirror schema v1)",
    "output_schema": ["text/markdown", "text/html"]
  },
  "configuration": [
    {"key": "storage_format", "value": "prosemirror-json"},
    {"key": "image_strategy", "value": "embedded-or-external"},
    {"key": "inline_comment_mark", "value": "comment"},
    {"key": "export_targets", "value": ["markdown", "html"]}
  ],
  "lineage": [
    {"project_id": "Author", "version": "1.2.x", "reuse": "idea-only", "license": "AGPL-3.0"},
    {"project_id": "ai-novelist", "reuse": "idea-only"}
  ]
}
```

**适用场景**: 50k 字以下精修章节 / 杂志投稿 / Word 习惯作者 / 需要审稿批注场景。

## 4. DOCX + Word comments backend (Phase 3,Author 杀手锏)

**核心理念**: 借鉴 Author 项目最受好评的特性——**Word 原生注释双向流转**。作者在 novel-fusion 内写 → 一键导出 `.docx` → 编辑在 Word 内加批注 → 重新导入 → 批注转回 novel-fusion 的 L5 Quality Gate 评审项。

**特性清单**:
- **DOCX 导入导出**: 通过 `python-docx` (开源,BSD) 完成 OOXML 读写
- **Word 原生注释**: DOCX `w:commentRangeStart` / `w:commentReference` 完整保留
- **编辑审稿流程**: 作者 → 编辑 → 作者循环全程在 Word 工具中完成,novel-fusion 仅负责章节持久化 + 注释回流
- **作者身份**: 注释的 `w:author` 字段映射到 `users.json` 中的 `editor_id`
- **互转路径**: DOCX ↔ Tiptap ProseMirror JSON ↔ Markdown 三角转换,通过 `editor-converter` 子模块实现
- **限制**: DOCX 样式表无法 100% 还原 Tiptap 自定义 mark;批注附件 (图片/语音) 仅保留引用

**fusion-manifest 配置示例**:
```json
{
  "module_id": "editor.docx",
  "layer": "L6",
  "public_api": {
    "protocol": "docx+word-comments",
    "input_schema": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "output_schema": [
      "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      "application/json (ProseMirror schema v1)"
    ]
  },
  "configuration": [
    {"key": "comment_roundtrip", "value": "word-native"},
    {"key": "comment_author_map", "value": "users.json#editor_id"},
    {"key": "style_preservation", "value": "best-effort"},
    {"key": "convert_to", "value": ["tiptap", "markdown"]}
  ],
  "lineage": [
    {"project_id": "Author", "version": "1.2.x", "reuse": "idea-only", "license": "AGPL-3.0", "killer_feature": true}
  ]
}
```

**适用场景**: 出版级精修 / 编辑-作者循环 ≥3 轮 / 杂志社投稿 / 出版合同审稿。

## 5. 互操作性 (Interoperability)

3 种 backend **共用同一套 L2 Memory 文件布局**,见 ADR-0002 §3:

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
├── 正文/chapters/
│   ├── ch_NNN.md             # Markdown-only / Tiptap 导出 / DOCX 转换
│   ├── ch_NNN.json           # Tiptap 原始 (可选)
│   └── ch_NNN.docx           # DOCX 原始 (可选)
├── 对标/benchmarks/
└── 追踪/threads.json         # 5. Foreshadow Ledger
```

**互转规则**:
| 源 → 目标 | Markdown-only | Tiptap | DOCX |
|---|---|---|---|
| **Markdown-only →** | — | `markdown → prosemirror-json` (round-trip 95%+) | `markdown → docx` (pandoc) |
| **Tiptap →** | `prosemirror-json → markdown` (1:1) | — | `prosemirror-json → docx` (Author 转换器) |
| **DOCX →** | `docx → markdown` (pandoc + 注释剥离) | `docx → prosemirror-json` (Author 转换器) | — |

**切换 backend 不丢失数据**: 因为 L2 5 类存储中,**Markdown Canon (3 类)** + **JSON State (1 类)** + **Foreshadow Ledger (5 类)** 是 backend 无关的;切换时仅重生成 `正文/chapters/` 下的对应格式副本,源格式保留作历史。

## 6. 优先级与 Phase 安排

| Phase | sprint | 落地 backend | 理由 |
|---|---|---|---|
| **Phase 1** | V1.3 (~4 周) | **Markdown-only** | 最少代码 (~200 行) / 最快可用 / 零外部依赖 / 与 L2 Memory 1:1 兼容 / 验证整条 L1→L2→L3→L6 链路 |
| Phase 2 | V1.4 | (无新增) | 聚焦 L4 + L5 评审 pipeline |
| **Phase 3** | V1.5 | **Tiptap + DOCX** | 复刻 Author 项目的 UX 优势;Word 注释杀手锏 |
| Phase 4 | V1.6 | (可选 Y.js 协作) | 多端实时合并 |

**Phase 1 不做 Tiptap / DOCX 的理由**:
1. **Tiptap 需要 Electron 或 Web 容器**: 违反 Phase 1 "不依赖 UI" 原则 (见 ADR-0002 背景)
2. **DOCX 需要 python-docx + pandoc**: 引入新依赖,Phase 1 应保持核心零依赖
3. **Markdown-only 已能验证 L6 契约**: 编辑器只是 L2 Memory 的"读取/写入端",backend 切换不应改 L2 schema

**Phase 3 复用 Phase 1 的接口**: Markdown-only 在 Phase 1 沉淀的 `EditorBackend` Protocol 将作为 Tiptap / DOCX backend 的基类契约,新增 backend 仅需实现 `read_chapter()` / `write_chapter()` / `import_()` / `export_()` 4 个方法。

## 7. fusion-manifest 字段

每个 backend module 的 `fusion-manifest.json` 必须声明以下字段 (沿用 `../fusion-manifest.schema.md` §6):

```json
{
  "module_id": "editor.<backend>",
  "layer": "L6",
  "schema_version": "1.0.0",
  "public_api": {
    "protocol": "markdown-only | tiptap-json+html | docx+word-comments",
    "input_schema": "<mime type>",
    "output_schema": ["<mime types>"]
  },
  "configuration": [
    {"key": "<knob>", "value": <json>, "rules_path": "<父仓 rules.json 路径 (可选)>"}
  ],
  "lineage": [
    {"project_id": "<来源项目>", "version": "<版本>", "reuse": "idea-only | snippet | full-file", "license": "<SPDX>"}
  ]
}
```

**3 个 backend 的 `public_api.protocol` 枚举值**:
- `"markdown-only"` — Phase 1
- `"tiptap-json+html"` — Phase 3
- `"docx+word-comments"` — Phase 3

**checker 校验**: `scripts/check_fusion_manifest.py` (父仓脚本,见 ADR-0002 §5) 的 10 条规则会校验 `protocol` 字段在 L6 已注册 backend 列表内,新增 backend 需同步更新该枚举。

**用户切换方式**: 修改 `<project_root>/.novel-fusion/config.json` 的 `editor.backend` 字段,启动时 L6 加载对应 backend,自动触发 `convert_()` 互转。

## 8. 引用

- **L6 章节原文**: `./novel-fusion-design.md` §3 L6 (列出了 Tiptap + Word 注释 + Monaco 三种候选,本文件收敛为 3 种 backend)
- **L2 Memory 布局**: `./adr/0002-novel-fusion-phase1-implementation.md` §3 L2 Memory 详细设计 (5 类存储 + 项目目录布局)
- **Manifest schema**: `./fusion-manifest.schema.md` §4 + §6 (模块声明 + public_api 字段定义)
- **竞争分析**: `./competitive-analysis.md` (草案,可能与本文件并行起草) — 22 项目编辑器方案横向对比的源头
- **Author 项目 README**: https://github.com/YuanShiJiLoong/Author (Tiptap + Electron + Flutter;Word 注释杀手锏的原始实现)
- **neuro-book 项目**: 社区项目,纯 Markdown 单仓结构,启发了 Markdown-only backend 的设计
- **ai-novelist 项目**: https://github.com/ianZzzzzz/ai-novelist (Monaco + xterm IDE 化编辑,Phase 4 备选)
- **父仓契约 (外部依赖)**:
  - `../../docs/FACTORY-CONVENTION.md` (novel-fusion 框架不内置此契约)
  - `../../docs/architecture/adr/009-evolution-factory-mounting.md` (factory mounting ADR)
  - `../../docs/architecture/adr/011-skill-repo-three-tier-layout.md` (skill repo 三段式布局)
  - 父仓 `scripts/check_fusion_manifest.py` (fusion manifest checker)

---

> **作者注**: 本文件是 Phase 0 设计文档,严格遵循"backend 可插拔 + L2 Memory 不动 + 互转无损"三原则;Phase 1 落地 Markdown-only 作为 L6 baseline,Phase 3 落地 Tiptap + DOCX 作为增强 UX。所有阈值从父仓 `.claude/rules.json` 注入 (待 Phase 0 patch 通过),backend 切换不破坏 L2 5 类存储。
