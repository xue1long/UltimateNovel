# Runbook: Refine 任务完整生命周期

> **适用版本**:V1.1.0
> **触发场景**:用户显式提交 `refine_request`(如"把 docx 的 runtime_params.docx_table_density 从 0.5 调到 0.7")
> **响应时效**:从派发到归档 ≤ 30 min(同步模式)
> **关联**:`skill-evolution-refine.md` subagent prompt + ADR-010 §2.3

## 1. 现象

- 用户输入自然语言 Refine 请求
- orchestrator 接收并派发 `skill-evolution-refine` subagent
- 任务进入 11 状态机流水线

## 2. 完整生命周期(8 步)

### Step 1:用户输入 → orchestrator 接收

用户输入:
```
把 docx 的 runtime_params.docx_table_density 从 0.5 调到 0.7,
顺便把异常分支的 retry 次数从 1 加到 2
```

orchestrator 解析,识别为 Factory 任务(facotry_kind=refine)。

### Step 2:orchestrator 调 task_create.py

```bash
python scripts/task_create.py --skill-id docx \
  --context '{"factory_kind": "refine", "refine_baseline": {"hash": "sha256:abc...", "version": "1.4.2"}}' \
  --trigger-source refine
```

生成 `evolve-<YYYYMMDD>-<uuid6>` 任务文件,状态 `pending`。

### Step 3:orchestrator 派发 skill-evolution-refine

```bash
# Claude Code Task 派发
Task(subagent_type=skill-evolution-refine, prompt="<task_id>")
```

Refine agent 启动,读 `proactivity/session-state.md` + `docs/FACTORY-CONVENTION.md §2.1`。

### Step 4:Refine 起草 ChangePlan(8 步内部流程)

1. 接收任务(`context.factory_kind=refine`)
2. 拉 baseline(`skill_repo/raw/docx/1.4.2.md`),校验 `context.refine_baseline.hash`
3. 读历史:`knowledge_search.py --kind refine --skill docx --query "docx_table_density"`
4. 起草 ChangePlan:
   - `change_plan.modify_action = "param_update"`
   - `change_plan.section = "runtime_params"`
   - `change_plan.factory_metadata = {kind: "refine", baseline_hash, delta_scope: ["runtime_params.docx_table_density", "evolvable_section.retry_count"], modified_params: {...}, created_by: "refine_agent", created_at: <now>}`
5. 生成测试用例(覆盖正常/边界/异常输入)
6. 写对比文档 → `skill_repo/iterations/docx/<task_id>/1.4.2-1.4.3.md` + `patch.diff` + `metadata.json`
7. 调 `task_update.py stage=change_plan new_status=planned operator=refine_agent`
8. 写 `proactivity/cost.jsonl` + `proactivity/log.md`

### Step 5:orchestrator 派发 skill-evolution-judge

Judge 走七重审核 + §8 acceptance_verify(详见 `judge-task-lifecycle.md`):

**七重审核**(V1.0 沿用):
- ① pain_trigger(force_trigger 豁免)
- ② skill_permission(docx 是 tool 等级,允许 L1/L2)
- ③ global_quota(weekly_iteration_quota 未耗尽)
- ④ level_judgment(参数改动 40% < 50% → L1)
- ⑤ l1_param_delta(40% < 50% → 通过)
- ⑥ l3_admission(N/A,L1 不需要)
- ⑦ circuit_breaker(连续失败 < 3 → 通过)

**§8 acceptance_verify**(V1.1 新增):
- baseline_hash 匹配 ✓
- delta_scope 精确到字段路径 ✓
- 改动幅度 < 50% ✓
- `skill_repo/iterations/docx/<task_id>/metadata.json` 存在 ✓
- 对比文档完整 ✓

→ `judge_result.evaluation_report.acceptance_passed = true`
→ `judge_signoff = approved`

### Step 6:orchestrator 派发 skill-evolution-executor

Executor 落地 L1 param_update:
- 在 `sandbox/<task_id>/output/` 备份前后版本
- git commit + before/after SHA-256
- 写入 `execute_result.before_hash` + `after_hash` + `git_commit_id`
- 调 `task_update.py stage=execute_result new_status=finished operator=execute_agent`
- `task_status → finished`

### Step 7:auditor 留痕

```bash
# 自动(由 orchestrator 派发)
Task(subagent_type=skill-evolution-auditor)
```

写入 `knowledge/audit.log` + `evolution_log/<date>.jsonl`。

### Step 8:task_status → archived

```bash
python scripts/task_archive.py <task_id>
# 移动到 tasks/archive/<task_id>.json
```

## 3. 异常处理

| 异常 | 触发场景 | 响应 |
|---|---|---|
| baseline 缺失 | `skill_repo/raw/<id>/<version>.md` 不存在 | 写 `[ADVISORY-REFINE-BASELINE-MISSING]`,任务失败 |
| 改动幅度 ≥ 50% | `delta_scope` 累加超过 `{rules.l1_param_delta_max_pct}` | Judge 驳回,等级升至 L2/L3 |
| §8 acceptance_verify 失败 | metadata.json 缺失 / 对比文档不全 | Judge `reject_reason.failed_check = "acceptance_verify"` 整体驳回 |
| knowledge_search 返回空 | 首次 Refine 无历史先例 | 不影响任务执行,继续往下走 |
| executor 落地失败 | git apply 冲突 / sandbox 测试不通过 | 自动回滚 + `execute_result.rollback_flag=true` |

## 4. 排查命令

```bash
# 查看任务当前状态
python scripts/bus.py get <task_id>

# 查看任务完整历史
python scripts/bus.py by-skill docx | grep <task_id>

# 查看 audit_record
cat .workspaces/skill-evolution/tasks/<task_id>.json | python -m json.tool | grep audit

# 查看 evolution_log
cat .workspaces/skill-evolution/evolution_log/<today>.jsonl | grep <task_id>
```

## 5. 关联

- `skill-evolution-refine.md` subagent prompt
- `docs/FACTORY-CONVENTION.md §2.1` Refine factory_metadata schema
- `docs/runbooks/test-and-evaluate-failure.md` §8 失败兜底
- `docs/architecture/adr/010-factory-6-module-reuse.md` §2.3