# ADR-011: 技能仓库三级目录布局(.workspaces/skill-evolution/skill_repo/)

> **状态**:已采纳(V1.1 引入)
> **日期**:2026-07-01
> **影响范围**:基础设施层(仓库目录 / .gitignore / Warehouse Agent)

## 背景

V1.1 进化工厂需要管理三类 Skill 产物:

1. **原始 Skill**(从 Mavis 旧版或外部复制进来的 baseline)
2. **迭代后 Skill**(Refine 任务的产出)
3. **融合产物 Skill**(Fusion 任务的产出,可能是 2+ 个原始 Skill 的合并)

三类产物需要清晰分离存储,既要支持版本回滚,又不能污染 git 仓(沙箱产物可能 GB 级)。

候选方案有三:

| 方案 | 描述 | 优点 | 缺点 |
|---|---|---|---|
| **A · 三级目录 + gitignored(本次决策)** | `.workspaces/skill-evolution/skill_repo/{raw,iterations,fused}/` | git 仓零污染 / 路径清晰 / 版本可追溯 | 仓库内容不入版本控制,首次部署需手工复制 baseline |
| **B · git 仓内 + LFS** | `skill_repo/{raw,iterations,fused}/` 入 git + Git LFS 管理大文件 | 入版本控制 / 可审计 | LFS 配额 / 仓库膨胀 / 大文件不擅长版本控制 |
| **C · 全入数据库** | 用 SQLite/PostgreSQL 存 Skill 内容 + 关系 | 结构化最强 / 关系查询 | 引入新依赖 / 增加运维成本 / 偏离 V1.0 文件系统传统 |

## 决策

**采用方案 A:三级目录 + gitignored**。

### 1. 目录结构

```
.workspaces/skill-evolution/skill_repo/
├── raw/                                    # 原始 Skill(baseline,不可改)
│   └── <skill_id>/
│       ├── <version>.md                    # Skill 源码(Markdown + frontmatter)
│       └── <version>.sha256                # SHA-256 校验
│
├── iterations/                             # Refine 任务的迭代版
│   └── <skill_id>/
│       └── <task_id>/
│           ├── <from_version>-<to_version>.md
│           ├── patch.diff                  # 相对 baseline 的 diff
│           └── metadata.json               # {factory_kind, baseline_hash, delta_scope, ...}
│
└── fused/                                  # Fusion 任务的融合产物
    └── <merged_skill_id>/
        └── <task_id>/
            ├── merged.md                   # 融合后 Skill 源码
            ├── manifest.md                 # 子能力清单 + 来源追溯
            └── metadata.json               # {source_skills, common_dependencies, manifest_path, ...}
```

### 2. 三级目录职责

| 目录 | 写入方 | 读出方 | 修改规则 |
|---|---|---|---|
| `raw/` | warehouse Agent(orchestrator 兼) | Refine / Fusion / Auditor | **只读**(baseline 不可改) |
| `iterations/` | Refine Agent(经 Judge §8 + Executor 落地) | Workflow Builder / Auditor / 用户 | append-only(每个 task_id 子目录只追加,不删) |
| `fused/` | Fusion Agent(经 Judge §8 + Executor 落地) | Workflow Builder / Auditor / 用户 | append-only(同上) |

### 3. `.gitignore` 追加

```gitignore
# V1.1 Factory 三级目录(skill_repo/ 全部 gitignored)
.workspaces/skill-evolution/skill_repo/

# V1.1 知识库(运行时累积,不入仓)
.workspaces/skill-evolution/knowledge/skill_registry/
.workspaces/skill-evolution/knowledge/vector_index/
.workspaces/skill-evolution/knowledge/fulltext_index/
.workspaces/skill-evolution/knowledge/fusion_candidates/
.workspaces/skill-evolution/knowledge/workflow_patterns/

# V1.1 沙箱 + 工作流 + 流水
.workspaces/skill-evolution/sandbox/
.workspaces/skill-evolution/workflow_config/
.workspaces/skill-evolution/evolution_log/
```

### 4. 版本回滚策略

每个 `iterations/<skill_id>/<task_id>/` 是**不可变快照**。回滚流程:

```bash
# 列出某 Skill 的所有迭代版本
python scripts/factory_paths.py --list-iterations docx

# 回滚到指定 task_id 之前的版本
python scripts/factory_paths.py --rollback docx --to-task evolve-20260630-a1b2c3
```

回滚操作本身通过 Executor 走 L1 param_update 流程(经 judge 签发),不直接改文件。

### 5. 与 skill_registry/ 的关系

`skill_repo/iterations/<skill_id>/<task_id>/metadata.json` 是 Skill 源码的"物理副本"。

`.workspaces/skill-evolution/knowledge/skill_registry/<skill_id>.json` 是 Skill 能力的"逻辑索引"。

两者通过 `task_id` 关联:

```json
// skill_registry/<skill_id>.json 中:
{
  "skill_id": "docx",
  "version": "1.4.2",
  "evolution_history": [
    {
      "task_id": "evolve-20260630-a1b2c3",
      "from_version": "1.4.0",
      "to_version": "1.4.2",
      "physical_ref": "skill_repo/iterations/docx/evolve-20260630-a1b2c3/1.4.0-1.4.2.md"
    }
  ]
}
```

物理副本与逻辑索引分离,确保知识库(Gitignored)与实际产物(Gitignored)双轨可追溯。

### 6. pre_write_hook 保护

`scripts/pre_write_hook.py:23-25` 的 `ALLOWED_WRITE_PREFIXES` 扩 4 个新目录:

```python
ALLOWED_WRITE_PREFIXES = (
    ".workspaces/skill-evolution/",  # 原有
    # V1.1 新增(本目录结构内全允许):
    # - skill_repo/iterations/  Refine Agent 可写
    # - skill_repo/fused/       Fusion Agent 可写
    # - skill_repo/raw/         warehouse Agent 一次性写
    # - sandbox/                Refine/Fusion/Evaluate 可写
    # - workflow_config/        Workflow Builder 可写
    # - evolution_log/          任意 Agent 可 append
    # - knowledge/skill_registry/  warehouse Agent 可写
)
```

注意:`skill_repo/raw/` 虽在 ALLOWED 列表内,但实际上由 prompt + audit_record 联合约束"baseline 不可改"——任何 Refine 任务**只能写 `iterations/` 而不能写 `raw/`**,违规则 audit 留痕 + 后续审计剔除。

## 理由

### 1. git 仓零污染原则

V1.0 已经把 `.workspaces/` 整体 gitignored(`.gitignore` 第 70 行)。沿用同一约定,所有 Factory 产物都不入仓,避免:
- 仓库体积膨胀(沙箱 output/ 可能 GB 级)
- 历史回滚粒度丢失(git reset 会删 .workspaces/ 全部)
- 跨机器同步成本(无需 git pull .workspaces/)

### 2. 三级目录与 7 角色职责对齐

| 目录 | 对应 Factory 角色 | 写入约束 |
|---|---|---|
| `raw/` | Warehouse Manager(orchestrator 兼) | 一次性 baseline 写入,后续只读 |
| `iterations/` | Refine Agent | append-only,每 task 一份 |
| `fused/` | Fusion Agent | append-only,每 task 一份 |

三级清晰映射 Factory 7 角色中的 3 个核心角色(Refine / Fusion / Warehouse)。

### 3. 版本回滚的最小爆炸半径

每次 Refine/Fusion 任务落地的产物都是独立 task_id 子目录。回滚时:
- 不影响其他 task 的产物
- 不影响 raw/ baseline
- 不需要 git revert(文件级 rollback)

### 4. 与 V1.0 `~/.mavis/agents/skill-evolution-shared/proactivity/graph/` 兼容

V1.0 Mavis 模式下,产物路径在 `~/.mavis/agents/skill-evolution-shared/proactivity/`。V1.1 Claude Code 模式下,产物路径在 `.workspaces/skill-evolution/`。

**双模式路径映射**(由 `scripts/factory_paths.py` 集中管理):

| V1.0 Mavis 路径 | V1.1 Claude Code 路径 |
|---|---|
| `~/.mavis/agents/skill-evolution-shared/proactivity/graph/graph.json` | `.workspaces/skill-evolution/knowledge/graph-cache/graph.json` |
| `~/.mavis/agents/skill-evolution-shared/proactivity/cost.jsonl` | `.workspaces/skill-evolution/proactivity/cost.jsonl`(沿用 V1.0) |
| `~/.mavis/agents/skill-evolution-shared/proactivity/session-state.md` | `.workspaces/skill-evolution/proactivity/session-state.md`(沿用 V1.0) |

## 副作用与缓解

| 副作用 | 触发场景 | 缓解 |
|---|---|---|
| 首次部署需手工复制 baseline | 新机器 clone 仓库后 `.workspaces/skill-evolution/skill_repo/raw/` 为空 | `scripts/seed_skill_repo.sh/.ps1` 从配置源复制 |
| 沙箱 + 仓库 + 知识库体积膨胀 | 长时间运行后 `.workspaces/` 可能达 GB 级 | `.gitignore` 已排除 + `scripts/factory_sandbox_clean.py --older-than 30d` 周期清理 |
| 双模式路径不同导致代码重复 | 同一段代码在 Mavis 与 Claude Code 模式下路径不同 | `scripts/factory_paths.py` 集中管理,运行时按环境变量切换 |

## 与其他 ADR 的关系

- **遵循 ADR-009(Factory 挂载策略)**:本 ADR 是 ADR-009 §"基础设施层"的细化
- **遵循 ADR-010(6 模块复用)**:本 ADR 的 `metadata.json` 内容挂在 `change_plan.factory_metadata` 子字段
- **遵循 ADR-005(Graphify 辅助证据)**:`graph-cache/graph.json` 与 skill_registry/ 双向引用

## 待办

- [ ] M3 完成后验证三级目录全部创建 + `.gitignore` 包含
- [ ] M4 完成后写 `scripts/seed_skill_repo.sh/.ps1`
- [ ] M5 完成后验证 Refine / Fusion / Workflow 三个 e2e 任务能落产物到正确目录
- [ ] M5 完成后更新 ADR-011 状态为"已归档"