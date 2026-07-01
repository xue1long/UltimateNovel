# ADR-014: monitor 疼痛分级 (pain_grade A/B/C)

> **状态**:已采纳(V1.1 M4 引入)
> **日期**:2026-07-01
> **影响范围**:monitor_agent 输出格式 + `.claude/rules.json` schema + evolution_log 写入路径分流

## 背景

V1.1 Factory 7 角色中,Monitor & Feedback 是唯一的客观数据采集入口,但目前 V1.0 / V1.1 已经积压了三种"疼痛"语义未做区分:

| 场景 | 当前落地 | 痛点 |
|---|---|---|
| 跨 Skill 系统性故障(如同一 backend 抖动影响 5 个 Skill) | 全部按 `pain` 触发,逐个派单给 analyzer | 5 个 analyzer 任务互相看不见,根因被切成碎片 |
| 单 Skill 规则/参数缺陷 | 同上 | 走相同的痛点流程,优先级合理但形态不同 |
| 短暂网络抖动 / timeout 噪声(15 分钟内 1-2 次) | 同样进 pain 流程,污染故障库 | 大部分时间在追幽灵问题 |

具体证据:

- V1.0 `monitor.md` L18-29 的 `pain` 触发条件是「**单 Skill** 周失败率 / 样本量 / 连续报错」三件套,完全无法表达"跨 Skill 共因"。
- `evolution_log/*.jsonl` 当前**只有一条流**(PR#1 引入双轨后是 `*.thought.jsonl` / `*.fault.jsonl` 两路),但**写什么内容不分类**——A 级"洞察"和 B 级"故障"在写入路径上分流了,语义上还是混着。
- 用户/系统 Feedback 用 `feedback_severity ∈ {low, medium, high}`(V1.1 已有),而 monitor 的客观计数一直没有对应字段,反馈分类与系统分类**互相对不上**。

## 决策

**采用 `pain_grade ∈ {A, B, C}` 三级(纯计数型分级,非判决)**。

### 1. 阈值与触发条件(全部在 `rules.json → pain_grade.*` 注入)

| `pain_grade` | 触发条件(纯计数,monitor 不解析根因) | 写入路径 |
|---|---|---|
| **A** | 同根因命中 ≥ `pain_grade.level_A_cross_skill_threshold` 个 Skill(默认 3),发生在最近 `pain_grade.level_A_lookback_days` 天内(默认 7 天) | `evolution_log/<date>.thought.jsonl` |
| **B** | 不满足 A 的跨 Skill 条件,单 Skill 规则/参数缺陷 | `evolution_log/<date>.fault.jsonl` |
| **C** | `pain_grade.level_C_transient_window_minutes` 分钟(默认 15)内累计 ≤ `pain_grade.level_C_max_calls` 次(默认 5)的瞬时错误 | **不写日志**(纯噪声) |

### 2. 监控流程(Monitor 单方执行)

```
1. 拉取本周期所有 Skill 原始日志
2. 按 errors 分类聚合(不解析根因,只按 stack trace hash 归类)
3. 滑动窗口判断:
   - 若任一 stack-hash 在 [now - level_A_lookback_days, now] 内跨 ≥ level_A_cross_skill_threshold 个 Skill → A
   - 否则若任一 Skill 满足 V1.0 pain.* 三件套 → B
   - 否则若任一 Skill 在 [now - level_C_transient_window_minutes, now] 内累计 ≤ level_C_max_calls 次错误 → C(静默 drop)
   - 其余(> C 阈值但 < B 阈值)→ 走原有 V1.0 pain 链路(由 analyzer 决定派单)
4. A → 写 thought.jsonl | B → 写 fault.jsonl | C → 仅内部计数
5. 不做风险裁决(那是 judge 的事)
```

### 3. 与四不原则的对齐

`pain_grade` 是**纯计数**(几个 Skill / 几次错误),**不**包含"严重度 / 风险等级"等任何价值判断。Monitor 输出 A/B/C 后,直接交给下游 analyzer(对 B / 走原有 pain 链路)或 auditor(对 A 跨 Skill 共因做横向审计),**不**做"这个错误严不严重"的判决。

## §理由(命名规则 — 回应 Bug #5)

`pain_grade` 而非 `pain_severity` 的四个原因:

1. **`severity` 在 `monitor.md` L34 是禁词**。`monitor.md`「四不原则」明确写:
   > ❌ **不判决**:不判定风险等级、不裁定配额是否冻结、不决定是否启动进化、不决定是否签发 `archive_wakeup`。
   
   `severity` 字面就带"严重程度 / 风险等级"含义,继续用 `pain_severity` 等于让 monitor 在 body 内做风险裁决——这是宪法级违反。

2. **`grade` 是 counting 的同义词**。英文里 `grade` 一词同时具有"分级"和"按数值/计数划分"的双重含义(类似地震的 magnitude grade、矿砂的 ore grade),不附带"严重度 / 风险"语义。`pain_grade` 字面就是"按计数划分的级别",与 monitor 的纯计数职责严格对齐。

3. **与既有的 `feedback_severity` 区分**。V1.1 Feedback 子通道(`monitor.md` L218-244)用 `feedback_severity ∈ {low, medium, high}` 表示**用户输入的主观严重度**。如果 monitor 也用 `severity`,两个字段同名不同源,字段对齐时(比如 analyzer 接收 evolve context)会出现歧义。`pain_grade` 与 `feedback_severity` 名字正交,源不同、语义不同、字段名不冲突。

4. **演进路径平滑**。V1.0 的 `pain.*` 命名是中性词,既不是 severity 也不是 grade;V1.1 把 monitor 的"分类扩展"用 `pain_grade` 命名,保留 `pain.*` 为基础判定三件套,新字段属于叠加而非替代。未来如果要再升级(比如加 `pain_pattern` 描述共因形状),命名空间也清晰。

## 副作用与缓解

| 副作用 | 触发场景 | 缓解 |
|---|---|---|
| `monitor.md` §Own 新增 bullet | monitor 输出格式 | 在 §Own 末尾追加,§Don't own 与 §How you work 不动;`feedback_severity` 字段保留不动,反向兼容 |
| `rules.json` schema 新增 `pain_grade` 块 | `--strict` 模式校验 | `scripts/check_rules_json.py` 同步更新 `REQUIRED_BLOCKS_STRICT`(加 `pain_grade`) + 新增 `_STRICT_ALIASES` 兼容层(老 V1.0 命名的 `skill_level` / `l1_param` / `circuit_breaker` 仍可走 alias 通过 strict) |
| `evolution_log` 写入路径分流(A→thought / B→fault) | monitor 实际写日志时 | 配合 ADR-013(双轨制)实现;`scripts/check_evolution_log.py`(PR#1)已经支持双轨 schema,无需改动 |
| `feedback_severity` 仍用 `severity` 命名 | Feedback 子通道不被新命名影响 | `feedback_severity` 是用户输入字段,语义天然是"用户评判严重度",不属于 monitor「不判决」的禁区;两字段不冲突 |
| 文档同步 | docs/ 中可能有人引用旧字段名 | FACTORY-CONVENTION §1.5.1 新增章节明确分类规则;runbook `pain-grade-triage.md` 给出运维响应 SOP |

## 与其他 ADR 的关系

- **遵循 ADR-002(规则唯一源)**:所有阈值在 `.claude/rules.json → pain_grade.*`,monitor body 内不出现任何数字阈值。
- **配合 ADR-013(evolution_log 双轨制)**:A 级 → `*.thought.jsonl`(洞察流),B 级 → `*.fault.jsonl`(故障流);C 级不写日志。
- **配合 ADR-009(Factory 挂载策略) §1**:Monitor & Feedback 是 7 角色之一,`pain_grade` 属于 monitor 在 Factory 内的新增能力,与 subagent `monitor.md` 同步更新。
- **不冲突**:`feedback_severity` 是 V1.1 Feedback 子通道字段,见 `monitor.md` L218-244;`pain_grade` 与之正交。

## 待办

- [ ] M4 PR#2 落地后,跑 `python scripts/check_all.py --root .` 自检 17/17 PASS(check_rules_json.py 在 strict 模式下应通过)
- [ ] M4 PR#2 落地后,monitor 实际触发验证:用 test-runs/ 构造一个"跨 3 个 Skill 同根因"的样本,确认 `*.thought.jsonl` 写出
- [ ] M5 收尾时,合并 `feat/v1.1.0-m4-pr2-pain-grade` → `feat/v1.1-factory-mounting` → `main`
- [ ] V1.2 候选:把 `pain_grade` 从 monitor 视角扩展到 analyzer 视角(analyzer 收到 A 级后是否触发"横向审计 / 批量归因"链路),本次不实现
