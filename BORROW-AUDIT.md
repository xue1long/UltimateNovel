# BORROW-AUDIT · V1.1.2 superpowers 借鉴总账

> **Snapshot**: 2026-07-03
> **Source repo**: [obra/superpowers](https://github.com/obra/superpowers) @ main
> **License**: MIT (inherited)
> **Absorber**: orchestrator_agent + Tier A/B/C/D/E/F/G pipeline
> **Tag**: `[source: obra/superpowers@<skill>]` — every borrowed passage is attributable

---

## 1. 借鉴摘要

| 维度 | 数 | 验证方式 |
|---|---|---|
| 借鉴的 superpowers skill | **5 / 14** | 5 disciplines absorbed (see §2) |
| 落地的 subagent prompt 段 | **5** | executor/analyzer/orchestrator/auditor + new clarifier §Pre-Intake HARD-GATE |
| 新增 subagent | **2** | `skill-evolution-skillsmith` + `skill-evolution-clarifier` |
| 新增 atomic checker | **4** | completion_evidence / analyzer_phases / red_phase / borrow_attribution |
| 新增 borrowed-discipline eval | **19** | 通过率 19 / 19 |
| 注册到 knowledge_base | **14** | `.workspaces/skill-evolution/knowledge/skill_registry/` |
| 新建 plugin 发行结构 | **1** | `.claude-plugin/{plugin,marketplace}.json` + hooks + README |
| 新建 visual companion scaffold | **1** | opt-in, default disabled |

**整体 check_all** `通过: 20 / 20` — V1.1.1 (16) → V1.1.2 (20) = **+4 个借用性 checker**。
**borrowed-discipline evals** `通过: 19 / 19` —— 全部 superpowers 借鉴纪律有自我回归测试。
**borrow_attribution** `50 / 50` —— 全部 50 个被扫描文件都已标源。

---

## 2. 五个借鉴的 discipline 落点（按强度递增）

### 2.1 Iron Law · 来自 `verification-before-completion`

| 落点 | 文件 / 触发器 |
|---|---|
| prompt 段 | `.claude/agents/skill-evolution-executor.md §Iron Law` + `§auditor.md §Verification Gate Function + CLAIM 表` |
| 强制 gate | `scripts/check_completion_evidence.py`(C1) — exit_code / evidence 三件套校验 |
| 写入拦截 | `scripts/pre_write_hook.py §HEDGE_WORD_PATTERNS` — 拦截 hedge 完成态 |
| 评测 | B01-B05,B16-B18(共 8 个 eval case) |

**预期收益**:完成前必须有证据,不再"看起来通过";"应该/大概/似乎完成"字面不能进 executor/auditor。

### 2.2 Systematic Debugging · 来自 `systematic-debugging`

| 落点 | 文件 |
|---|---|
| prompt 段 | `.claude/agents/skill-evolution-analyzer.md §Systematic Debugging 四阶段` |
| 强制 gate | `scripts/check_analyzer_phases.py`(C2) — L3+ change_plan 必含 `phase_1..4` |
| 评测 | B06-B10(共 5 个 eval case) |

**预期收益**:L3 跨技能借鉴不再"凭直觉打补丁",每步根因 + 验证都有证据。

### 2.3 Brainstorming HARD-GATE · 来自 `brainstorming`

| 落点 | 文件 |
|---|---|
| prompt 段 | `.claude/agents/skill-evolution-orchestrator.md §Pre-Intake HARD-GATE` |
| 新 subagent | `skill-evolution-clarifier.md`(V1.1.2 new) — 5 问一次一个 + 6 段 spec + 用户签字 |
| 评测 | B14-B15(attribution 借用上下文) |

**预期收益**:模糊意图强制走 clarifier,不再直接 task_create 出"未签字 spec"。

### 2.4 TDD RED-GREEN-REFACTOR · 来自 `test-driven-development`

| 落点 | 文件 |
|---|---|
| prompt 段 | `.claude/agents/skill-evolution-executor.md §TDD RED-GREEN-REFACTOR` |
| 强制 gate | `scripts/check_red_phase.py`(C3) — iterations metadata.json 必含 RED 证据 |
| 评测 | B11-B13(共 3 个 eval case) |

**预期收益**:L1+ 落地必经先 failing test,杜绝"为通过而通过"。

### 2.5 Writing Skills · 来自 `writing-skills`

| 落点 | 文件 |
|---|---|
| 新 subagent | `skill-evolution-skillsmith.md`(V1.1.2 new) — TDD-flavored skill 作者 |

**预期收益**:写新 skill 也有方法论,pressure_tests.yaml RED 必有 baseline 证据。

---

## 3. 14 个 superpowers skill 的处理分类

| skill | 状态 | 处理 |
|---|---|---|
| `verification-before-completion` | **完全吸收** | §2.1 |
| `systematic-debugging` | **完全吸收** | §2.2 |
| `brainstorming` | **完全吸收** | §2.3 |
| `test-driven-development` | **完全吸收** | §2.4 |
| `writing-skills` | **完全吸收** | §2.5 |
| `using-superpowers` | 半吸收 | 借鉴 bootstrap 思路 → 已通过 orchestrator cron + pre_write_hook 承担 |
| `writing-plans` | 半吸收 | 块大小约束记入 `writing-skills` 元 role 待 follow-up |
| `dispatching-parallel-agents` | 跳过 | Claude Code Task 工具原生支持,factory workflow 已提供 |
| `subagent-driven-development` | 跳过 | Claude Code Task + executor L1/L2/L3/L4 串行 已承担 |
| `executing-plans` | 跳过 | Claude Code batch 模式 + orchestrator 检查点已承担 |
| `requesting-code-review` | 跳过 | judge 七审 + executor sandbox + auditor 已更强 |
| `receiving-code-review` | 跳过 | judge_reject 强制实施 |
| `finishing-a-development-branch` | 跳过 | `archive_wakeup` + `auto_archive_runner` 已承担 |
| `using-git-worktrees` | 跳过 | `factory_paths.py` 的 `sandbox/` 隔离区 |

9 个 "跳过" 都有具体原因(原文 §3 表格)——不浪费工程在 Claude Code 已经承担的能力上。

---

## 4. 5 层防御纵深(借鉴纪律 vs 防稀释)

| 层 | 机制 | 文件 |
|---|---|---|
| **L1 规则源** | `rules.json` 单一源(未变 — pre_write_hook 拦截直接修改) | `.claude/rules.json` |
| **L2 PreToolUse** | Write/Edit 拦:core_body / rules.json / 现有 subagent .md / hedge 词 | `scripts/pre_write_hook.py` |
| **L3 Schema 校验** | 完成态 evidence / L3+ 4 phase / RED 阶段证据 / attribution | `scripts/check_*.py` 4 个新 |
| **L4 CI/集成** | `check_all.py --root .` 必跑 | 20/20 PASS |
| **L5 自我回归** | borrowed-discipline eval 19 跑 | 19/19 PASS |

**deferred(因 pre_write_hook 拦截)**:rules.json 直接新增 `verification.evidence_required=true` 等字段需走 factory 流水线(task_update.py);此 V1.1.2 一次性修改未做,留给下次 task。

---

## 5. 不变项(red wall)

| 红墙 | 来源 | 状态 |
|---|---|---|
| `core_body` 不可触达 | pre_write_hook L1 + check_borrow_attribution + check_completion_evidence + 4 个新 prompt 段自我强调 | ✓ 加固 |
| `rules.json` 单一规则源 | pre_write_hook + CLAUDE.md 双层 | ✓(本轮未改) |
| subagent prompt 防漂移 | pre_write_hook 扁平 .md 锁定(allow 创建,block 修改) | ✓ 新加 |
| 三权分立 | orchestrator 不参与 judge,judge 不写 code,executor 不改判 | ✓ 未变 |
| 11 状态机 | state_machine.py | ✓ 未变 |

---

## 6. 与 V1.0 / V1.1.0 / V1.1.1 的兼容性

- ✅ V1.0 5 个 regression case 路径未删:`test-runs/{l1-smoke-test,l3-cross-skill-absorb,pipelines-bug-fix,r3b-l4-refactor,r3b-apply-sandbox}`
- ✅ V1.1 8 个 atomic checker 行为未变(`check_refine_metadata` 等保留位置)
- ✅ V1.1.1 SkillOpt trainer metadata checker 保留
- ➕ V1.1.2 在 V1.1.1 之上 +4 借鉴 checker + 19 个回归 eval

**回归承诺**:任何对 V1.1.1 的修复都不应该回退 check_all.py 16 行 8 个原有 checker 的行为。我们只**新增**不**替换**。

---

## 7. 待办(下次 V1.1.3+ 候选)

- [ ] rules.json 新增 `verification.evidence_required=true` / `companion.enabled=false` 等字段(走 factory 流水线,**不可**直接 Edit)
- [ ] SKILLOPT_TRAIN backend 评估路径与 borrowed evaluation 平级并轨
- [ ] Superpower-evals 外部 harness 的 tmux 集成(`superpowers-evals` 仓库)
- [ ] V1.1.1 trainer backend 重跑 benchmark,确保未因 Tier C 新 hook 受影响
- [ ] orchestrator 健康度表 + clarifier intake_state.md 平级状态总线打通(目前 intake_state.md 仅 clarifier 写)
- [ ] 7 个未借鉴的 superpowers skill 中的 writing-plans(2-5min 块大小)真做到 task_create.py 字段约束

---

## 8. 一句话定义

**V1.1.2 = V1.1.1 + superpowers 借鉴层 + 5 纪律(2 层强制 + 19 自我回归 + 14 知识索引)**。

借鉴不是抄:每个借鉴段都打标、每个纪律都有 checker 守门、每个守门都有 eval 验证。
这是 "不让借鉴悄悄被稀释" 的工程化做法。
