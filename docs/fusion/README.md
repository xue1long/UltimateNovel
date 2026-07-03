# novel-fusion 融合任务 · 文档入口

> **任务状态**: Phase 0 决策圈评审中（V1.2）
> **任务 ID**: `phase-0-design`
> **发起时间**: 2026-07-03
> **作者**: skill-evolution-fusion（受 orchestrator 调度）

---

## 任务产出位置

按 `docs/architecture/adr/011-skill-repo-three-tier-layout.md` 与 `docs/FACTORY-CONVENTION.md` 的约定，所有 fusion 任务产出统一放在 `.workspaces/skill-evolution/skill_repo/fused/<merged_skill>/<task_id>/` 下。

**本次任务产出**:

```
.workspaces/skill-evolution/skill_repo/fused/novel-fusion/phase-0-design/
├── decision-package.md          ← 🆕 V1.2 决策圈投票材料（5-7 分钟）
├── novel-fusion-design.md       ← 主设计文档（22 项目矩阵 + 8 层架构 + 5 阶段路线）
├── license-audit.md             ← LICENSE 核实（22 项目全量）
├── fusion-manifest.schema.md    ← Fusion Manifest JSON Schema
├── ai-tic-unified-rule-table.md ← 去 AI-tell 统一规则表（59 行）
├── diagrams/
│   └── sequence-diagrams.md     ← 5 张 Mermaid 时序/数据流图
├── rules-json-patch/            ← 🆕 Phase 0→1 的可执行 patch 包
│   ├── evolution_factory.additions.json
│   ├── apply_patch.py            ← 实测通过（20/20 PASS）
│   ├── rollback_patch.py         ← 实测回滚成功
│   └── README.md
├── task.json                     ← 任务元数据（含 11 项开放问题 + Phase 0 验证记录）
├── manifest.md                   ← checker 自动补充（check_skill_repo_layout）
└── metadata.json                 ← checker 自动补充（含 baseline_hash 占位）
```

## 决策骨架

正式决策记录保留在 `docs/architecture/adr/`：

- [ADR-020: novel-fusion — 22 个 AI 小说项目融合架构决策](../architecture/adr/020-novel-fusion-architecture.md)
- 🆕 [ADR-021: novel-fusion V1.3 Phase 1 实施设计](../architecture/adr/021-novel-fusion-phase1-implementation.md) — L1/L2/L3 详细包结构 + 13 条 checked_rules + 4 周 sprint 排期

## 关联契约

- `docs/FACTORY-CONVENTION.md` — Factory 6 模块复用 + 任务生命周期
- `docs/runbooks/fusion-task-lifecycle.md` — Fusion 任务 11 状态流转
- `docs/architecture/adr/011-skill-repo-three-tier-layout.md` — 三层布局（raw / trained / fused）

## 当前任务状态

| 阶段 | 状态 | 备注 |
|---|---|---|
| Phase 0 · LICENSE + Manifest + AI-tic + 时序图 + ADR-020 + ADR-021 | ✅ 已交付 | 见上方 6 件核心工件 |
| Phase 0 · V1.2 决策圈投票 | ⏳ 待发起 | 11 项开放问题待答 |
| Phase 1 · L1/L2/L3 实施 | 📅 V1.3 sprint | 需 Phase 0 通过 + 4 周工期 |

## Phase 0 完成度

- [x] LICENSE 核实（22 项目，12 HIGH / 3 MEDIUM / 7 LOW）
- [x] Fusion Manifest Schema + 3 实例 + 10 校验规则
- [x] AI-tic 统一规则表（67 → **59 行** / 8 类 / 26 HARD + 31 SOFT + 2 INFO）
- [x] 8 层栈时序图（5 张 Mermaid）
- [x] ADR-020 决策骨架（已加 Phase 0 实证段）
- [x] ADR-021 Phase 1 实施设计（L1/L2/L3 包结构 + 13 条 checked_rules）
- [x] rules.json patch 包（apply + rollback 脚本 + 实测 20/20 PASS 闭环验证）
- [ ] V1.2 决策圈双签
- [ ] rules.json patch 落地（ai_tic_caps 段）
- [ ] `scripts/check_fusion_manifest.py` checker