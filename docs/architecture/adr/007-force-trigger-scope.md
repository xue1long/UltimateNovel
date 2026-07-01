# ADR-007: force_trigger 的边界——仅豁免 pain_trigger,不豁免 l3_admission

> 状态:已采纳(V5.0 引入并归档)
> 日期:2026-06-30
> 影响范围:团队协作层(WORKFLOW.md 顶层触发 + Judge 七重审核)

## 背景

Mavis 顶层路由在故障响应 / 主动学习场景下需要一种「**显式强制触发 L3**」的能力——不让流程卡在「疼痛未自然触发」这一步。`shared/WORKFLOW.md §1.2` 列出了 3 种顶层触发方式:

1. **Cron 定时触发**(日常监测)
2. **显式 plan 任务触发**(故障响应 / 主动学习)
3. **Archive 紧急唤醒**(monitor 自检后投递)

其中第 2 种——`mavis team plan --allow-force-l3-trigger`——允许 orchestrator / 人工**绕过疼痛等待**直接拉起一次 L3 任务。

但 `WORKFLOW.md` / `WORKFLOW.md §1.2` **没有明确规定**这个 `force_trigger` 标志位的边界:

- 它能不能**仅**豁免 ① pain_trigger?
- 还是要**进一步**豁免 ② skill_permission / ③ global_quota / ⑥ l3_admission?
- 是否可以**一键豁免全部闸门**,由 orchestrator 单独背书?

不定义清楚这条边界,会出现两类严重问题:

1. **误读为「全豁免」** —— orchestrator 给个 `--allow-force-l3-trigger`,就以为 L3 数据门槛(样本量 ≥ 100、稳定运行 ≥ 72h)也自动让路,直接把不成熟的源技能吸收进目标 Skill,后果由 Auditor 承担
2. **拒绝合理使用** —— 误读为「连 pain_trigger 都不能豁免」,导致故障响应场景下必须先造一段故障数据才能触发 L3,延迟以小时计

2026-06-30 的 `test_l3_a1b2c3` 测试(详见 `test-runs/l3-cross-skill-absorb/00-TEST-SUMMARY.md`)**第一次在生产链路里**同时撞到了这两个边界:orchestrator 强制 L3 + 源技能数据未达门槛 + Judge 严格按规则拦截——结果证明「**仅豁免 pain_trigger,不豁免 l3_admission**」才是协议语义正确的解读。

需要一份 ADR 把这条边界**写死**,避免后续解读漂移。

## 决策

**`--allow-force-l3-trigger`(以下简称 `force_trigger`)标志位仅豁免 ① pain_trigger 检查,不豁免其他任何闸门**——② skill_permission / ③ global_quota / ④ level_judgment / ⑥ l3_admission / ⑦ circuit_breaker **一律不得被 force_trigger 绕过**。

> **一句话**:`force_trigger` 是「**流程启动豁免**」,不是「**数据门槛豁免**」——准入硬数据必须由真实运行累积,行政授权替代不了。

## 理由

### 1. 设计哲学:流程启动 vs 数据门槛

七重审核的两类闸门承担**完全不同**的职责:

| 类型 | 闸门 | 职责 | 性质 |
|---|---|---|---|
| **流程启动闸门** | ① pain_trigger | 决定「要不要启动一次进化尝试」 | **可行政豁免**——主动学习场景需要 |
| **数据门槛闸门** | ⑥ l3_admission | 决定「源 Skill 的数据够不够资格被吸收」 | **不可豁免**——必须由真实运行累积 |
| **结构性约束闸门** | ② skill_permission / ④ level_judgment / ⑤ l1_param_delta | 决定「这个变更在结构上合不合法」 | **不可豁免**——结构性质不由「是否主动」决定 |
| **资源保护闸门** | ③ global_quota / ⑦ circuit_breaker | 决定「现在能不能再放一次迭代」 | **不可豁免**——稀缺资源 + 异常保护 |

`force_trigger` 唯一要解决的痛点是「**故障响应时没时间等疼痛自然触发**」——它应该**也只应该**解决这一个痛点。任何超出此范围的豁免都会破坏其他闸门存在的理由。

### 2. 闸门豁免矩阵(以 `test_l3_a1b2c3` 为准)

| 闸门 | force_trigger 能豁免? | 理由 |
|---|---|---|
| ① pain_trigger | ✅ **是** | 强制触发的核心意义就是绕开疼痛等待(故障响应 / 主动学习) |
| ② skill_permission | ❌ 否 | 技能权限是结构性约束,`tool.allowed_levels = [L1, L2]` 不应被行政命令覆盖(L3 仍需先升权) |
| ③ global_quota | ❌ 否 | 配额是稀缺资源保护,周 3 / 月 2 是硬性节流,不能因「显式触发」而绕过 |
| ④ level_judgment | ❌ 否 | 等级判定由变更性质决定(L3 必须跨技能吸收),不是由「是否主动触发」决定 |
| ⑤ l1_param_delta | N/A | L1 专用,L3 路径不经过此闸门 |
| ⑥ **l3_admission** | ❌ **否** | **数据门槛的真实性不能由行政授权替代**——样本量 / 稳定性必须真实累积 |
| ⑦ circuit_breaker | ❌ 否 | 熔断是异常保护,单 Skill 连续进化失败 ≥ 3 次时必须刚性触发,不能因「显式触发」而绕开 |

**矩阵的硬性来源**:`JudgeResult.schema.md §2.4` 的 `failed_check` 枚举列出全部 7 项闸门 + `schema_violation` / `core_body_touched` / `archive_locked`——`force_trigger` 仅在 `judge.checklist.pain_trigger.bypass = true` 这一处生效,其他 6 项 `bypass` 必须为 `false`。

### 3. 证据:`test_l3_a1b2c3` 的实证

测试参数:

```bash
mavis team plan \
  --task cross_skill_absorb \
  --source-skill ai-video-pipeline \
  --target-skill codex-storyboard \
  --allow-force-l3-trigger          # 强制 L3
```

源技能数据未达门槛:

| 字段 | 实际值 | 阈值 | 状态 |
|---|---|---|---|
| `source.min_sample_size` | 0 | ≥ 100 | 不达标 |
| `source.stability_hours` | 0 | ≥ 72 | 不达标 |

**七重审核结果**(摘自测试报告 §3):

| # | Check | 结果 | 备注 |
|---|---|---|---|
| ① | pain_trigger | **NOT_NATURALLY_TRIGGERED** | `fail_rate=0.06 < 0.15`, `consecutive=0 < 3` —— **force_trigger 成功豁免**(无驳回) |
| ② | skill_permission | POTENTIAL_ISSUE | `tool.allowed_levels = [L1, L2]`,L3 不在 —— 标 [ADVISORY] |
| ③ | global_quota | PASS | `weekly_used=0/3`, `monthly_cross=0/2` |
| ④ | level_judgment | PASS | `analyzer.suggest_level=L3` 一致 |
| ⑤ | l1_param_delta | N/A | L3 跳过 |
| ⑥ | **l3_admission** | **FAIL** | `min_sample_size=0<100`, `stability_hours=0<72` —— **force_trigger 未豁免**,被拦截 |
| ⑦ | circuit_breaker | PASS | 单 skill 未连续失败 |

**最终判决**:`status: "rejected"`, `failed_check: "l3_admission"`

**Judge 产出的 remediation 字段**(可机读):

```
wait_skill_maturity: min_sample_size>=100, stability_hours>=72
or
provide_manual_evidence: rules.l3_admission.{sample_size_provenance, stability_observation_log}
```

**关键含义**:

- ① pain_trigger **被豁免**——任务正常推进到 ②③④⑤⑥⑦
- ⑥ l3_admission **未被豁免**——按数据门槛真实情况拦截
- 周 / 月配额**零消耗**(`rejected` 不算一次迭代,详见 `WORKFLOW.md §5.4`)——协议鼓励合理重试
- `executor` no-op,`auditor` 旁路留档——三权分立不被破坏

### 4. 与已有 ADR 的关系

| ADR | 关系 |
|---|---|
| **ADR-001 三权分立** | **强依赖**——`force_trigger` 由 orchestrator(顶层路由)发起,但**裁决权在 Judge**;orchestrator 不能通过 `force_trigger` 改判 Judge 规则 |
| **ADR-002 规则唯一源** | **强依赖**——`l3_admission` 的 4 个数字(成功率 / 相似度 / 样本量 / 稳定性时长)只在 `rules.json`,`force_trigger` 不能改阈值也不能让 Judge 跳过阈值 |
| **ADR-003 11 状态机** | **正交**——`force_trigger` 只影响「是否进入 MONITORED 状态」,不改变 `MONITORED → ANALYZED → JUDGED → ...` 的合法转换 |
| **ADR-006 异步 L3 影子灰度** | **正交**——L3 一旦放行后,异步灰度的 24h 观察 / 1% 影子流量是另一码事,不受 `force_trigger` 影响 |

## 后果

### 好处

- **L3 数据门槛保持刚性**——「关系户」式跨技能吸收(强制 L3 + 数据不达标)被协议层堵死,必须先累积运行数据或提供人工证据
- **配额管理不因强制触发而失守**——周 3 / 月 2 是稀缺资源节流,不能因 `--allow-force-l3-trigger` 而绕过
- **与三权分立一致**——orchestrator(顶层路由 / Mavis 自身)拥有「是否发起任务」权,但**没有**「是否放行 L3」权;后者由 Judge 按 `rules.json` 独立裁决
- **强制 L3 有了清晰的语义**——「**让疼痛不阻塞启动**」而非「**让数据不阻塞吸收**」,故障响应场景下使用方预期明确
- **协议鼓励合理重试**——`rejected` 零消耗周 / 月配额,留下 100% 重试空间(详见 `test-runs/l3-cross-skill-absorb/00-TEST-SUMMARY.md §5`)

### 代价 / 风险

- **「主动学习」场景耗时增加**——主动学习场景下,源 Skill 没有现成数据,需要先累积运行 ≥ 100 次调用 + 持续 ≥ 72h 不下线,才能触发 L3(典型耗时 1 周)
- **人工证据通道变得重要**——冷启动 Skill 拿不到真实数据时,只能通过 `provide_manual_evidence` 走 `rules.l3_admission.{sample_size_provenance, stability_observation_log}` 字段补充(需 judge 接受人工证据为合规)
- **存在「绕过 temptation」**——orchestrator 后续若添加 `--force-l3-bypass-all` 之类的标志位,会破坏本 ADR 边界;需在 WORKFLOW.md 中明文禁止此类扩展

### 中和措施

- **新增 `manual_evidence` 通道**(R2 方案,详见测试报告 §7)——允许在 Judge 端接受人工维护的「样本来源证明 + 稳定性观察日志」作为 `l3_admission` 的等价证据
- **静态 Markdown 资源需包装为可调用 Skill**(详见 ADR-008 衔接建议)——避免「冷启动 Skill 永远拿不到数据」的鸡生蛋问题
- **WORKFLOW.md §1.2 需补充 `force_trigger` 边界声明**——本 ADR 落地后,需在 §1.2 加一段「`--allow-force-l3-trigger` 仅豁免 ① pain_trigger,其余 6 道闸门照常校验」的硬性说明

## 关键设计决策

- **`force_trigger` 的语义锚点** —— 仅在 `judge.checklist.pain_trigger.bypass = true` 这一处生效;其他 6 项 `bypass` 必须恒为 `false`(可由 `scripts/check_force_trigger_scope.py` 静态扫描 `agent.md` + `WORKFLOW.md` 保证)
- **驳回时 `remediation` 必须可机读** —— `wait_skill_maturity:<字段>=<阈值>` 或 `provide_manual_evidence:<字段列表>`(详见 `JudgeResult.schema.md §2.4` + 测试报告 §3)
- **`rejected` 零消耗配额** —— 继承 `WORKFLOW.md §5.4` 现有约定,L3 被 `l3_admission` 拦截**不计入**周 / 月配额,协议鼓励合理重试
- **失败归因必须清晰** —— Judge 必须在 `reject_reason.failed_check` 精确指明「`l3_admission`」而非泛化的「force_trigger rejected」,便于人工 / 自动重试时识别失败原因

## 何时重评估

- 当 `manual_evidence` 通道落地后,人工证据被滥用(假证据、过期证据、范围错位证据)的频率超过 5% 时,考虑给 `l3_admission` 加机器可校验的证据签名机制
- 当业务方提出「**冷启动 Skill 必须能跳过 l3_admission**」的强诉求时,本 ADR 需要重新评估——但前提是先有 ADR-008 衔接的「静态资源包装为 Skill」机制落地
- 当 `force_trigger` 被扩展为可配置多豁免矩阵(例如 `--bypass pain,l3_admission`)的诉求出现时,**本 ADR 必须先被显式 supersede**,不允许悄悄绕过

## 替代方案(已否决)

### A. `force_trigger` 豁免全部 7 道闸门

- **思路**:`--allow-force-l3-trigger` 一键跳过 pain_trigger + skill_permission + global_quota + level_judgment + l3_admission + circuit_breaker,由 orchestrator 单独背书
- **否决理由**:把「主动」等同于「豁免」,直接破坏 L3 核心安全护栏(数据门槛);违反 ADR-001 三权分立(orchestrator 不能改 Judge 规则);违反 ADR-002 规则唯一源(`rules.json.l3_admission.*` 不能被 CLI 标志覆盖)

### B. 引入单独的 `--force-l3-admission` 标志位

- **思路**:再开一个标志,允许强制 L3 + 跳过 `l3_admission` 数据门槛,需要更高级别授权(如 `--require-human-approval`)
- **否决理由**:增加规则表面,豁免矩阵变 2×7;复杂度收益不抵;且 `l3_admission` 一旦被允许跳过,「跨技能吸收」就失去了「**源 Skill 必须成熟**」的全部意义,等于把 L3 降级为「**风险更高的 L2**」,违反 L3 等级划分的初衷

### C. `force_trigger` 豁免全部「数据门槛类」(l3_admission + circuit_breaker)

- **思路**:把闸门粗分为「**数据门槛**」与「**流程管控**」两类,豁免前者
- **否决理由**:`circuit_breaker` 不是数据门槛,是「**异常保护**」(连续失败 ≥ 3 次),豁免它会让失控的 Skill 反复触发 L3 而无人察觉,审计失真;闸门分类不应过度粗化,按 7 项逐一评估豁免性更稳

## 参考

### shared/ 契约

- `shared/WORKFLOW.md §1.2` 顶层触发(3 种方式,本 ADR 补充第 4 维边界)
- `shared/WORKFLOW.md §5.4` 配额零消耗(rejected 不计入)
- `shared/JudgeResult.schema.md §2.4` `reject_reason.failed_check` 枚举(7 道闸门 + 3 种边界情况)
- `shared/RULE-FILE-CONVENTION.md §3` `l3_admission` 字段(4 个数字:成功率 / 相似度 / 样本量 / 稳定性时长)
- `shared/RULE-FILE-CONVENTION.md §1` 规则唯一源路径(`~/.mavis/agents/skill-evolution-shared/rules.json`)

### 已有 ADR

- ADR-001 三权绝对分立(orchestrator 不能改 Judge 规则)
- ADR-002 规则唯一源(`l3_admission.*` 只能在 rules.json,不能被 CLI 覆盖)
- ADR-003 11 状态机强约束(`force_trigger` 不改变状态转换合法性)
- ADR-006 异步 L3 影子灰度(L3 放行后的异步观察与 `force_trigger` 正交)

### 测试证据

- `test-runs/l3-cross-skill-absorb/00-TEST-SUMMARY.md §3` 七重审核结果(本 ADR §3 闸门豁免矩阵的实证来源)
- `test-runs/l3-cross-skill-absorb/00-TEST-SUMMARY.md §4.3` force_trigger 的边界(原报告核心结论)
- `test-runs/l3-cross-skill-absorb/00-TEST-SUMMARY.md §5` 配额零消耗(`rejected` 不计入周 / 月配额)
- `test-runs/l3-cross-skill-absorb/00-TEST-SUMMARY.md §7` R2 方案:提供人工证据(中和措施之一)

### 衔接 ADR 建议

- **ADR-008**(规划中):**静态 Markdown 资源包装为可调用 Skill**——本 ADR 把「冷启动 Skill 拿不到数据」识别为关键代价,ADR-008 应给出「如何让静态知识源(`.md` 规则手册)在不消耗真实流量的情况下,提供可信的 `min_sample_size` + `stability_hours` 证据」的具体路径(例如:静态资源的「**调用次数**」按 `template_instantiation_count` 统计、「**稳定性**」按 `template_review_signoff_age_days` 计算),从而在保留 `l3_admission` 刚性的前提下,让冷启动 Skill 也能走 L3
- **ADR-009**(可能):**`manual_evidence` 通道正式契约**——本 ADR §中和措施 提到的 `provide_manual_evidence` 通道需要在 ADR-009 中形式化为「**人工证据 schema + 审计追溯 + 滥用检测**」三件套,确保人工证据不会成为新的规则漂移入口
