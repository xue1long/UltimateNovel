# ADR-019: SkillOpt Trainer 验收 + Runbook — V1.1.1 验收门控

> **状态**: 已采纳（V1.1.1）
> **日期**: 2026-07-02
> **影响范围**: `judge §8 acceptance_verify` 13 条规则 + `docs/runbooks/skillopt-trainer-lifecycle.md`
> **升级类型**: MINOR（业务层新增，不动 shared/ 7 契约）

## 背景

V1.1.1 trainer 子角色（ADR-018）签发 `change_plan.factory_metadata.kind="skillopt_train"` 后，judge §8 acceptance_verify 必须有**专门针对 SkillOpt 训练产物的验收门控**，否则会出现：

- best_skill.md 看着"提升"但实际退化了（runner 报 improvement 但 task 不该 accept）
- core_body 段被 SkillOpt rollout 误改（per ADR-001 绝对禁区）
- API 成本 / 训练时长 / 迭代轮数超 budget（per ADR-002 规则唯一源）

13 条 `checked_rules[]` 必须在 `judge_result.evaluation_report.checked_rules[]` 字段中显式列出，每条对应一个**机器可校验的事实**，不能是主观判语。

## 决策

### 13 条 `checked_rules[]` 完整定义

| # | 规则 ID | 含义 | 校验来源 | reject 严重度 |
|---|---|---|---|---|
| 1 | `baseline_hash_match` | `factory_metadata.baseline_hash` == `skill_repo/raw/<id>/<v>.md` 的实际 SHA-256（`sha256:<64 hex>`）| `hashlib.sha256(baseline_md.read_bytes()).hexdigest()` | L4（baseline 溯源失败,数据不完整）|
| 2 | `skillopt_metrics_present` | `skill_repo/trained/<id>/<task_id>/skillopt_metrics.json` 存在 + 合法 JSON + 含 6 必填字段 | `json.loads(metrics_path.read_text())` + 字段检查 | L4（runner 未正常落 metrics）|
| 3 | `gate_passed` | `metrics.gate_passed == true`（SkillOpt 自身验证门控通过）| `metrics["gate_passed"]` | L1（SkillOpt 训练失败,judge 不覆盖）|
| 4 | `min_improvement_pct_met` | (final_score − baseline_score) / baseline_score × 100 ≥ `rules.evolution_factory.skillopt_train.min_improvement_pct`（默认 1.0）| `metrics["final_score"]` / `metrics["baseline_score"]` | L2（提升幅度不达标）|
| 5 | `regression_suite_pass` | `metrics.regression_suite.pass_rate` ≥ `rules.evolution_factory.skillopt_train.min_regression_suite_pass_rate`（默认 1.0）| `metrics["regression_suite"]["pass_rate"]` | L2（回归套件不达标）|
| 6 | `regression_suite_regressions_below_cap` | `metrics.regression_suite.regressions` ≤ `rules.evolution_factory.skillopt_train.max_regression_suite_regressions`（默认 0）| `metrics["regression_suite"]["regressions"]` | L2（引入新回归）|
| 7 | `iterations_within_budget` | `metrics.iterations_completed` ≤ `rules.evolution_factory.skillopt_train.max_iterations`（默认 16）| `metrics["iterations_completed"]` | L1（超 budget 训练）|
| 8 | `wall_time_within_budget` | `metrics.wall_time_sec` ≤ `rules.evolution_factory.skillopt_train.max_wall_time_sec`（默认 7200 = 2h）| `metrics["wall_time_sec"]` | L1（超时）|
| 9 | `api_cost_within_budget` | `metrics.api_cost_usd` ≤ `rules.evolution_factory.skillopt_train.max_api_cost_usd`（默认 5.0 USD/任务）+ 同时 ≤ `rules.cost.budget.per_task_usd_hard_cap`（默认 20.0）| `metrics["api_cost_usd"]` | L1（API 成本超额）|
| 10 | **`core_body_unchanged`** | `skill_repo/trained/<id>/<task_id>/skill.md` 的 `## Core Body` 段与 `skill_repo/raw/<id>/<v>.md` 同名段 byte-level 差异为 0 | 写后 diff（executor 跑）+ 字段 `metadata.core_body_diff_bytes == 0` | **L4**（**ADR-001 绝对禁区违规,最高优先级**）|
| 11 | `skill_md_size_in_range` | 300 ≤ tokens(skill.md) ≤ 2000（SkillOpt 设计约束,见 README §Overview）| `len(skill_md.read_text()) / 4`（粗估）| L2（产物过小/过大）|
| 12 | `skill_md_well_formed` | 含 frontmatter (`---\n...\n---`) + 至少 1 个 `# ` H1 + 至少 1 个 `## ` H2 | regex 解析 | L2（格式损坏）|
| 13 | `factory_metadata_schema_valid` | `scripts/check_skillopt_metadata.py` 整体 PASS | 子 checker 调用 | L4（schema 不合规,需 trainer 重写 ChangePlan）|

### 优先级与 reject 严重度

| 严重度 | 触发的规则 | reject 动作 |
|---|---|---|
| **L4** | 1 / 2 / 10 / 13 | audit_record 标 `result=rejected, level=L4` → 走 human_review 通道,永久等待 |
| L2 | 4 / 5 / 6 / 11 / 12 | audit_record 标 `result=rejected, level=L2` → 可重试(trainer 重新起草 ChangePlan) |
| L1 | 3 / 7 / 8 / 9 | audit_record 标 `result=rejected, level=L1` → SkillOpt 自身或 runner 行为问题,需调整后端配置 |

### 13 条规则的执行顺序

1. **先跑 13 / 2 / 1（schema + 数据完整性）**：如果数据不全或 schema 不对,后续 10 条无法校验
2. **再跑 10（core_body_unchanged）**：**最高优先级**,任何训练都不允许动 core_body
3. **再跑 3（gate_passed）**：SkillOpt 自身门控;不通过则其余 9 条无意义
4. **再跑 7 / 8 / 9（budget 3 条）**：在评估提升幅度前先确认训练没超预算
5. **最后跑 4 / 5 / 6 / 11 / 12（质量 5 条）**：在所有前置通过后评估训练质量

### 失败兜底

- 任一规则失败 → `judge_result.evaluation_report.judge_signoff = "rejected"` + `failed_check = <rule_id>`
- 13 / 10 失败 → L4 走 human_review,不能自动重试
- 其余失败 → L1/L2 写 audit_record,允许 trainer 重试

## Runbook

详见 [`docs/runbooks/skillopt-trainer-lifecycle.md`](../runbooks/skillopt-trainer-lifecycle.md)。

runbook 5 段对齐 refine-task-lifecycle.md 模板：

1. **Header**: 适用版本 / 触发场景 / 响应时效 / 关联引用
2. **现象**: 用户显式 `train_request` 或 admin 显式调度
3. **完整生命周期（8 步）**: 任务创建 → baseline 拉取 → ChangePlan 起草 → judge §1.5 Planner → judge §8 acceptance_verify (13 条) → executor 调 runner → 落 trained/ → audit 留痕 → archive
4. **异常处理**: 13 条规则失败的逐一兜底 + 5 类 L4 异常(L4 走 human_review 通道)
5. **排查命令**: `python scripts/skillopt_runner.py --dry-run` / `cat .workspaces/.../trained/<id>/<task_id>/{skill.md,metadata.json,skillopt_metrics.json}` / `tail -200 .workspaces/.../proactivity/executor-logs/YYYY-MM-DD.jsonl`

## 副作用与缓解

| 副作用 | 触发场景 | 缓解 |
|---|---|---|
| 13 条规则定义偏严,SkillOpt mock 训练可能不达标 | 单元测试 | 阈值全部读 `rules.json`,调低 min_improvement_pct 即可放宽 |
| core_body diff 需要 baseline.md | 旧 task 没有 baseline 记录 | factory_metadata 必填 `skill_repo/raw/<id>/<v>.md` 路径;缺失 → reject L4 |
| judge §1.5 Planner 需要扩 trigger 集 | 现有 trigger 是 `factory_metadata.kind in {"refine", "fusion", "workflow"}` | judge prompt §1.5.1 显式追加 `"skillopt_train"`(本 ADR §待办) |
| 13 条规则在 V1.2 可能扩到 15+ | 未来加 cost 预算 / 数据 provenance 校验 | 阈值全在 rules.json,新规则加规则文件即可,judge prompt 仅追加一行 |

## 与其他 ADR 的关系

- **配套 ADR-017**: state_machine close-gap 接纳 `trainer_agent` operator
- **配套 ADR-018**: trainer 子角色设计 + runner 协议 + trained/ 第 5 层
- **遵循 ADR-001**: `core_body_unchanged` 最高优先级 = ADR-001 绝对禁区
- **遵循 ADR-002**: 全部阈值在 `.claude/rules.json:evolution_factory.skillopt_train.*`
- **遵循 ADR-003**: 13 条规则跑在 judge §8 acceptance_verify,完全在 11 状态流水线内
- **修订 JudgeResult.schema.md §8**: `evaluation_report.checked_rules[]` 接受 13 个 rule_id（**schema 字段已存在,仅值域扩**;不动 schema 本体,符合零 shared/ 改动）

## 待办

- [x] 13 条 `checked_rules[]` 定义(本 ADR)
- [x] runbook `docs/runbooks/skillopt-trainer-lifecycle.md` 写完(V1.1.1)
- [x] 16/16 checkers PASS(V1.1.1)
- [ ] `skill-evolution-judge.md` §1.5.1 Planner trigger 追加 `"skillopt_train"`(V1.1.1 收尾)
- [ ] `skill-evolution-judge.md` §8 acceptance_verify 写入 13 条规则调用顺序(V1.1.1 收尾)
- [ ] `factory_paths.py --rollback` 扩到 `factory_kind="skillopt_train"`(V1.1.2 候选)
- [ ] M5 完成后更新 ADR-019 状态为"已归档"(待 V1.1.1 全量发布)
