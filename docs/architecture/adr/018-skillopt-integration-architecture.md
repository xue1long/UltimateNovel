# ADR-018: SkillOpt 集成架构 — V1.1.1 第 4 个 Factory 角色 trainer_agent

> **状态**: 已采纳（V1.1.1）
> **日期**: 2026-07-02
> **影响范围**: `.claude/agents/skill-evolution-trainer.md`（NEW）+ `scripts/skillopt_runner.py`（NEW）+ `scripts/check_skillopt_metadata.py`（NEW）+ `scripts/factory_paths.py`（追加 `SKILL_REPO_TRAINED_DIR`）+ `scripts/check_skill_repo_layout.py`（追加 `validate_trained_layer`）+ `.claude/rules.json`（加 `evolution_factory.skillopt_train.*`）+ `orchestrator.md`（Factory 路由表）+ `executor.md`（V1.1.1 Trainer 分支）
> **外部依赖**: `C:\Users\HP\SkillOpt`（microsoft/SkillOpt v0.1.0，Python 3.10+）
> **升级类型**: MINOR（业务层新增，不动 shared/ 7 契约）

## 背景

V1.1 工厂挂载（ADR-009）覆盖了"技能进化工厂"的 3 个核心动作：

| 动作 | 角色 | 入口 |
|---|---|---|
| 单 Skill 参数/规则微调 | Refine | 用户显式 |
| 多 Skill 融合 | Fusion | 用户显式 |
| 多 Skill 编排 | Workflow | 用户显式 |

但**"数据驱动训练 Skill"** 这条路径未覆盖：训练 = 在 baseline 基础上用 rollout→reflect→bounded edit 多 epoch 跑出更优 `best_skill.md`，由一个外部 LLM 优化器担任"教练"，产物是单个改写后的 Skill 文档（300-2000 tokens）。

外部工具 `microsoft/SkillOpt` v0.1.0（已部署在 `C:\Users\HP\SkillOpt`）正好提供这条路径。V1.1.1 决定挂载它。

## 决策

### 1. 第 4 个 Factory 子角色: `skill-evolution-trainer`

新 subagent `.claude/agents/skill-evolution-trainer.md`（~200 行，镜像 refine 模式）：

- **三权定位**: SUGGEST 权，起草 ChangePlan；签发仍归 `skill-evolution-judge`
- **operator**: `trainer_agent`（per ADR-017 V1.1.1 close-gap）
- **写 `change_plan`**: `modify_action="rule_append"`（语义借用，见 §"为什么复用 rule_append"）+ `factory_metadata.kind="skillopt_train"`
- **不写 `judge_result` / `execute_result`**（与 Refine / Fusion / Workflow 一致）
- **产物位置**: `.workspaces/skill-evolution/skill_repo/trained/<skill_id>/<task_id>/`
- **不修改 `core_body`**（pre_write_hook 硬拦截 + executor 写后 diff 双层保险）

### 2. 为什么复用 `modify_action="rule_append"`（不新增 `action.kind="skill_train"`）

| 候选 | 代价 | 收益 |
|---|---|---|
| **A. 复用 `rule_append`**（本方案） | 0 契约改动 | 立即可用 |
| B. 新增 `action.kind="skill_train"` | 改 `shared/JudgeResult.schema.md §2.1`，5 Agent sync + 48h 冷静期 + ≥1 周兼容窗口 | executor 显式分支，语义清晰 |

**本方案选 A**：executor 不看 `action.kind` 路由（看 `context.factory_kind`），不影响业务流；后期 V1.2 可平滑升级到 B。

**factory_metadata 强制带 `modify_action_reused: "rule_append"` 字段** + `kind: "skillopt_train"` 双标识，auditor 按 `factory_metadata.kind` 过滤不受 action.kind 混淆影响。

### 3. Runner 协议（`scripts/skillopt_runner.py`）

subprocess 包装 `C:\Users\HP\SkillOpt\.venv\Scripts\skillopt-train.exe`：

```
python scripts/skillopt_runner.py \\
    --config <yaml> --backend <mock|azure_openai|...> \\
    --output-dir <skill_repo/trained/<id>/<task_id>/> \\
    --baseline-hash sha256:<64 hex> \\
    --max-iterations <N> --max-wall-time <sec> --max-cost-usd <usd> \\
    [--baseline-md <path>]   # 用于 core_body 写后 diff
```

**退出码契约**（供 executor 解析）：
- `0` = 训练成功（已落 `skill.md` / `metadata.json` / `skillopt_metrics.json`）
- `2` = core_body 触达（executor 写后 diff 校验产出）
- `3` = 超时（> max_wall_time_sec + buffer）
- `4` = API 成本超额
- `5` = SkillOpt 子进程失败（rc != 0）
- `6` = backend 黑名单
- `7` = 参数校验失败
- `8` = core_body 写后 diff 校验失败（runner 直接产出）
- `99` = 未知错误

**stdout 末尾**产 `=== SKILLOPT_RUNNER_RESULT_JSON ===` 分隔符 + JSON 摘要（含 `skill_md_sha256` / `wall_time_sec` / `api_cost_usd` / `iterations_completed` / `gate_passed` / `core_body_diff_bytes=0`）。

**写后 core_body diff 校验**（`--baseline-md` 提供时）：从 baseline 提取 `## Core Body` 段，与 trained `skill.md` 的同名段做 byte-level 比对；不一致 → 立即删 `skill.md` + 退出 8 + 触发 executor 的 `failed_check="core_body_touched"` 拦截。

### 4. ADR-011 修订条款：增 `trained/` 第 5 层

`skill_repo/` 目录从 4 层扩到 5 层：

```
.workspaces/skill-evolution/skill_repo/
├── raw/                                    # baseline,只读
├── iterations/                             # Refine 任务产出
├── fused/                                  # Fusion 任务产出
├── _deprecated/                            # V1.1.0 M5 auto_archive(ADR-016)
└── trained/                                # V1.1.1 新增:Trainer 任务产出  ← 修订条款
    └── <skill_id>/
        └── <task_id>/
            ├── skill.md                    # best_skill.md 拷贝(300-2000 tokens)
            ├── metadata.json               # {baseline_hash, factory_kind, final_hash, trained_at, ...}
            ├── skillopt_metrics.json       # {baseline_score, final_score, gate_passed, regression_suite, ...}
            └── comparison.md               # 可选:before/after diff vs baseline
```

**为什么新加一层而不是复用 `iterations/`**：

| 维度 | 复用 `iterations/` | 新增 `trained/`（本方案）|
|---|---|---|
| 语义清晰度 | "Refine / Train 都改一个 Skill" | Train 产物是**完整文档**，Refine 产物是**diff** |
| 审计粒度 | auditor 难区分 Refine vs Train | `metadata.factory_kind` 一目了然 |
| 与 SkillOpt 文档对齐 | 文档本身是 `best_skill.md` 而非 `from-to.md` | `trained/<id>/<task_id>/skill.md` 直对 SkillOpt 命名 |
| rollback 路径 | Refine rollback = 回退 patch | Train rollback = 删整个 trained/ 子目录 |
| cost | 不改 factory_paths | factory_paths + check_skill_repo_layout 加约 30 行 |

**代价**：`factory_paths.py` 增 `SKILL_REPO_TRAINED_DIR` 常量（约 5 行）+ `check_skill_repo_layout.py` 增 `validate_trained_layer()`（约 30 行）+ `pre_write_hook.py` 的 `ALLOWED_WRITE_PREFIXES` 已涵盖（`skill_repo/trained/` 在 `.workspaces/skill-evolution/` 下）。

### 5. 验收门控:judge §8 acceptance_verify 13 条规则

`evaluation_report.checked_rules[]` 必含：

| # | 规则 | 含义 | 数据源 |
|---|---|---|---|
| 1 | `baseline_hash_match` | `factory_metadata.baseline_hash` == `skill_repo/raw/<id>/<v>.md` SHA-256 | 文件 hash |
| 2 | `skillopt_metrics_present` | `skillopt_metrics.json` 存在 + 合法 JSON | 文件存在 |
| 3 | `gate_passed` | `skillopt_metrics.gate_passed == true` | SkillOpt runner 输出 |
| 4 | `min_improvement_pct_met` | (final − baseline) / baseline × 100 ≥ rules 阈值 | metrics |
| 5 | `regression_suite_pass` | `regression_suite.pass_rate` ≥ 阈值 | metrics |
| 6 | `regression_suite_regressions_below_cap` | regressions ≤ 阈值 | metrics |
| 7 | `iterations_within_budget` | `iterations_completed` ≤ max_iterations | metrics |
| 8 | `wall_time_within_budget` | `wall_time_sec` ≤ max_wall_time_sec | metrics |
| 9 | `api_cost_within_budget` | `api_cost_usd` ≤ max_api_cost_usd | metrics |
| 10 | **`core_body_unchanged`** | executor 写后 diff:`skill.md` vs `baseline.md` 的 `core_body` 段必须 0 字节差异 | 写后 diff（优先级最高）|
| 11 | `skill_md_size_in_range` | 300 ≤ tokens(skill.md) ≤ 2000 | 文件 size |
| 12 | `skill_md_well_formed` | 含 frontmatter + 1 H1 + ≥ 1 section | 解析 |
| 13 | `factory_metadata_schema_valid` | `check_skillopt_metadata.py` 整体 PASS | checker |

**reject 条件**：任意规则失败（**尤其 `core_body_unchanged` 失败 = ADR-001 违规**）；`gate_passed = false`（SkillOpt 自身门控未过，judge 不覆盖）；`baseline_score < min_baseline_score`（默认 0.50，不从过弱 baseline 训）。

### 6. 回滚路径

`scripts/factory_paths.py --rollback <task_id>` 需扩到 `factory_kind="skillopt_train"`：

1. 删 `.workspaces/skill-evolution/skill_repo/trained/<id>/<task_id>/` 整个子目录
2. 恢复 `skill_repo/raw/<id>/<v>.md` 链接（无破坏性）
3. 写 `audit_record.stage="rollback"` + `operator="audit_agent"`
4. 通知 orchestrator

## 零 shared/ 7 契约改动声明

本方案**完全不动** shared/ 7 份契约（MESSAGE-BUS / TASK-MESSAGE-SCHEMA / JudgeResult.schema / RULE-FILE-CONVENTION / WORKFLOW / ACCEPTANCE-CRITERIA / GRAPHIFY-CONVENTION）。

实现方式：
- `context.factory_kind` 是 string passthrough，bus 不做 schema 校验（已确认，见 `scripts/bus.py:load_all_tasks`）
- `action.kind` 复用 `"rule_append"`，executor 改用 `context.factory_kind` 路由（per §3 决策）
- `evaluation_report.checked_rules[]` 13 条全部进 `factory_metadata` 子字段，不进 `judge_result` 核心 12 字段

V1.2 可选升级路径：
- 升级 `factory_kind` 为 enum 落到 `shared/TASK-MESSAGE-SCHEMA.md §2`（需 5 Agent sync + 48h 冷静期）
- 升级 `action.kind` 加 `"skill_train"` 显式分支（需 5 Agent sync + 48h 冷静期）
- Mavis 模式镜像 trainer（`agents/skill-evolution-trainer/agent.md`）

## 副作用与缓解

| 副作用 | 触发场景 | 缓解 |
|---|---|---|
| `action.kind="rule_append"` 误导 Refine 审计 | auditor 看到 rule_append 但 factory_kind=skillopt_train | `factory_metadata.modify_action_reused: "rule_append"` 显式标注 + auditor 按 `factory_metadata.kind` 过滤 |
| SkillOpt subprocess 超时 / 跑飞 / OOM | LLM 训练 API 不稳定 | runner 强制 `--max-wall-time` + `runner_timeout_buffer_sec` 300s + mock backend 默认 + forbidden_backends 排除 shell-out 类型 + 退出码 3/4/5 区分超时 / 超额 / 子进程失败 |
| `best_skill.md` 误改 `core_body` | SkillOpt rollout 改了 core_body section | (a) `core_body_protected=true` 必填; (b) runner 写后 diff `core_body` 段 0 字节差异必须满足; (c) judge §8 `core_body_unchanged` 最高优先级规则 |
| `trained/` 第 5 层与 ADR-011 §4 冲突 | ADR-011 原文写"三级目录" | 本 ADR §4 显式声明修订条款,合规追溯 |
| `factory_paths.py --rollback` 不支持 skillopt_train | 训练失败需回滚 | Phase 5 同步扩 `--rollback` 路径分支(本 ADR §5 末段 + ADR-019 §回滚路径) |
| 新 operator `trainer_agent` 跨 V1.0 老代码不认 | V1.0 时期 task 走老 bus | V1.1.1 close-gap(ADR-017)同步加 operator,向前兼容 |

## 与其他 ADR 的关系

- **遵循 ADR-001（三权分立）**: trainer 仅 SUGGEST,签发仍归 judge,执行仍归 executor
- **遵循 ADR-002（规则唯一源）**: 全部阈值进 `.claude/rules.json:evolution_factory.skillopt_train.*`
- **遵循 ADR-003（11 状态机）**: trainer 写 `change_plan` 走完全相同的 11 状态流水线
- **遵循 ADR-009（Factory 挂载策略）**: 本 ADR 是 ADR-009 §"4 个新 subagent"的 V1.1.1 增量(补 trainer 第 4 个)
- **遵循 ADR-010（6 模块复用）**: factory_metadata 挂在 `change_plan` 已有子字段
- **修订 ADR-011**: §4 增 `trained/` 第 5 层(本 ADR §4)
- **配套 ADR-017**: trainer_agent 进 `state_machine.VALID_OPERATORS`
- **配套 ADR-019**: 13 条 checked_rules 详细定义 + runbook 步骤

## 待办

- [x] `.claude/agents/skill-evolution-trainer.md` 写完(V1.1.1)
- [x] `scripts/skillopt_runner.py` 写完 + dry-run 验证(V1.1.1)
- [x] `scripts/check_skillopt_metadata.py` 写完 + 16/16 PASS(V1.1.1)
- [x] `factory_paths.py` 增 `SKILL_REPO_TRAINED_DIR`(V1.1.1)
- [x] `check_skill_repo_layout.py` 增 `validate_trained_layer`(V1.1.1)
- [x] `orchestrator.md` 增 V1.1+ Factory 派发表(V1.1.1)
- [x] `executor.md` 增 V1.1.1 Trainer 执行分支(V1.1.1)
- [x] `.claude/rules.json` 加 `evolution_factory.skillopt_train.*` + version 1.1.1(V1.1.1)
- [ ] `factory_paths.py --rollback` 扩到 `factory_kind="skillopt_train"`(V1.1.2 候选)
- [ ] Mavis 模式镜像 trainer(`agents/skill-evolution-trainer/agent.md`)(V1.1.2 候选)
- [ ] V1.2 `factory_kind` 升级 enum 进 shared/(待 V1.2 5 Agent sync)
