# ADR-0023: novel-fusion V1.7 (Phase 5) — Publishing Pipeline + Tauri 2 Desktop Shell

> **Status**: 提案(待 V1.6 决策圈通过 ADR-0022 后,本 ADR 自动生效)
> **日期**: 2026-07-04
> **作者**: skill-evolution-executor (Phase 4 实施 lead) + V1.6 决策圈批准
> **前置**: ADR-0022 §8 (V1.7 推荐) + decision-handoff.md §6 (V1.7 路线)
> **影响范围**:
> - 新增 4 个 sibling package:`packages/tauri-shell/`、`packages/publishing-latex/`、`packages/publishing-epub-tts/`、`packages/publishing-cover-scheduler/`
> - 新增 22 acceptance gates(ADR-0022 §9 已列 10 + 本 ADR 新增 12)
> - 不动 baseline + shared/ 7 契约 + V1.6 全部交付物
> **升级类型**: MINOR(业务层新增,不动 shared/ 7 契约)
> **预估工期**: 8 周(V1.7 sprint,4 个 sub-sprint × 2 周)
> **依赖**: V1.6 决策圈通过 ADR-0022 + Phase 4 monitor 日报无 P0/P1 风险信号

---

## 背景

V1.6 (Phase 4 W3-W6) 落地了 novel-fusion 的 8 层架构 + 4 形态分发(Web /
Skill-MCP / single-binary / Electron-evaluation)。ADR-0022 §8 把
V1.7 (Phase 5) 定义为 4 大块:**Tauri 2 桌面壳 + LaTeX 印刷 PDF
pipeline + EPUB + TTS + 封面/插图 + scheduler.py**。

本 ADR 把决策圈推荐的 V1.7 路线转成 4 个 sibling package + 22 条
acceptance gates,作为 W1-W8 subagent 并行分发的契约。

---

## 决策

### 1. 4 个 sibling package 边界

| Package | Layer | 触发场景 | V1.7 sub-sprint |
|---|---|---|---|
| `packages/tauri-shell/` | L7 wrapper | 用户想要"双击桌面图标" | W1-W2 |
| `packages/publishing-latex/` | L8 | 用户要"印刷级 PDF" | W3-W5 |
| `packages/publishing-epub-tts/` | L8 | 用户要"电子书 + 听书" | W6-W7 |
| `packages/publishing-cover-scheduler/` | L8 | 用户要"日更自动发布 + 封面" | W8 |

每个 package 独立 `pyproject.toml` (Python 3.11+) 或 `Cargo.toml`
(Tauri 2 only),互不依赖,沿用 V1.6 fusion-manifest.schema.md v1.0.0。

### 2. Tauri 2 desktop shell (S1, W1-W2)

```
novel-fusion/packages/tauri-shell/
├── Cargo.toml                          ← Rust workspace member
├── tauri.conf.json                     ← window + bundle metadata
├── src/
│   ├── main.rs                         ← spawn uvicorn subprocess
│   ├── tray.rs                         ← system tray (V1.7 W2)
│   └── fs_assoc.rs                     ← .novel-fusion file open (V1.7 W2)
├── icons/                              ← 5 PNG sizes
├── build.sh                            ← ./build.sh → tauri build
└── tests/
    └── smoke.rs                        ← cargo test
```

**关键决策**:复用 V1.6 W6 PyInstaller binary 作为 uvicorn 后端。Tauri 2
只负责"窗口 + 系统集成",不重新打包 Python。理由:包体积 ~5 MB
(vs PyInstaller 单 binary 28 MB);SPA `frontend/dist/` 完全复用;
WebSocket `/ws/.../progress` 自动可用(本地 origin 同一进程)。

### 3. LaTeX 印刷 PDF pipeline (S2, W3-W5)

```
novel-fusion/packages/publishing-latex/
├── pyproject.toml
├── fusion-manifest.json
├── src/publishing_latex/
│   ├── __init__.py
│   ├── pipeline.py        ← main entry: chapters → pdf
│   ├── pandoc.py           ← subprocess wrapper (pandoc binary)
│   ├── templates/         ← 5 个 LaTeX 模板
│   │   ├── novel-classic.tex
│   │   ├── novel-webmodern.tex
│   │   ├── short-story.tex
│   │   ├── anthology.tex
│   │   └── academic-paper.tex
│   ├── bib.py             ← bibliography (noveltools/Long-Novel-GPT)
│   └── toc.py             ← TOC + chapter index
├── tests/
│   ├── test_pipeline.py
│   ├── test_pandoc_wrapper.py
│   ├── test_templates.py  ← 5 templates × 1 fixture
│   └── fixtures/
│       └── sample-novel/  ← 3 章 fixture
└── README.md
```

**关键决策**:依赖外部 `pandoc` + `xelatex`(系统包,不打包到 Python
wheel)。`packages/publishing-latex/pyproject.toml` 声明
`pandoc>=3.1`,`build.sh` 检查 `$PATH` 中是否有 `xelatex`。

### 4. EPUB + TTS pipeline (S3, W6-W7)

```
novel-fusion/packages/publishing-epub-tts/
├── pyproject.toml
├── fusion-manifest.json
├── src/publishing_epub_tts/
│   ├── __init__.py
│   ├── epub.py            ← ebooklib wrapper
│   ├── tts_edge.py        ← Edge TTS (edge-tts Python lib, free)
│   ├── tts_elevenlabs.py  ← ElevenLabs (paid API, V1.7 W7)
│   ├── chapters.py        ← split novel → mp3 per chapter
│   └── covers.py          ← reuse S4 cover fetcher
├── tests/
│   ├── test_epub.py
│   ├── test_tts_edge.py   ← stub the HTTP client
│   ├── test_tts_elevenlabs.py
│   └── fixtures/
└── README.md
```

**关键决策**:
- Edge TTS 默认(免费,无 key);ElevenLabs 付费 API 作为可选项(用户
  在 `.novel-fusion/secrets.yaml` 配置 `ELEVENLABS_API_KEY` 才启用)
- 输出: `.epub` + `.mp3` 文件落到 `<project>/出版/` 目录(沿用 V1.6
  W4 persistent adapter 的目录布局)

### 5. Cover image + scheduler (S4, W8)

```
novel-fusion/packages/publishing-cover-scheduler/
├── pyproject.toml
├── fusion-manifest.json
├── src/publishing_cover_scheduler/
│   ├── __init__.py
│   ├── cover_fetcher.py   ← fal.ai client (Flux Schnell)
│   ├── cover_prompt.py    ← LLM-generated prompt from chapter 1
│   ├── scheduler.py       ← APScheduler cron wrapper
│   └── daily_commit.py    ← auto-commit one chapter per day
├── tests/
│   ├── test_cover_fetcher.py
│   ├── test_cover_prompt.py
│   ├── test_scheduler.py
│   ├── test_daily_commit.py
│   └── fixtures/
└── README.md
```

**关键决策**:
- 封面 prompt 由 LLM(cheap 档,llm-adapter)从第 1 章自动生成
- fal.ai Flux Schnell (~1s, $0.003/image)
- APScheduler cron 配置在 `~/.novel-fusion/scheduler.yaml`
- 默认 daily 00:00 UTC;可在配置里改 weekday + hour

---

## 4. 与 V1.6 的对接面

| V1.6 工件 | V1.7 消费方式 |
|---|---|
| `web-monolith/dist/index.html` + assets | Tauri 2 直接挂载为 `frontendDist` |
| `web-monolith/dist/pyi/novel-fusion.exe` | Tauri 2 spawn 时的 uvicorn 二进制 |
| `web-monolith/src/web_monolith/main.py` uvicorn entrypoint | 同 |
| `web-monolith/src/web_monolith/adapters/memory_persistent.py` L2 dir | 出版 pipeline 写入 `<project>/出版/` |
| `web-monolith/src/web_monolith/adapters/llm_adapter.py` cheap 档 | cover prompt + chapter sumamry |
| `web-monolith/src/web_monolith/ws/progress.py` 4 事件 | 出版 pipeline 进度推送 |
| `skill-pack/src/novel_fusion_skill_pack/mcp_server.py` 8 tools | + 3 新 tools:`export_pdf` / `export_epub` / `tts_chapter` |

---

## 5. 22 acceptance gates(V1.7)

每条独立函数,集成进 `judge §8 acceptance_verify`。V1.6 已列 10 条
(ADR-0022 §9),本 ADR 新增 12 条:

| # | checked_rule | 来源 sub-sprint |
|---|---|---|
| 11 | `tauri_binary_smoke` (cargo build → .exe/.app/.AppImage) | S1 W2 |
| 12 | `tauri_window_opens_index` (双击 → SPA 加载) | S1 W2 |
| 13 | `tauri_tray_works` (system tray 菜单响应) | S1 W2 |
| 14 | `tauri_fs_association` (`.novel-fusion` 双击打开) | S1 W2 |
| 15 | `latex_pdf_smoke` (3 章 → PDF < 30 s) | S2 W5 |
| 16 | `latex_5_templates_render` (5 templates × 1 chapter) | S2 W5 |
| 17 | `latex_bib_resolves` (biblatex 引用全部解析) | S2 W5 |
| 18 | `epub_3_validates` (epubcheck 0 errors) | S3 W7 |
| 19 | `tts_edge_smoke` (1 chapter → .mp3 < 60 s) | S3 W7 |
| 20 | `tts_elevenlabs_optional` (缺 key 不报错) | S3 W7 |
| 21 | `cover_prompt_deterministic_seed` (同输入同 prompt) | S4 W8 |
| 22 | `scheduler_cron_fires` (mock 时间 → 触发 daily_commit) | S4 W8 |

---

## 6. 资源估算

| 维度 | 当前 | V1.7 增量 | 备注 |
|---|---|---|---|
| Lead | 1 | 1(沿用) | |
| IC | 2-3 | **+2**(Rust + devops)| Tauri 2 需 Rust 经验;scheduler 需 cron 经验 |
| Sprint | 4 周/sprint | 8 周 × 1 sprint = 8 周 | 4 个 sub-sprint 内部 2 周一档 |
| 预算 | $5/$20 软硬上限 | +$10(scheduler 7×24) | 沿用 cost.budget.* |
| 工时 | V1.6 末 | W1-W8 各 ~2 IC-week | |

---

## 7. 风险

| # | 风险 | 概率 | 影响 | 对策 |
|---|---|---|---|---|
| R9 | Tauri 2 Rust 学习曲线陡 | 中 | 中 | 先 V1.7 W1 做 spike,然后 W2 实现 |
| R10 | pandoc/xelatex 在 Windows 安装难 | 中 | 中 | build.sh 检查 PATH + 给出 macOS/Linux/Windows 三平台 fallback |
| R11 | Edge TTS rate limit | 低 | 中 | 缓存 chapter hash → mp3;同章重跑命中 |
| R12 | fal.ai 价格波动 | 低 | 低 | API key 配 budget cap,$5/月 |
| R13 | APScheduler 跨平台 timezone | 中 | 低 | 默认 UTC + 用户配置覆盖 |
| R14 | V1.6 + V1.7 共存破坏 L2 目录布局 | 低 | 高 | `<project>/出版/` 命名空间隔离 |
| R15 | MCP tools 增加后 `novel-fusion-mcp` 启动变慢 | 低 | 低 | tool 注册 lazy;首次调用才 import |

---

## 8. W1 并行 subagent 切片(本会话执行)

V1.7 真实工期 8 周。本会话执行**4 个 W1 切片并行**(每 subagent 一份):

| Subagent | Package | 交付物 |
|---|---|---|
| A | `tauri-shell` | Cargo.toml + src/main.rs + tauri.conf.json + 5 tests + `dist/` 复用 + uvicorn spawn |
| B | `publishing-latex` | pyproject + src/pipeline.py + src/pandoc.py + 1 模板 + 5 tests |
| C | `publishing-epub-tts` | pyproject + src/epub.py + src/tts_edge.py + src/tts_elevenlabs.py + 5 tests |
| D | `publishing-cover-scheduler` | pyproject + src/cover_fetcher.py + src/scheduler.py + 5 tests |

每个 subagent 完成后,主 session 跑全量回归确认无破坏,然后等
V1.6 决策圈批准后进入 W2+。

---

## 引用

- 前置 ADR:[ADR-0022](0022-phase4-web-monolith-w4-w6-plan.md)
- V1.6 decision-handoff:[V1.6-20260704/decision-handoff.md](../../.workspaces/skill-evolution/skill_repo/fused/novel-fusion/V1.6-20260704/decision-handoff.md)
- V1.6 RELEASE-NOTES:[V1.6-20260704/RELEASE-NOTES.md](../../.workspaces/skill-evolution/skill_repo/fused/novel-fusion/V1.6-20260704/RELEASE-NOTES.md)
- ADR-0001(8 层架构)、ADR-0020(Phase 0 设计包)、ADR-0003 §11(触发条件)