# ADR-010: Factory 元数据挂在已有 6 模块的扩展子字段(不改契约)

> **状态**:已采纳(V1.1 引入)
> **日期**:2026-07-01
> **影响范围**:团队协作层(任务结构 / 状态机 / 模块所有权)

## 背景

V1.1 进化工厂需要在不修改 `shared/` 7 份契约的前提下,把 Factory 7 角色(详见 ADR-009)产生的元数据融入现有 6 模块:

- `context`(monitor 唯一写)
- `change_plan`(analyzer 唯一写)
- `judge_result`(judge 唯一写)
- `execute_result`(executor 唯一写)
- `audit_record`(bus 自动追加)
- `task_status`(bus 内部维护)

候选方案有三:

| 方案 | 描述 | 影响 |
|---|---|---|
| **A · 子字段扩展(本次决策)** | Factory 元数据挂在已有可扩展子字段(`change_plan.factory_metadata` / `judge_result.evaluation_report` 等) | 0 契约改动 + MINOR 升级 `.claude/rules.json` |
| **B · 新增模块** | 在 6 模块外新增 `optimize_plan` / `fusion_result` / `workflow_spec` | 触犯 6 模块所有权契约,需 MAJOR 升级 |
| **C · 顶层独立 task_type** | 新增 `task_type ∈ {evolve, optimize, fuse, build_workflow}` 顶层字段 | 修改 task_id 命名空间,需 7+ 处脚本改动 |

## 决策

**采用方案 A:Factory 元数据挂在已有 6 模块的扩展子字段**。

### 1. 子字段挂载位置清单

| 子字段位置 | 类型 | 用于 | 写入方 |
|---|---|---|---|
| `context.factory_kind` | `enum[5]` | 区分 Refine/Fusion/Workflow/Feedback/Pain | monitor |
| `context.source_skills` | `array[string]` | Fusion 任务的源 Skill 列表 | monitor |
| `context.refine_baseline` | `object{hash, commit}` | Refine 任务的基线快照 | monitor |
| `change_plan.factory_metadata` | `object` | Refine/Fusion 元数据(baseline_hash / delta_scope / manifest_path) | refine_agent / fusion_agent |
| `change_plan.workflow_ref` | `object{path, hash}` | Workflow 任务引用 workflow_config 路径 | workflow_builder_agent |
| `judge_result.evaluation_report` | `object` | Test & Evaluate 报告(§8 acceptance_verify 产物) | judge_agent |
| `execute_result.workflow_ref` | `object{path, hash}` | workflow_config 落地路径 | execute_agent |
| `execute_result.fallback_evidence` | `object`(已有) | Test & Evaluate 回退证据(沿用 V1.0 字段) | execute_agent |
| `audit_record.stage` | `string`(原 8 档扩为 12 档) | 新增 4 档:`refine` / `fusion` / `workflow` / `evaluate` | bus 自动 |

### 2. 唯一触及"宪法级代码"的改动

`scripts/state_machine.py:30-35` 的 `MODULE_OWNER` 全 frozenset 化:

```python
# V1.0(单值字符串):
MODULE_OWNER = {
    "context":        "monitor_agent",
    "change_plan":    "analyze_agent",
    "judge_result":   "judge_agent",
    "execute_result": "execute_agent",
}

# V1.1(frozenset 多 owner):
MODULE_OWNER = {
    "context":        frozenset({"monitor_agent"}),
    "change_plan":    frozenset({"analyze_agent", "refine_agent",
                                 "fusion_agent", "workflow_builder_agent"}),
    "judge_result":   frozenset({"judge_agent"}),
    "execute_result": frozenset({"execute_agent"}),
}
```

`scripts/state_machine.py:37-40` 的 `VALID_OPERATORS` 追加 3 个:

```python
VALID_OPERATORS = frozenset({
    "monitor_agent", "analyze_agent", "judge_agent",
    "execute_agent", "audit_agent", "human",
    # V1.1 扩展
    "refine_agent", "fusion_agent", "workflow_builder_agent",
})
```

`scripts/task_update.py:63-78` 的 `assert_module_ownership` 函数体从单值比较改为:

```python
def assert_module_ownership(stage, operator):
    if operator == "human":
        return  # human 通道保留
    if stage not in MODULE_OWNER:
        raise ValueError(f"非法 stage: {stage!r}")
    owners = MODULE_OWNER[stage]
    if operator not in owners:
        raise PermissionError(
            f"越权写入:stage={stage!r} 的写入方 ∈ {sorted(owners)},"
            f"当前 operator={operator!r} 无权写入"
        )
```

`CANONICAL_STATES` 与 `ALLOWED_FLOW` **一行不动**。

### 3. `change_plan.factory_metadata` JSON Schema(在 FACTORY-CONVENTION §2 定义)

```json
{
  "kind": "refine",                    // refine | fusion
  "baseline_hash": "sha256:abc...",    // Refine/Fusion 共享
  "delta_scope": ["runtime_params"],   // Refine 限定
  "manifest_path": null,               // Fusion 限定
  "created_by": "refine_agent",        // refine_agent / fusion_agent
  "created_at": "2026-07-01T12:00:00Z"
}
```

### 4. `judge_result.evaluation_report` JSON Schema(在 FACTORY-CONVENTION §2 定义)

```json
{
  "acceptance_passed": true,
  "checked_rules": ["unit_test", "integration_test", "perf_baseline"],
  "metrics": {
    "exec_time_ms": 234,
    "token_cost": 1523,
    "memory_mb": 45,
    "error_rate": 0.02
  },
  "judge_signoff": "approved",
  "timestamp": "2026-07-01T12:00:00Z"
}
```

### 5. `audit_record.stage` 扩展

```python
# V1.0(8 档):
# init / analyze / judge / execute / observe / audit / archive / freeze

# V1.1(12 档,新增 4 档):
# + refine / fusion / workflow / evaluate
```

## 理由

### 1. 契约零改动的根本约束

`shared/` 7 份契约是 V1.0 的"宪法"。任何契约字段新增 / 重命名 / 类型变更都触发:
- 5 Agent 全量审查
- 48h 冷静期
- ≥ 1 周灰度

V1.1 用户已明确"shared/ 7 契约零改动"为硬约束。方案 A 通过在 6 模块的**已有可扩展子字段**上挂载 Factory 元数据,完美规避契约变更。

### 2. 已有可扩展字段的实证先例

V1.0 已有 4 个字段被判定为"可扩展"(无需契约审查):
- `change_plan.self_check` —— 已有但可扩展 rubric
- `execute_result.fallback_evidence` —— 已有但可扩展 pattern 枚举值
- `task_status.thread_id` —— 已有但可扩展 thread 评测指标
- `audit_record.stage` —— 已是 `string` 类型,扩展为更多档自由文本合法

方案 A 沿用同样模式。

### 3. 任务命名空间的稳定性

`evolve-*` 前缀在 V1.0 已硬编码 7+ 处:
- `task_create.py:51-55`(generate_task_id)
- `task_freeze.py:59`(glob 模式)
- `bus.py:37`(load_all_tasks)
- `pre_write_hook.py:43`(任务文件拦截)
- `check_audit_record.py:96`(task_id 校验)
- `message_bus.py:56/115/145/162/174`(参考实现)

方案 C(顶层独立 task_type)需要修改所有这些位置,且要改 task_id 前缀。方案 A 完全不动命名空间。

### 4. 与三权分立的协同

| 写入方 | V1.0 可写 | V1.1 扩展可写 |
|---|---|---|
| `change_plan` | analyze_agent | + refine_agent / fusion_agent / workflow_builder_agent |

**关键**:Refine / Fusion / Workflow Builder 写入 `change_plan` 后,仍需经 judge 签发才能进入 `executing` 状态。三权分立保留,只是"起草阶段"允许更多角色参与。

## 副作用与缓解

| 副作用 | 触发场景 | 缓解 |
|---|---|---|
| `MODULE_OWNER` frozenset 化影响 V1.0 已存在的 `evolve-*.json` 任务 | 已存在任务的 `analyze_agent` operator 仍能跑(`in frozenset` 兼容) | `assert_module_ownership` 函数体小改,语义兼容 |
| `audit_record.stage` 扩展增加 4 档可能污染下游消费方 | V1.0 checker 仅校验已知 8 档,V1.1 扩展为 12 档 | `check_audit_record.py` 升级为接受 12 档(MINOR,非契约变更) |
| V1.0 已存在的 5 个回归 case 失败 | `task_update.py` 函数体重构可能引入回归 | M1 完成时全量 redo V1.0 5 个 case,必须 5/5 PASS |

## 与其他 ADR 的关系

- **遵循 ADR-002(规则唯一源)**:`evolution_factory.*` 块加在 `.claude/rules.json`,非契约本体
- **遵循 ADR-003(11 状态机)**:`CANONICAL_STATES` 与 `ALLOWED_FLOW` 不动
- **遵循 ADR-009(Factory 挂载策略)**:本 ADR 是 ADR-009 §3 的细化

## 待办

- [ ] M1 完成后验证 V1.0 5 个回归 case 仍 5/5 PASS
- [ ] M3 完成后验证 `check_audit_record.py` 接受 12 档 stage
- [ ] M5 完成后更新 ADR-010 状态为"已归档"