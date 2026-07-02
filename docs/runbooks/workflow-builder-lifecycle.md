# Runbook: Workflow 任务完整生命周期

> **适用版本**:V1.1.0
> **触发场景**:用户显式提交 `workflow_request`(如"搭一条:接 docx → 抽表 → LLM 总结 → 翻译 → 重新生成 docx")
> **响应时效**:从派发到归档 ≤ 30 min(L2 编排通道)
> **关联**:`skill-evolution-workflow.md` subagent prompt + ADR-010 §2.3

## 1. 现象

- 用户输入自然语言 Workflow 请求
- 涉及多个 Skill 节点 + 分支/循环/异常策略
- 产物是 `workflow_config/<wf_id>/{definition, bindings, versions}.json`

## 2. 完整生命周期(9 步)

### Step 1:用户输入 → orchestrator 接收

```
搭一条:接 docx → 抽表 → 调 LLM 总结 → 翻译成英文 → 重新生成 docx,
中间任何一步失败自动回滚,翻译服务降级时跳过
```

orchestrator 解析:
- 节点:docx → table-extract → llm-summarize → translate → docx-generate
- 异常:失败自动回滚 + 翻译降级时跳过

### Step 2:orchestrator 调 task_create.py

```bash
python scripts/task_create.py --skill-id document-translation-pipeline \
  --context '{"factory_kind": "workflow", "workflow_spec": {...}}'
```

### Step 3:orchestrator 派发 skill-evolution-workflow

```bash
Task(subagent_type=skill-evolution-workflow, prompt="<task_id>")
```

### Step 4:Workflow Builder 编排(9 步内部流程)

1. 接收任务(`workflow_spec` 解析)
2. 节点推荐:`knowledge_search.py --kind workflow --query <node_description>` 找最匹配 Skill
3. 版本绑定:从 `skill_registry/<id>.json` 选最新稳定版,写入 `bindings.json`
4. 生成 `definition.json`(节点 + 边 + DAG + 异常策略)
5. 校验图合法性:节点 ID 唯一 + 边不悬空 + DAG
6. 生成 `bindings.json`(节点 → Skill + 版本)
7. 生成 `versions.json`(v1.0.0 初始版本)
8. 起草 ChangePlan:
   - `change_plan.modify_action = "rule_append"`
   - `change_plan.workflow_ref = {path: "workflow_config/document-translation-pipeline/definition.json", hash: "sha256:..."}`
9. 调 `task_update.py stage=change_plan new_status=planned operator=workflow_builder_agent`

### Step 5:orchestrator 派发 skill-evolution-judge

七重审核(L2 路径)+ §8 acceptance_verify:

**§8 acceptance_verify**(workflow 校验):
- definition.json 含 workflow_id / version / nodes / edges / config / error_handlers ✓
- 节点 ID 唯一 ✓
- 边不悬空 ✓
- DAG(无循环边)✓
- 每个节点 on_error 字段明确 ✓
- bindings.json 非空 ✓
- bindings.json 中每个 skill_id 都存在于 skill_registry ✓
- workflow_ref.path 以 `workflow_config/` 开头 ✓
- workflow_ref.hash SHA-256 ✓

→ 通过则进入 executor。

### Step 6:orchestrator 派发 skill-evolution-executor

落地 `workflow_config/products/<wf_id>.json`(版本号 +1):
- 在 `sandbox/<task_id>/output/` 备份工作流定义
- 调 `task_update.py stage=execute_result new_status=finished operator=execute_agent`
- `task_status → finished`

### Step 7:运行时引擎启动(orchestrator 调度)

orchestrator 收到 finished 后,触发运行时引擎:
- 加载 `workflow_config/products/<wf_id>.json`
- 按 definition.json 的 nodes / edges 执行
- 数据自动传递上下游
- 异常时按 on_error 策略处理(retry / skip / fallback / abort)

### Step 8:auditor 留痕 + evolution_log

```bash
# 每次工作流执行写一行
python scripts/log_evolution.py --task-id <task_id> --factory-kind workflow \
  --skill-id document-translation-pipeline --level L2 \
  --actor executor_agent --event workflow_activated
```

### Step 9:task_status → archived

## 3. 节点类型枚举(详见 `docs/FACTORY-CONVENTION.md §3.1`)

| 类型 | 用途 | 必填字段 |
|---|---|---|
| `skill` | 调用 Skill | skill_ref, input_mapping, output_mapping, on_error |
| `control` | if / else | control_type, condition, on_error |
| `branch` | 多路分支 | routes: [{condition, target}] |
| `parallel` | 并行 | branches: [<node_id>, ...] |
| `loop` | 循环 | loop_body, loop_until, max_iterations |
| `transform` | 数据转换 | transform_type: map/filter/reduce, expression |

## 4. 异常处理

| 异常 | 触发场景 | 响应 |
|---|---|---|
| 节点找不到匹配 Skill | knowledge 库为空 + 标签匹配失败 | 写 `[ADVISORY-WORKFLOW-NODE-UNMATCHED]`,fallback 到标签匹配 |
| definition.json 含环 | 错误使用 edges 而非 loop 节点 | 拒绝,提示用户改用 `loop` 节点 |
| bindings.json 有空绑定 | workflow_spec 不完整 | 拒绝,提示用户指定 Skill |
| 版本冲突 | workflow_id 已有版本 | 升 version 号 |
| 运行时节点失败 | Skill 调用报错 | 按 on_error 策略处理 |

## 5. 工作流修改流程

```bash
# 1. 用户提修改请求 → orchestrator 派发 workflow_builder_agent
# 2. Workflow Builder 拉老 definition.json(从 products/<wf_id>.json)
# 3. 拉老 bindings.json,识别改动部分
# 4. 生成新 definition.json(节点可能变化,版本号 +0.1)
# 5. 走 §8 acceptance_verify + executor 落地
# 6. 运行时引擎热加载新版本
```

## 6. 关联

- `skill-evolution-workflow.md` subagent prompt
- `docs/FACTORY-CONVENTION.md §3` workflow_config JSON Schema
- `scripts/check_workflow_json.py` 校验脚本