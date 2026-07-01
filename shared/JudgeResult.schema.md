# JudgeResult Schema — 风险裁判 Agent 输出契约

> **状态**: 草案 v1.1.0-pre (semver 预发布)
> **生效时间**: 自本 schema 在 `skill-evolution-shared/` 落库且被 `skill-evolution-judge` / `skill-evolution-executor` 双侧引用时起。
> **修改门槛**: **修改本 schema 等同于修改宪法**——任何字段新增 / 改名 / 必填性变更都必须升级 MAJOR 版本号，并触发 5 Agent 同步审查（详见第 5 节「版本与变更流程」）。

---

## 1. 定位（Why this document exists）

本 schema 是 **`skill-evolution-judge` → `skill-evolution-executor`** 之间的**唯一契约**。

> **V1.1 扩展(2026-07-01)**:
> - 新增可选字段 `preflight_plan`(Planner 阶段产出,前瞻;详见 §2.5 + ADR-015)
> - 新增可选字段 `evaluation_report`(§8 acceptance_verify 产出,回顾;详见 §8)
> - 二者**并存但独立**,校验逻辑互不耦合
> - 字段缺省/类型错误 → 静默降级,保持 V1.0 兼容

- **生产方**：`skill-evolution-judge`（风险裁判 Agent），七重审核全部通过后签发 `approved: true` 的 `JudgeResult`；任意一项不通过则签发 `approved: false` 的 `JudgeResult`。
- **消费方**：`skill-evolution-executor`（执行调度 Agent），仅以本 schema 为入参解析；其他字段一律视为越界、忽略、告警。
- **旁路消费**：`skill-evolution-auditor`（审计兜底 Agent）只读，用于全链路留痕与异常告警。
- **不**被 `skill-evolution-monitor` / `skill-evolution-analyzer` 消费——它们的下游交付物是 `EvolveContext` / `ChangePlan`，与本 schema 无关。

> **本 schema 的存在意义**：消除 2026-06 当前 `agent.md` 中可见的字段名错位——`skill-evolution-judge` 的 `agent.md` 在产出侧使用 `executionMode` / `instructionPayload`，而 `skill-evolution-executor` 的 `agent.md` 在消费侧要求 `level` / `action` / `target_skill` / `target_section` / `patch_ref` / `verification`。两侧字段名不一致、且无权威 schema 兜底，**judge → executor 的接口事实上处于「未对齐」状态**。本 schema 把这套字段统一为下文定义的 9 个核心字段（+1 个 status），任何人、任何 Agent 都不得在消息体里临时改字段名。

---

## 2. 完整字段定义

> **风格**：JSON Schema-like + TypeScript 类型注解。两者完全等价，校验脚本可使用任一形式。

```typescript
type Level        = "L1" | "L2" | "L3" | "L4";
type Section      = "runtime_params" | "evolvable_section";  // 禁止 "core_body"
type ResultStatus = "approved" | "rejected";
type SkillLevel   = "core" | "tool" | "archive" | "tool_temp"; // archive 唤醒中间态

interface JudgeResult {
  // --- 元数据三件套 ---
  version:    string;      // semver, 例如 "1.0.0"
  task_id:    string;      // 全局唯一,建议 `${planId}:${uuid}`
  timestamp:  string;      // ISO8601, 严格 "YYYY-MM-DDTHH:mm:ss.sssZ"

  // --- 目标三件套 ---
  skill_id:   string;      // 目标 Skill 标识, 与 EvolveContext.skill_id 一致
  section:    Section;     // ⚠️ 禁止 "core_body"; executor 接到 core_body 直接拦截
  level:      Level;       // 风险等级, 最终裁定 (覆盖 analyzer.riskSuggestion)

  // --- 指令三件套 ---
  action:         ActionSpec;   // 按 level 不同的具体动作 (见 §2.1)
  patch_ref:      PatchRef;     // 补丁引用 (见 §2.2)
  verification:   Verification; // 验证规则 (见 §2.3)

  // --- 回溯字段 ---
  judge_ref:      string;       // 指回本 JudgeResult 自身 task_id, 用于审计回溯
                              // (当 JudgeResult 被二次转发/包装时使用)

  // --- 状态字段 ---
  status:         ResultStatus; // "approved" | "rejected"
  reject_reason:  RejectReason | null;  // 驳回时三件套; 通过时为 null

  // --- V1.1 可选扩展(并行但语义独立,详见 §2.5 / §8) ---
  preflight_plan?:      PreflightPlan;     // Planner 阶段产出(前瞻,"将要如何执行")
  evaluation_report?:   EvaluationReport;  // §8 acceptance_verify 产出(回顾,"执行结果是否被接受")
}

/**
 * ⚠️ preflight_plan 与 evaluation_report 字段并存但语义独立:
 *
 * - preflight_plan (Prospective): Planner 阶段产出,七重审核**前**,
 *   字段语义 = "将要如何执行"。可选,缺省时降级为无 planner 模式。
 *
 * - evaluation_report (Retrospective): §8 acceptance_verify 产出,七重审核**后**,
 *   字段语义 = "执行结果是否被接受"。仅 factory_kind ∈ {refine, fusion, workflow} 时存在。
 *
 * 二者校验逻辑独立,不得交叉耦合(详见 ADR-015)。
 */
```

### 2.1 `action`（按 level 分支）

```typescript
interface ActionSpec {
  kind: "param_update"          // L1: 单点参数
      | "rule_append"            // L2: 规则追加 (≤5 条强关联)
      | "skill_absorb"           // L3: 跨技能吸收
      | "human_review";          // L4: 人工审批

  // L1 必填, 其他 level 为 null
  param_path?:  string;          // e.g. "runtime_params.timeout_ms"
  from_value?:  string | number | boolean | null;  // 旧值 (用于回滚)
  to_value?:    string | number | boolean | null;  // 新值

  // L2 必填, 最多 5 条
  rules?: Array<{
    rule_id:    string;          // 建议 "R-<skill>-<seq>"
    anchor:     string;          // 锚点位置: e.g. "evolvable_section.retries"
    snippet:    string;          // 待追加的规则原文
    rationale:  string;          // 关联的报错堆栈/调用分布
  }>;

  // L3 必填
  source_skill_id?:    string;
  absorption_ratio?:   number;    // (0, 1], 借鉴比例
  shadow_pct?:         number;    // 0.01 = 1%

  // L4 必填
  human_review_packet?: {
    change_plan_ref: string;      // 指向 analyzer 投递的 ChangePlan
    manifest_ref:    string;      // 指向 manifest.md
    patch_ref:       string;      // 指向 .patch
  };
}
```

### 2.2 `patch_ref`

```typescript
interface PatchRef {
  path:  string;   // 临时目录路径, e.g. "~/.mavis/plans/<planId>/workspace/drafts/analyzer/<skill-id>/<ticket-id>.patch"
  hash:  string;   // 补丁文件 SHA-256 哈希, executor 校验一致性
}
```

### 2.3 `verification`

```typescript
interface Verification {
  metrics:         string[];   // 监控指标列表, e.g. ["error_rate", "p95_latency_ms"]
  duration_ms:     number;     // 监控窗口长度 (L3 默认 24h, L2 沙盒按需)
  rollback_on_breach: boolean; // 任意指标越界时是否自动回滚 (默认 true)
  thresholds?:     Record<string, number | string>;  // 指标 → 阈值, 缺省时回退 rules.json.l3_metrics
}
```

### 2.4 `reject_reason`（驳回时三件套）

```typescript
interface RejectReason {
  failed_check:
    | "pain_trigger"        // ① 疼痛触发
    | "skill_permission"    // ② 技能权限
    | "global_quota"        // ③ 全局配额
    | "level_judgment"      // ④ 风险等级
    | "l1_param_delta"      // ⑤ L1 参数突变
    | "l3_admission"        // ⑥ L3 准入
    | "circuit_breaker"     // ⑦ 熔断
    | "schema_violation"    // 输入 ChangePlan 字段缺失/类型错误
    | "core_body_touched"   // 触达 core_body (executor 拦截时使用)
    | "archive_locked";     // 归档技能在锁定窗口内

  evidence: {
    rule_field:  string;     // 命中的规则字段路径, e.g. "pain.failure_rate_threshold"
    rule_value:  number | string;
    observed:    number | string;
  };

  remediation: string;       // 可机读的下一步动作, e.g. "wait_quota_reset:2026-07-01T00:00:00Z"
}
```

### 2.5 `preflight_plan`（V1.1 新增 · Planner 阶段产出 · optional）

```typescript
interface PreflightPlan {
  steps: Array<{
    actor:            string;   // 执行者, e.g. "executor" | "auditor" | "orchestrator"
    action:           string;   // 动作描述, e.g. "modify_param" | "apply_patch" | "snapshot_rollback"
    estimated_cost:   number;   // 预估成本(USD), 来源 rules.cost.budget 估算
  }>;
  gates: Array<{
    metric:    string;   // 验证指标名, 与 verification.metrics[] 对齐
    threshold: number;   // 阈值, 与 verification.thresholds{} 对齐
  }>;
  rollback: {
    vector:    string;   // 回滚指令, e.g. "executor:snapshot:rollback_to:<previous_task_id>"
  };
}
```

**字段约束**：

| 字段 | 类型 | 必填 | 上限 |
|------|------|------|------|
| `steps` | array | optional | 长度 ≤ 10 |
| `steps[].actor` | string | 必填 | — |
| `steps[].action` | string | optional | — |
| `steps[].estimated_cost` | number | optional | ≥ 0(USD) |
| `gates` | array | optional | 长度 ≤ 5 |
| `gates[].metric` | string | 必填 | — |
| `gates[].threshold` | number | 必填 | — |
| `rollback` | object | optional | — |
| `rollback.vector` | string | 必填(若 `rollback` 存在) | 长度 ≤ 200 |

**降级路径**：

- 字段缺失 / 类型错误 → 静默降级,`preflight_plan` 不挂载,走 V1.0 行为
- 长度超上限 → 静默降级,不发 warning
- Planner 阶段异常 → 同上

**与 `evaluation_report` 区分**：

| 字段 | 时机 | 语义 |
|------|------|------|
| `preflight_plan` | 七重审核**前**(Planner 阶段) | "将要如何执行"(前瞻) |
| `evaluation_report` | 七重审核**后**(§8 acceptance_verify) | "执行结果是否被接受"(回顾) |

二者并存但校验独立,详见 ADR-015。

---

## 8. `evaluation_report`（V1.1 新增 · §8 acceptance_verify 产出 · optional）

```typescript
interface EvaluationReport {
  acceptance_passed:  boolean;  // 整体验收是否通过
  factory_kind:       "refine" | "fusion" | "workflow";
  checked_rules:      string[]; // 已检查的规则名列表, e.g. ["baseline_hash_match"]
  metrics: {
    exec_time_ms?:    number;   // 执行耗时
    token_cost?:      number;   // LLM token 成本
    memory_mb?:       number;   // 内存峰值
    error_rate?:      number;   // 错误率
  };
  judge_signoff:      "approved" | "rejected";
  timestamp:          string;   // ISO8601
}
```

**触发条件**：`context.factory_kind ∈ {refine, fusion, workflow}`。L1 / L2 / L3 / L4 + pain + archive_wakeup 等**不触发**。

**与 `preflight_plan` 校验独立**：见 §2.5 对比表。

---

## 3. 状态机与字段存在性约束

```
                  ┌──────────────┐
   ChangePlan ──▶ │  judge 审核   │
                  └──────┬───────┘
                         │
        ┌────────────────┴────────────────┐
        ▼                                 ▼
  status: "approved"                status: "rejected"
  reject_reason: null               reject_reason: { failed_check, evidence, remediation }
  action: 必填 (按 level)            action: 必填 (用于回退给 analyzer 重审)
  patch_ref: 必填                   patch_ref: 必填 (回退原 patch)
  verification: 必填                verification: 必填 (回退时仍记录建议监控项)
  level: 必填 (L1/L2/L3/L4)         level: 必填 (analyzer 原 riskSuggestion, 用于回退)
  executionMode (旧): 禁止使用       executionMode (旧): 禁止使用
```

**关键约束**：

| 字段            | approved        | rejected         |
|-----------------|-----------------|------------------|
| `level`         | ∈ {L1, L2, L3, L4} | 同上（保留 analyzer 原建议，便于回退） |
| `action`        | 必填，按 level 约束具体子字段 | 必填（用于回退原方案） |
| `reject_reason` | **必须为 null** | **必须为非 null**（三件齐全） |
| `verification`  | 必填 | 必填（保留建议监控项，便于人工审批时参考） |
| `patch_ref`     | 必填（executor apply 用） | 必填（用于把原 patch 退回给 analyzer） |

**禁止状态**：不得出现 `status: "approved"` 且 `reject_reason: {...}` 的「半通过」状态——任何一项不通过即 `rejected`，与执行模式无关。

---

## 4. 示例

### 4.1 Approved — L1 参数突变

```json
{
  "version": "1.0.0",
  "task_id": "plan_d35d2680:9f1c-4711-aaaa-bbbb0001",
  "timestamp": "2026-06-29T22:30:00.000Z",
  "skill_id": "docx",
  "section": "runtime_params",
  "level": "L1",
  "status": "approved",
  "reject_reason": null,
  "action": {
    "kind": "param_update",
    "param_path": "runtime_params.timeout_ms",
    "from_value": 30000,
    "to_value": 45000
  },
  "patch_ref": {
    "path": "~/.mavis/plans/plan_d35d2680/workspace/drafts/analyzer/docx/t-9f1c.patch",
    "hash": "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  },
  "verification": {
    "metrics": ["error_rate", "p95_latency_ms"],
    "duration_ms": 600000,
    "rollback_on_breach": true,
    "thresholds": { "error_rate_max": 0.01, "p95_latency_ms_max": 5000 }
  },
  "judge_ref": "plan_d35d2680:9f1c-4711-aaaa-bbbb0001"
}
```

### 4.2 Approved — L2 规则追加

```json
{
  "version": "1.0.0",
  "task_id": "plan_d35d2680:9f1c-4711-aaaa-bbbb0002",
  "timestamp": "2026-06-29T22:35:00.000Z",
  "skill_id": "pptx",
  "section": "evolvable_section",
  "level": "L2",
  "status": "approved",
  "reject_reason": null,
  "action": {
    "kind": "rule_append",
    "rules": [
      {
        "rule_id": "R-pptx-001",
        "anchor": "evolvable_section.input_validation",
        "snippet": "if (slide_count < 0) throw new InvalidSlideCountError(slide_count);",
        "rationale": "fix: P0 错误 'cannot read length of undefined' 在 slide_count=0 触发"
      }
    ]
  },
  "patch_ref": {
    "path": "~/.mavis/plans/plan_d35d2680/workspace/drafts/analyzer/pptx/t-9f1c-2.patch",
    "hash": "sha256:7d38c6c4b8b07e23afd1f7d9e4d6b3a4e8b1d0e5f6a7b8c9d0e1f2a3b4c5d6e7"
  },
  "verification": {
    "metrics": ["error_rate", "regression_suite_pass_rate"],
    "duration_ms": 0,
    "rollback_on_breach": true,
    "thresholds": { "regression_suite_pass_rate_min": 1.0 }
  },
  "judge_ref": "plan_d35d2680:9f1c-4711-aaaa-bbbb0002"
}
```

### 4.3 Approved — L3 影子流量

```json
{
  "version": "1.0.0",
  "task_id": "plan_d35d2680:9f1c-4711-aaaa-bbbb0003",
  "timestamp": "2026-06-29T22:40:00.000Z",
  "skill_id": "pdf",
  "section": "evolvable_section",
  "level": "L3",
  "status": "approved",
  "reject_reason": null,
  "action": {
    "kind": "skill_absorb",
    "source_skill_id": "xlsx",
    "absorption_ratio": 0.35,
    "shadow_pct": 0.01
  },
  "patch_ref": {
    "path": "~/.mavis/plans/plan_d35d2680/workspace/drafts/analyzer/pdf/t-9f1c-3.patch",
    "hash": "sha256:c5b8a3e2d1f0e9d8c7b6a5f4e3d2c1b0a9f8e7d6c5b4a3f2e1d0c9b8a7f6e5d4"
  },
  "verification": {
    "metrics": ["error_rate", "p95_latency_ms", "shadow_match_rate"],
    "duration_ms": 86400000,
    "rollback_on_breach": true,
    "thresholds": { "error_rate_max": 0.005, "p95_latency_ms_max": 8000, "shadow_match_rate_min": 0.95 }
  },
  "judge_ref": "plan_d35d2680:9f1c-4711-aaaa-bbbb0003"
}
```

### 4.4 Rejected — L1 参数突变超阈值

```json
{
  "version": "1.0.0",
  "task_id": "plan_d35d2680:9f1c-4711-aaaa-bbbb0099",
  "timestamp": "2026-06-29T22:50:00.000Z",
  "skill_id": "docx",
  "section": "runtime_params",
  "level": "L2",
  "status": "rejected",
  "action": {
    "kind": "param_update",
    "param_path": "runtime_params.timeout_ms",
    "from_value": 30000,
    "to_value": 90000
  },
  "patch_ref": {
    "path": "~/.mavis/plans/plan_d35d2680/workspace/drafts/analyzer/docx/t-9f1c-99.patch",
    "hash": "sha256:0000000000000000000000000000000000000000000000000000000000000000"
  },
  "verification": {
    "metrics": ["error_rate", "p95_latency_ms"],
    "duration_ms": 0,
    "rollback_on_breach": true
  },
  "judge_ref": "plan_d35d2680:9f1c-4711-aaaa-bbbb0099",
  "reject_reason": {
    "failed_check": "l1_param_delta",
    "evidence": {
      "rule_field": "rules.l1_param_delta_max_pct",
      "rule_value": 50,
      "observed": 200
    },
    "remediation": "delta=+200% 超过 ±50% 阈值, 已自动升级为 L2. 等待 analyzer 走沙盒回归流程重新提报"
  }
}
```

### 4.5 Rejected — 全局配额耗尽

```json
{
  "version": "1.0.0",
  "task_id": "plan_d35d2680:9f1c-4711-aaaa-bbbb0100",
  "timestamp": "2026-06-29T22:55:00.000Z",
  "skill_id": "xlsx",
  "section": "evolvable_section",
  "level": "L2",
  "status": "rejected",
  "action": { "kind": "rule_append", "rules": [] },
  "patch_ref": {
    "path": "~/.mavis/plans/plan_d35d2680/workspace/drafts/analyzer/xlsx/t-9f1c-100.patch",
    "hash": "sha256:1111111111111111111111111111111111111111111111111111111111111111"
  },
  "verification": {
    "metrics": ["error_rate"],
    "duration_ms": 0,
    "rollback_on_breach": true
  },
  "judge_ref": "plan_d35d2680:9f1c-4711-aaaa-bbbb0100",
  "reject_reason": {
    "failed_check": "global_quota",
    "evidence": {
      "rule_field": "rules.weekly_iteration_quota",
      "rule_value": 3,
      "observed": 3
    },
    "remediation": "wait_quota_reset:2026-06-30T00:00:00Z; quota 已耗尽, 拒绝任何非 archive 唤醒任务"
  }
}
```

---

## 5. 版本与变更流程

### 5.1 semver 规则

- **MAJOR（不兼容）**：字段重命名、字段删除、字段类型变更、状态机分支调整、新增必填字段、重命名现有 optional 字段。
  - 影响：必须同时升级 judge 端产出代码 + executor 端消费代码；任何一方未升级前不能上线。
- **MINOR（兼容）**：新增可选字段(如 `preflight_plan`)、新增枚举值（在已有可选值集合的尾部追加，不重新编号）、新增可选子文档、新增 type alias。
- **PATCH**：仅文档 / 注释 / 示例修订。

### 5.2 修改流程（**等同于修改宪法**）

1. **提起变更单**：在 `~/.mavis/agents/skill-evolution-shared/CHANGELOG.md` 中写明变更动机、影响面、迁移路径。
2. **触发 5 Agent 同步审查**：调用 `skill-evolution-auditor` 召集 5 Agent 同步 patch `agent.md`（替换字段名 + 替换示例值）。
3. **冻结窗口**：变更单从起到落地，至少保留 **48 小时**冷静期，期间任何 agent 不得引用未发布的草案字段。
4. **生效发布**：所有 5 Agent `agent.md` 更新完成 + rules.json `version` 同步升级 + 旧 `JudgeResult` 兼容窗口期 ≥ 1 周。
5. **审计留档**：`skill-evolution-auditor` 写入全链路升级报告。

### 5.3 兼容窗口

- 旧 MAJOR 版本至少保留 **1 周**的灰度期，executor 同时接受新旧两种字段名。
- 灰度期结束前未升级的 agent 强制触发 `schema_violation` 驳回，**不是「宽容一下」**——这是刚性约束。

---

## 6. 引用关系（上下游）

```
                    ┌─────────────────────────────┐
                    │  skill-evolution-shared/    │
                    │    JudgeResult.schema.md    │  ← 本文档 (宪法层契约)
                    └──────────┬──────────────────┘
                               │
                  ┌────────────┴────────────┐
                  ▼                         ▼
        ┌──────────────────┐      ┌────────────────────┐
        │  judge (生产)    │      │  executor (消费)   │
        │  7 重审核 →      │ ───▶ │  按 level 分级执行 │
        │  JudgeResult     │      │  按 action 落地    │
        └────────┬─────────┘      └─────────┬──────────┘
                 │                          │
                 └──────────┬───────────────┘
                            ▼
                ┌────────────────────────┐
                │  auditor (旁路留痕)    │
                │  全链路审计 + 止损     │
                └────────────────────────┘
```

- **生产方**：`skill-evolution-judge` 唯一产出 `JudgeResult`。
- **消费方**：`skill-evolution-executor` 唯一消费 `JudgeResult`。
- **旁路**：`skill-evolution-auditor` 镜像读取，仅用于留痕与告警；**不消费 `action` 字段**。
- **不引用方**：`skill-evolution-monitor` / `skill-evolution-analyzer` 不应在本工作流中接触 `JudgeResult`（analyzer 收到的是驳回回退包，字段集是同一个 schema，但语义是「回退」而非「执行」）。

---

## 7. 与「执行模式指令」的对齐

| 本 schema 字段  | 旧 `agent.md` 字段（judge 端） | 旧 `agent.md` 字段（executor 端） | 状态     |
|-----------------|--------------------------------|------------------------------------|----------|
| `level`         | `executionMode`                | `level`                            | 统一为 `level` |
| `action`        | `instructionPayload`           | `action`                           | 统一为 `action` |
| `skill_id`      | (隐含)                         | `target_skill`                     | 统一为 `skill_id` |
| `section`       | (隐含)                         | `target_section`                   | 统一为 `section` |
| `patch_ref`     | (隐含)                         | `patch_ref`                        | **已对齐**，保留 |
| `verification`  | (隐含)                         | `verification`                     | **已对齐**，保留 |
| `status`        | (隐含在「驳回」/「放行」叙述)  | (隐含在「放行/驳回」叙述)          | 显式为 `status` |
| `reject_reason` | `rejectReason`                 | (未明确)                           | 统一为 `reject_reason`，必带三件套 |
| `judge_ref`     | (无)                           | (无)                               | 新增，便于回溯 |

> **本 schema 落地后，5 份 `agent.md` 的字段名引用都必须改为本表左侧的标准名**——这是「4 个红点」中第一项「字段名错位」的标准答案。
