# Changelog

All notable changes to `novel-fusion` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
A pre-1.0 suffix (`-frame`, `-alpha`, `-beta`, `-rc`) signals framework-only or
non-production releases.

## [0.1.1-ultimate-absorption] - 2026-07-03

### Added
- `docs/competitive-analysis.md` — vs UltimateNovel 对照 + 5 个缺口的吸收决策
- 5 个 Phase 1-5 吸收点登记：
  - neuro-book (L6 markdown-only backend) — Phase 1 完成后
  - theme_agent (L4 webnovel hot-topic analysis) — Phase 2
  - 静态资产 + 世界线分支 (L2 Memory 扩展) — Phase 3
  - obsidian-bridge (L7 Skill pack) — Phase 4
  - scheduler.py (L8 Publishing cron) — Phase 5

### Noted
- novel-fusion ~80% 覆盖 UltimateNovel 主张
- 4 个伪缺口（UltimateNovel 主张但 novel-fusion 已覆盖）：百万字不崩 / Token 60% 节省 / NKB+记忆+Agent+自进化 / 小白+量产+本地离线
- novel-fusion 独有：Fusion Manifest Schema / LICENSE 核实 / rules.json patch / 2 轮 audit / 9 决策材料
- 不整体采纳 UltimateNovel（marketing 味重 / License 风险 / 已重复造轮子）

### Reference
- Source: `D:\下载\UltimateNovel 终极AI小说系统｜完整定稿方案（含全部开源仓库溯源）.md` (NOT included in this repo)
- Analysis: `docs/competitive-analysis.md`

## [0.1.0-frame] - 2026-07-03

### Added
- 8-layer architecture documentation (docs/novel-fusion-design.md)
- Fusion Manifest JSON Schema v1.0.0 (docs/fusion-manifest.schema.md)
- AI-tic unified rule table: 59 rules (26 HARD / 31 SOFT / 2 INFO) (docs/ai-tic-unified-rule-table.md)
- LICENSE audit of 22 source projects (docs/license-audit.md)
- 5 Mermaid sequence diagrams (docs/diagrams/sequence-diagrams.md)
- rules.json patch for skill-evolution-studio integration (docs/rules-json-patch/)
- 3 package skeletons: llm-adapter, memory, workflow-engine (stubs only)
- scripts/check_fusion_manifest.py (10-rule validator)

### Note
This is a FRAMEWORK release. No business logic implemented yet.
See docs/novel-fusion-design.md §6 for the 5-phase roadmap.
V1.2 decision-circle vote pending in skill-evolution-studio/.workspaces/.

<!-- Co-Authored-By: Claude <noreply@anthropic.com> -->