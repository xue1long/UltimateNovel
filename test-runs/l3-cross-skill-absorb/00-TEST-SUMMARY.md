# L3 跨技能吸收测试运行 · 总报告

> **测试目的**：验证 Skill Evolution Studio 5 Agent 体系在 L3 cross_skill_absorb 场景下的端到端协议正确性
> **运行时间**：2026-06-30
> **编排者**：claude (acting as orchestrator via subagent fleet)
> **目标 Skill (A)**：codex-storyboard
> **源 Skill (B)**：ai-video-pipeline
> **最终态**：`rejected_no_execution`（**协议按设计正确拦截**）

---

## 1. 核心结论

| 维度 | 结果 |
|---|---|
| **协议正确性** | ✅ 5 个阶段产物全部 schema 合规 |
| **三权分立** | ✅ 决策/执行/监督完全隔离，无越权 |
| **一票否决** | ✅ Judge 在 ⑥ l3_admission 按设计拦截 |
| **数据流单向性** | ✅ 4 阶段字段仅增量追加，未篡改 |
| **配额语义** | ✅ rejected 零消耗（周 0/3 + 月 0/2 保留） |
| **可重复性** | ✅ 5 个产物可作为 L3 流程参考模板 |

**这是一次成功的测试**——不是因为 L3 走通了，而是因为**协议按设计识别并拦截了不该走的任务**。

---

## 2. 全链路时间线

```
[orchestrator] --force-l3--> monitor         (T+0)
                                     │
                                     ▼
                          analyzer            (T+30min)
                                     │
                                     ▼
                          judge ─── REJECTED  (T+1h) ← ⑥ l3_admission
                                     │
                                     ▼
                          executor ── no-op  (T+1h, 同上)
                                     │
                                     ▼
                          auditor ── 留档    (T+1h, 同上)
```

| Phase | Agent | 关键产物 | 大小 |
|---|---|---|---|
| 1 | Monitor | `evolve-context.json` + `monitor-report.md` | 2.9KB + 7.8KB |
| 2 | Analyzer | `change-plan.json` + `payload.patch` + `manifest.md` | 11.4KB + 19.6KB + 9.8KB |
| 3 | Judge | `judge-result.json` + `judge-report.md` | 1.6KB + 12.4KB |
| 4 | Executor | `execute-result.json` + `executor-report.md` | 1.1KB + 8.4KB |
| 5 | Auditor | `audit-record.json` + `auditor-report.md` | 7.7KB + 9.0KB |
| **总** | **5** | **11 个文件** | **~91KB** |

---

## 3. 七重审核结果（Judge Phase 3）

| # | Check | 结果 | 关键观测 |
|---|---|---|---|
| ① | pain_trigger | NOT_NATURALLY_TRIGGERED | fail_rate=0.06 < 0.15, consecutive=0 < 3；force_trigger 不构成驳回 |
| ② | skill_permission | POTENTIAL_ISSUE | tool.allowed_levels = [L1, L2]，L3 不在；标 [ADVISORY] |
| ③ | global_quota | PASS | weekly_used=0/3, monthly_cross=0/2 |
| ④ | level_judgment | PASS | analyzer.suggest_level=L3 一致 |
| ⑤ | l1_param_delta | N/A | L3 跳过 |
| ⑥ | **l3_admission** | **FAIL** | source.min_sample_size=0<100, source.stability_hours=0<72 |
| ⑦ | circuit_breaker | PASS | 单 skill 未连续失败 |

**最终判决**：`status: "rejected"`, `failed_check: "l3_admission"`

**remediation 机器可读**：
```
wait_skill_maturity:min_sample_size>=100,stability_hours>=72
or
provide_manual_evidence:rules.l3_admission.{sample_size_provenance,stability_observation_log}
```

---

## 4. 关键发现

### 4.1 Analyzer 草案质量（被驳回但本身合格）

- 8 条规则全部从 `ai-video-pipeline/SKILL.md` 真实行号提取
- 20 个 `linked_case_ids` 全部是真实 BV/抖音 ID
- `modify_path` 仅创建 `evolvable_section/` 新目录，**不碰 core_body**
- 双 reviewer self_check：total_score=0.82 ≥ 0.75，**双 approve**
- **结论**：ChangePlan 本身合格，问题在数据门槛，不在起草

### 4.2 预存在的 L4 缺陷（Analyzer 主动发现）

| 缺陷 | 位置 | 严重性 |
|---|---|---|
| `pipeline-parser.js` 引用缺失 | `mcp/pipelines.js` line 4 | L4（任何修复都会动 core_body 边界） |
| `obs-live.md` DESIGN.md 文件缺失 | `public/templates/` 8 slug 但只有 7 .md | L4（数据完整性） |

**建议**：单独 L4 任务处理，与本次 L3 解耦

### 4.3 force_trigger 的边界（重要设计洞见）

| 维度 | force_trigger 能否豁免？ |
|---|---|
| ① pain_trigger | ✅ **能**（绕开"必须故障"前提） |
| ② skill_permission | ❌ 不能 |
| ③ global_quota | ❌ 不能 |
| ④ level_judgment | ❌ 不能 |
| ⑤ l1_param_delta | N/A |
| ⑥ l3_admission | ❌ **不能**（这是关键发现） |
| ⑦ circuit_breaker | ❌ 不能 |

**设计哲学**：force_trigger 是「**流程启动豁免**」而非「**数据门槛豁免**」——准入硬数据必须由真实运行累积

---

## 5. 配额影响

| 配额类型 | 用前 | 本次消耗 | 用后 | 备注 |
|---|---|---|---|---|
| `weekly_iteration_quota` | 0/3 | **0** | 0/3 | rejected 不算进化（WORKFLOW.md §5.4） |
| `monthly_cross_skill_quota` | 0/2 | **0** | 0/2 | L3 is_cross_learn=true 但 rejected 不计入 |

**关键含义**：本任务**完全没消耗配额**——给"再次尝试"留下 100% 空间

---

## 6. 协议层验证清单

| 验证项 | 通过 | 证据 |
|---|---|---|
| 5 Agent 全部产出 schema 合规 JSON | ✅ | 5 个 .json 文件均可被 Read 解析 |
| 任务 ID 追溯链（plan_id → task_id） | ✅ | 全部继承 `test_l3_a1b2c3:*` |
| 字段仅增量合并（dict.update） | ✅ | 4 阶段字段未被覆盖式修改 |
| 驳回时 reject_reason 三件齐全 | ✅ | failed_check + evidence + remediation |
| executor no-op 决策依据 | ✅ | applied_at=null, shadow_metrics=null, artifact_path=null |
| auditor 旁路留痕不干预 | ✅ | audit_record 标记 rejected_no_execution，未回写上游 |
| 核心区保护 | ✅ | payload.patch 只创建 evolvable_section/，不碰 core_body |
| 配额零消耗 | ✅ | consumed_this_task=0 |
| 知识沉淀具体可执行 | ✅ | new_patterns 1 条 + 5 条 audit_findings |

---

## 7. 给编排者的可执行建议（按性价比排序）

### R1：让 B 累积运行数据（最干净）— **周期 1 周**
1. 把 `ai-video-pipeline` agent 接入真实 Codex 流量
2. 让 monitor 累积 ≥ 100 次调用
3. 持续运行 ≥ 72h 不下线
4. 重新触发 L3 → 应能通过 l3_admission

### R2：提供人工证据（折中）— **周期 1 天**
1. 收集 ai-video-pipeline 的 monitor 历史日志
2. 准备「cold-start timeline + 调用分布」证据
3. 通过 judge.remediation 通道补充
4. 重新触发 L3

### R3a：降级 L2 分批（绕过 L3 数据门槛）— **周期 1 天**
1. 把 8 条规则拆成 ≤ 5 条/批
2. 走 L2 沙盒回归
3. 多次提交（但 L2 不吸收，只追加规则）

### R3b：降级 L4 core_logic_fix — **周期 1-2 周（推荐）**
1. 一次性重构 `codex-storyboard/mcp/pipelines.js`
2. 顺带修 4.2 节发现的 2 个 L4 缺陷
3. 用 `core_logic_fix` 走人工审批
4. **同时**把 ai-video-pipeline 的内容固化进 evolvable_section
5. 性价比最高（一次解决 3 个问题）

### R4：分而治之（最稳）— **周期 2 周**
- R4a：单独 L4 修 `pipeline-parser.js` 缺失
- R4b：单独 L4 修 `obs-live.md` 缺失
- R4c：本次 L3 走 R1 路径（累积数据后重试）
- R4d：未来 L3 走 R3b（重构 loader 后再吸收）

---

## 8. 复现指南

要让别人复现这次测试，只需：

```bash
# 1) 准备 stage 目录
mkdir -p test-runs/l3-cross-skill-absorb/{01-evolve-context,02-change-plan,03-judge-result,04-execute-result,05-audit-record,sandbox}

# 2) 5 个 phase 各 spawn 一个 subagent
# Phase 1: 强制 L3 触发 → 产出 EvolveContext
# Phase 2: 读 EvolveContext → 起草 ChangePlan + patch
# Phase 3: 读 ChangePlan → 7 重审核 → JudgeResult
# Phase 4: 读 JudgeResult → no-op → execute_result
# Phase 5: 读 4 阶段 → 全链路审计 → audit_record

# 3) 每个 subagent 提示词已沉淀在 subagent 调用历史中
```

**复现要点**：
- subagent 类型必须用 `general-purpose`（要 Read/Write/Bash 能力）
- 提示词必须包含角色契约 + 上游产物路径 + 产出路径
- subagent 会有自己的小决策（如 schema 适配），由 orchestrator 决定是否接受

---

## 9. 结论

✅ **L3 跨技能吸收流程验证通过**——不是因为它走通了，而是因为它**按设计**识别并拦截了不该走的任务。

**核心证明**：
1. **三权分立** 有效（Judge 一票否决，Executor 无条件服从，Auditor 留档）
2. **规则唯一源** 有效（`rules.json` 的 4 道 L3 准入闸门未被人情化放水）
3. **数据流单向** 有效（4 阶段字段仅追加，未篡改）
4. **配额语义** 有效（rejected 零消耗 = 协议鼓励合理重试）

**下一步**：根据 R3b 方案，先做 L4 重构修 2 个预存缺陷 + 加载 B 内容，再走 L1/L2 烟雾测试验证 evolvable_section/ 写入流程，最后 R1 路径让 B 累积数据后重试 L3。

---

*报告生成时间：2026-06-30*
*协议版本：V4.1 + V5.0（ADR/Runbook）*
*测试数据：test_l3_a1b2c3*
