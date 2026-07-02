# SkillOpt Trainer 任务生命周期（V1.1.1 新增）

> **适用版本**: V1.1.1+（per ADR-018 + ADR-019）
> **触发场景**: 用户显式 `train_request` 或 admin 调度 SkillOpt 数据驱动训练
> **响应时效**: 默认 30 分钟内启动;长任务（>2h wall time）走后台异步
> **关联引用**: `docs/architecture/adr/018-skillopt-integration-architecture.md` + `docs/architecture/adr/019-skillopt-trainer-runbook.md`

---

## 1. 现象

| 触发 | 信号 | 入口 |
|---|---|---|
| 用户显式 `train_request` | prompt 含 `train <skill_id>` 或 `用 SkillOpt 训 <skill_id>` | 用户 → orchestrator |
| Admin 调度 | CronCreate 事件 `factory_kind=skillopt_train` | orchestrator |
| 跨 task 复用 | monitor 采集到相似任务复发 | monitor → trainer |

**前置条件**:
- `context.skillopt_baseline.hash` 存在 + 格式 `sha256:<64 hex>`
- `context.skillopt_baseline.version` 存在
- `skill_repo/raw/<skill_id>/<version>.md` 实际文件存在

---

## 2. 完整生命周期（8 步）

### Step 1: 任务创建（orchestrator 触发）

```bash
python scripts/task_create.py --skill-id <skill_id> \
  --context '{"factory_kind": "skillopt_train", "skillopt_baseline": {"hash": "sha256:...", "version": "0.1.0"}}' \
  --trigger-source train_request
```

**校验**：
- `factory_kind` 必须是字面量 `"skillopt_train"`
- baseline hash 与 raw/ 实际一致
- 同 skill_id 不允许并行 task（bus 单 Skill 串行约束）

### Step 2: 派发 trainer（orchestrator 路由）

orchestrator 按 `factory_kind == "skillopt_train"` 派发 `Task(skill-evolution-trainer, prompt="<task_id>")`。

**派发映射**（per orchestrator.md §"V1.1+ Factory 子角色派发"）:
- 命中 `skillopt_train` → **绕过 analyzer**,直接 trainer
- 后续签发 ChangePlan 必走 `skill-evolution-judge` 七重审核

### Step 3: trainer 起草 ChangePlan（trainer 8 步串行）

1. 拉 baseline: `Read skill_repo/raw/<skill_id>/<version>.md`
2. 校验 SHA-256: `factory_metadata.baseline_hash == sha256(baseline_md)`
3. 调 `knowledge_search.py --kind skillopt_train --skill <id>` 找训练先例
4. 校验后端白名单: 对照 `rules.evolution_factory.skillopt_train.allowed_backends` / `forbidden_backends`
5. 起草 ChangePlan:
   - `change_plan.modify_action = "rule_append"`（语义借用,per ADR-018 §2）
   - `change_plan.factory_metadata = {kind: "skillopt_train", baseline_hash, skillopt_config_ref, training_params, validation_gate, output_targets, core_body_protected=true, modify_action_reused: "rule_append", created_by: "trainer_agent", created_at: ISO8601}`
6. 预算体检: `max_wall_time_sec ≤ 7200` + `backend ∈ allowed_backends` + `core_body_protected == true`
7. 写 `skill_repo/trained/<skill_id>/<task_id>/metadata.json` 占位（含 `trained_at` + `baseline_hash` + `factory_kind` 三个必填）
8. 调 `task_update.py <task_id> change_plan planned trainer_agent --data @change_plan.json`

**不允许**：
- 写 `core_body` 任何字段
- 调 `task_update.py` 写 `judge_result` / `execute_result`
- 自行调 `skillopt_runner.py`（executor 专属）

### Step 4: judge §1.5 Planner 触发 + §8 acceptance_verify（13 条）

**Planner 触发**（V1.1.1 收尾时 judge §1.5.1 显式追加 `"skillopt_train"`):
- 条件: `change_plan.factory_metadata.kind == "skillopt_train"`
- 进入 Planner 阶段: 校验训练计划、预算、后端白名单

**§8 acceptance_verify 13 条**（per ADR-019）:
按以下顺序校验：

1. **schema 三件套**: `factory_metadata_schema_valid` (13) + `skillopt_metrics_present` (2) + `baseline_hash_match` (1)
2. **core_body 绝对禁区**: `core_body_unchanged` (10) — **失败 → L4 reject,不可重试**
3. **SkillOpt 门控**: `gate_passed` (3) — 失败 → L1 reject
4. **预算三件套**: `iterations_within_budget` (7) + `wall_time_within_budget` (8) + `api_cost_within_budget` (9)
5. **质量五件套**: `min_improvement_pct_met` (4) + `regression_suite_pass` (5) + `regression_suite_regressions_below_cap` (6) + `skill_md_size_in_range` (11) + `skill_md_well_formed` (12)

**签发 judge_result**:
- 全部通过 → `judge_signoff = "approved"`, `level = L2`(因 SkillOpt 训练对 Skill 文档有完整改写,走 L2 沙盒回归路径)
- 任意 L4 失败 → `judge_signoff = "rejected"`, `level = L4`, 走 human_review
- L1/L2 失败 → `judge_signoff = "rejected"`, `level = L1/L2`, 可重试

### Step 5: executor 调 runner（V1.1.1 Trainer 分支）

executor 收到 `judge_result.level=L2, action.kind="rule_append"` 后:

**路由触发**: 检查 `task.context.factory_kind == "skillopt_train"` → 命中 → 走 V1.1.1 Trainer 分支(per executor.md §9),不进常规 L1/L2/L3/L4 派发

**执行**:
```bash
python scripts/skillopt_runner.py \
  --config <factory_metadata.skillopt_config_ref.config_path> \
  --backend <factory_metadata.skillopt_config_ref.backend> \
  --output-dir <skill_repo/trained/<id>/<task_id>/> \
  --baseline-hash <factory_metadata.baseline_hash> \
  --max-iterations <factory_metadata.training_params.max_iterations> \
  --max-wall-time <factory_metadata.training_params.max_wall_time_sec> \
  --max-cost-usd <rules.evolution_factory.skillopt_train.max_api_cost_usd> \
  --baseline-md <skill_repo/raw/<id>/<v>.md>
```

**写后校验**:
- runner 写后自动跑 `core_body` diff 校验(per §"core_body 绝对禁区")
- executor 落 `execute_result.execute_logs` 包含: `runner_exit_code` / `runner_wall_time_sec` / `runner_api_cost_usd` / `best_skill_md_sha256` / `core_body_diff_bytes=0`

**异常处理**:
- runner 退出码 `!= 0` → executor 写 `result=rollback`,通知 auditor
- runner 退出码 `8` (core_body 触达) → **最高优先 reject**, audit_record 标 `failed_check=core_body_touched`

### Step 6: 落 trained/ 产物 + 回填 metadata

runner 退出 0 后:
- `skill_repo/trained/<id>/<task_id>/skill.md` = best_skill.md 拷贝
- `skill_repo/trained/<id>/<task_id>/metadata.json` = 含 `baseline_hash` / `factory_kind` / `trained_at` / `final_hash` / `wall_time_sec` / `skillopt_executable` / `skillopt_config` / `skillopt_backend`
- `skill_repo/trained/<id>/<task_id>/skillopt_metrics.json` = 含 `baseline_score` / `final_score` / `iterations_completed` / `wall_time_sec` / `api_cost_usd` / `gate_passed` / `regression_suite.{pass_rate,regressions}`

### Step 7: audit_record 留痕

executor 写 `audit_record.stage="execute_result", result="success"`,字段含:
- `trace_id` / `task_id` / `timestamp` / `judge_ref` / `skill_id` / `level` / `action.kind="rule_append"` / `factory_kind="skillopt_train"` / `before_hash` / `after_hash` / `core_body_diff_bytes=0` / `runner_exit_code=0` / `wall_time_sec` / `api_cost_usd`

### Step 8: orchestrator 通知用户 + archive

orchestrator 监听到 `task_status=finished` 后:
- 通知用户: "Skill <skill_id> 训练成功: baseline <X> → final <Y>, improvement <Z>%"
- 7 天后自动 archive

---

## 3. 异常处理

| 异常 | 触发规则 | 兜底 |
|---|---|---|
| **L4 core_body 触达** | `core_body_unchanged` 失败 | runner 立即删 `skill.md` + 退出 8 → executor `failed_check=core_body_touched` → 走 human_review |
| **L4 schema 不合规** | `factory_metadata_schema_valid` 失败 | trainer 重写 ChangePlan,人工审 L4 |
| **L4 baseline 缺失** | `baseline_hash_match` 失败 | 数据不完整兜底,走 human_review |
| **L2 提升不达标** | `min_improvement_pct_met` 失败 | trainer 重试,放宽阈值(改 rules.json,需 5 Agent sync) |
| **L2 引入回归** | `regression_suite_regressions_below_cap` 失败 | reject,需重训或换 baseline |
| **L2 格式损坏** | `skill_md_well_formed` 失败 | reject,runner 输出 bug,需修 runner |
| **L1 SkillOpt 门控未过** | `gate_passed` 失败 | reject,SkillOpt 训练失败,需重试或调后端 |
| **L1 超时** | `wall_time_within_budget` 失败 | reject,需放宽 wall_time 或调小 max_iterations |
| **L1 API 超额** | `api_cost_within_budget` 失败 | reject,需降 max_iterations 或换 mock backend |
| runner 进程崩溃 | exit_code=5 | executor 写 `result=rollback`,通知 auditor |
| SkillOpt 不可达 | runner 找不到 .exe | 走 `python -m skillopt` fallback;都不行 → exit 5 |

---

## 4. 排查命令

### 4.1 dry-run 校验参数

```bash
cd C:/Users/HP/OneDrive/240\ -\ 项目/skill-evolution-studio
python scripts/skillopt_runner.py \
  --config "C:/Users/HP/SkillOpt/configs/searchqa/default.yaml" \
  --backend mock --output-dir /tmp/test --baseline-hash sha256:xxx \
  --max-iterations 2 --max-wall-time 30 --dry-run
```

### 4.2 查看训练产物

```bash
ls .workspaces/skill-evolution/skill_repo/trained/<skill_id>/<task_id>/
# 期望: skill.md + metadata.json + skillopt_metrics.json

cat .workspaces/skill-evolution/skill_repo/trained/<id>/<task_id>/metadata.json
cat .workspaces/skill-evolution/skill_repo/trained/<id>/<task_id>/skillopt_metrics.json
```

### 4.3 查看 executor 日志

```bash
tail -200 .workspaces/skill-evolution/proactivity/executor-logs/$(date -u +%Y-%m-%d).jsonl \
  | grep -E '"factory_kind":"skillopt_train"|"task_id":"<id>"' | tail -50
```

### 4.4 查看 task 状态

```bash
cat .workspaces/skill-evolution/tasks/evolve-YYYYMMDD-xxxxxx.json | python -m json.tool | head -100
```

### 4.5 回滚(V1.1.2 候选)

```bash
python scripts/factory_paths.py --rollback <task_id>
# V1.1.2 实现:删 trained/<id>/<task_id>/ 整个子目录 + audit_record 留痕
```

---

## 5. 关联引用

| 引用 | 路径 |
|---|---|
| trainer subagent | `.claude/agents/skill-evolution-trainer.md` |
| orchestrator 路由 | `.claude/agents/skill-evolution-orchestrator.md` §"V1.1+ Factory 子角色派发" |
| executor Trainer 分支 | `.claude/agents/skill-evolution-executor.md` §9 |
| runner 实现 | `scripts/skillopt_runner.py` |
| metadata checker | `scripts/check_skillopt_metadata.py` |
| rules 配置 | `.claude/rules.json` → `evolution_factory.skillopt_train.*` |
| state machine | `scripts/state_machine.py` + `.claude/state_machine.json` |
| ADR-017 close-gap | `docs/architecture/adr/017-v1.1.1-state-machine-close-gap.md` |
| ADR-018 集成架构 | `docs/architecture/adr/018-skillopt-integration-architecture.md` |
| ADR-019 验收门控 | `docs/architecture/adr/019-skillopt-trainer-runbook.md` |
| SkillOpt 项目 | `C:/Users/HP/SkillOpt` |
