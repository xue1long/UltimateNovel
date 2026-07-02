# Runbook: §8 acceptance_verify 失败兜底

> **适用版本**:V1.1.0
> **触发场景**:Refine / Fusion / Workflow 任务的 judge §8 acceptance_verify 失败
> **响应时效**:15 min 内必须响应(避免任务卡死)
> **关联**:`skill-evolution-judge.md` §8 acceptance_verify + ADR-010 + `docs/FACTORY-CONVENTION.md §2.3`

## 1. 现象

- Refine/Fusion/Workflow 任务的 `judge_result.evaluation_report.acceptance_passed = false`
- 或 `reject_reason.failed_check = "acceptance_verify"`
- 任务卡在 `rejected` 状态,需要人工介入

## 2. 失败原因分类

按 factory_kind 分别列出常见失败原因:

### 2.1 Refine 任务 §8 失败

| 必检项 | 失败场景 | 修复路径 |
|---|---|---|
| baseline_hash 匹配 | `context.refine_baseline.hash` 与 `factory_metadata.baseline_hash` 不一致 | 重读 baseline 重新生成 ChangePlan |
| delta_scope 精确到字段路径 | scope 写成 `"docx_table_density"` 而非 `"runtime_params.docx_table_density"` | 改为完整路径 |
| 改动幅度 < 50% | 累加参数变化超过 `{rules.l1_param_delta_max_pct}` | 拆分为多次 Refine |
| metadata.json 存在 | 产物路径错误或未写 | 重跑 refine_agent 确保完整产物 |
| 对比文档完整 | 缺优化前/后参数 / 缺单元测试 / 缺性能基准 | 补充对比文档 |

### 2.2 Fusion 任务 §8 失败

| 必检项 | 失败场景 | 修复路径 |
|---|---|---|
| source_skills 长度 ≥ 2 | 误把单个 Skill 当 Fusion(实际是 Refine) | 改用 Refine 任务 |
| source_skills baseline 存在 | 某 source_skill 未入 raw/ | `scripts/factory_paths.py ensure-dirs` + 复制 baseline |
| manifest_path 指向真实文件 | manifest.md 写入失败 | 重新跑 fusion_agent |
| manifest.md 完整 | 缺子能力清单 / 来源追溯 / 公共依赖 / 测试覆盖 | 补充 manifest.md |
| common_dependencies 并集 | 漏掉某个 source_skill 的依赖 | 重算并集 |
| 上下文隔离设计完整 | 命名空间冲突 | 重做隔离设计 |

### 2.3 Workflow 任务 §8 失败

| 必检项 | 失败场景 | 修复路径 |
|---|---|---|
| definition.json 必含字段 | 缺 workflow_id / nodes / edges 等 | 补充 definition.json |
| 节点 ID 唯一 | 重复 ID | 重命名 |
| 边不悬空 | edge.to 引用不存在的节点 | 修正 edge |
| DAG | 误用循环边(应该用 loop 节点) | 改用 `loop` 节点类型 |
| 每个节点 on_error 字段 | 缺 on_error | 补 on_error(不允许默认 abort) |
| bindings.json 非空 | 节点未绑定 Skill | 补绑定 |
| skill_id 存在 | 引用了未注册的 Skill | 先 `scripts/knowledge_register.py` |
| workflow_ref.path 合法 | path 不以 `workflow_config/` 开头 | 修正 path |
| workflow_ref.hash SHA-256 | hash 格式错误 | 重新计算 SHA-256 |

## 3. 排查步骤(5 min)

```bash
# 1. 查任务当前状态
python scripts/bus.py get <task_id>

# 2. 看 §8 报告详情
cat .workspaces/skill-evolution/tasks/<task_id>.json | python -c "
import json, sys
task = json.load(sys.stdin)
print(json.dumps(task.get('judge_result', {}).get('evaluation_report', {}), indent=2, ensure_ascii=False))
print('--- reject_reason ---')
print(json.dumps(task.get('judge_result', {}).get('reject_reason', {}), indent=2, ensure_ascii=False))
"

# 3. 对照 factory_kind 跑对应校验
# Refine:
python scripts/check_refine_metadata.py --root .
# Fusion:
python scripts/check_fusion_metadata.py --root .
# Workflow:
python scripts/check_workflow_json.py --root .

# 4. 看产物是否完整
ls -la skill_repo/iterations/<id>/<task_id>/  # Refine
ls -la skill_repo/fused/<id>/<task_id>/        # Fusion
ls -la workflow_config/<wf_id>/                # Workflow
```

## 4. 解决方案

### 场景 A:产物缺失(写入失败)

```bash
# 重跑 refine/fusion/workflow Agent
# Claude Code:
Task(subagent_type=skill-evolution-refine, prompt="<task_id> 重写产物")
```

### 场景 B:ChangePlan 字段错误

让对应 Agent 重新调 `task_update.py` 修改 `change_plan.factory_metadata`:

```bash
# 例:修正 delta_scope
python scripts/task_update.py <task_id> change_plan planned refine_agent \
  --data '{"factory_metadata": {"delta_scope": ["runtime_params.docx_table_density"]}}' \
  --note "修正 delta_scope 为完整路径"
```

### 场景 C:等级需要上调(L1 → L2)

```bash
# 让 Analyzer 重新走痛点归因(若是 pain 触发)
# 或让 Refine 自行拆分 Refine 任务

# Refine Agent 调 task_update 写新 ChangePlan,suggest_level=L2
python scripts/task_update.py <task_id> change_plan planned refine_agent \
  --data '{"suggest_level": "L2"}' --note "拆分到 L2"
```

### 场景 D:跳过 §8 走 L4 人工审批

```bash
# 任何 Refine/Fusion/Workflow 任务都可升级到 L4(经 judge_pending_approve)
# 注意:L4 是人工审批通道,需要外部人工干预

python scripts/task_update.py <task_id> judge_result pending_approve judge_agent \
  --data '{"status": "pending_approve", "level": "L4"}' \
  --note "升级 L4 人工审批"
```

## 5. 预防措施

- **写 ChangePlan 前预校验**:`scripts/check_refine_metadata.py` / `check_fusion_metadata.py` / `check_workflow_json.py` 在子 Agent 完成阶段跑一遍,提前发现问题
- **明确字段规范**:`docs/FACTORY-CONVENTION.md §2.1/2.2/2.3` 列了所有必填字段,Agent 必须先读
- **统一 baseline 入口**:`skill_repo/raw/` 由 warehouse Agent(orchestrator 兼)统一写入,避免 Refine/Fusion 找不到 baseline

## 6. 升级路径

若按上述都不奏效:
- 找 auditor 留档 → 触发全局 freeze → 排查 `factory_metadata` 字段规范是否变更
- 跨 Factory 任务一致失败 → 怀疑 schema 漂移,跑 `check_all.py` 全套 15/15

## 7. 关联

- `skill-evolution-judge.md` §8 acceptance_verify
- `docs/FACTORY-CONVENTION.md §2.3` evaluation_report schema
- `docs/runbooks/refine-task-lifecycle.md`
- `docs/runbooks/fusion-task-lifecycle.md`
- `docs/runbooks/workflow-builder-lifecycle.md`