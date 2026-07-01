# 规则文件约定 — JSON 机器规则的物理位置 / 加载 / 版本

> **状态**: 草案 v1.0.0
> **生效前提**: 与 `JudgeResult.schema.md` 一同落地；5 份 `agent.md` 的硬编码数字应在下一轮 patch 中全部切换为「详见 `RULE-FILE-CONVENTION.md`」的引用模式。

---

## 1. 文件位置（单一权威源）

- **物理路径**：`~/.mavis/agents/skill-evolution-shared/rules.json`
- **类型**：JSON（必须是合法 JSON；带注释的 JSON5 / YAML 一律不接收）。
- **备份**：在 `skill-evolution-auditor` 端做 N+1 版本备份（路径：`~/.mavis/agents/skill-evolution-shared/rules.archive/<semver>.json`）。
- **不可存在多份**：禁止在 5 个 agent 各自目录下另存 `rules.json`；所有 agent 必须以本路径为唯一读取源。

> **本约定解决什么问题**：2026-06 当前 5 份 `agent.md` 中散落着至少 12 处「数字硬编码」（失败率 15% / 样本量 30 / 连续报错 3 / archive 失败率 25% / archive 持续 2h / L1 突变 ±50% / L3 灰度 24h × 1% / 锁定 1 个月 / 季度回滚 3 次 / P0 持续 5 分钟 / 周迭代配额 3 / 月跨技能配额 2），每处改阈值都得 5 份 agent.md 同步改——极易漏改、误改、漂移。本约定把这 12 处数字统一收敛到 **1 份 JSON** + **0 份 agent.md 硬编码**。

---

## 2. 加载时机

### 2.1 谁加载 / 谁不加载

| Agent                       | 是否直接读 rules.json | 读取方式                              |
|-----------------------------|----------------------|---------------------------------------|
| `skill-evolution-judge`     | ✅ 启动时 + 每次更新时 | 启动时一次拉取；通过 mtime/notify 监听变更后重载 |
| `skill-evolution-monitor`   | ❌                   | 通过 judge 间接消费（monitor 的疼痛判定也必须以本规则为准，但当前 monitor 暂时内联常量；下一轮 patch 应改为调用 judge 暴露的「规则查询」接口） |
| `skill-evolution-analyzer`  | ❌                   | 通过 judge 间接消费（analyzer 起草的 riskSuggestion 仅为建议，最终以 judge 加载的规则为准） |
| `skill-evolution-executor`  | ❌                   | 通过 judge 间接消费（`JudgeResult.verification.thresholds` 即已落地的规则视图） |
| `skill-evolution-auditor`   | ✅ 只读镜像            | 每次 judge 重载后做一次 SHA-256 校验，确保双方一致；不一致触发告警 |

> **关键不变量**：4 个非 judge agent **不得绕过 judge 直接读 `rules.json`**。这条限制是「三权分立」+「规则唯一源」的硬约束——如果允许 executor / analyzer / monitor 直接读，就回到了「每个 agent 自己解释规则」的老路，必然漂移。
>
> **现实约束**：当前 Mavis 没有「agent 间共享只读缓存」机制，因此 4 个非 judge agent 暂时仍然内联常量（这就是「4 个红点」之一）。**下一轮 patch 必须引入** judge → 4-agent 的规则下发通道（HTTP / 消息总线均可），下发前 4-agent 不得在本地持有规则副本。

### 2.2 加载时序

```
judge 启动
  │
  ▼
读 rules.json
  │
  ├─ 校验失败 ──▶ 输出 { "freeze": true, "reason": "<可机读原因>", "missingFields": [...] }
  │               │
  │               ▼
  │              结束本轮, 等 auditor / 人工修复
  │
  └─ 校验成功 ──▶ 进入「待命」状态, 监听 mtime / notify
                       │
                       ▼ (收到 analyzer 投递的 ChangePlan)
                     执行七重审核
                       │
                       ▼
                     产出 JudgeResult
```

- **校验内容**：Schema 合规、版本号与当前宪法一致、必填字段全部存在。
- **校验失败处理**：**不**降级使用默认值、**不**回退到内置硬编码——直接冻结全局全自动进化能力（按 `skill-evolution-judge` 现有规则）。

### 2.3 监听变更

- 推荐方式：`inotify` / `fsnotify` 监听 `rules.json` 的 `mtime` 变化；变更后自动重载 + 重新校验。
- 兜底方式：每个 `JudgeResult` 产出前先 `stat` 一次 `rules.json` 的 mtime，与内存中的不一致则强制重载。

---

## 3. 必备字段清单（最少骨架）

> **风格**：JSON Schema-like。所有字段必填；以下未列出的字段视为不允许出现。

```jsonc
{
  "version": "1.0.0",   // 本规则文件自身的 semver; 见 §4 版本约定

  // ===== 疼痛触发三件套 (monitor → judge ① 校验) =====
  "pain": {
    "failure_rate_threshold":        0.15,   // 周失败率 ≥ 15%
    "sample_size_threshold":           30,   // 周样本量 ≥ 30 次
    "consecutive_error_threshold":      3    // 连续同类报错 ≥ 3 次
  },

  // ===== Archive 唤醒阈值 (monitor 监测 / judge ② 校验 archive 场景) =====
  "archive_wakeup": {
    "archive_failure_rate":  0.25,  // archive 技能连续失败率 ≥ 25%
    "archive_duration_hours":   2,  // 异常持续 ≥ 2 小时
    "post_wakeup_lock_days":    30   // 唤醒后锁定进化 1 个月
  },

  // ===== 技能权限矩阵 (judge ② 校验) =====
  "skill_permission": {
    "core":    { "allowed_levels": [] },
                                // core_body 永不可触碰; 无任何 allowed_levels
    "tool":    { "allowed_levels": ["L1", "L2"] },
    "archive": { "allowed_levels": ["L1"],
                 "note": "archive 仅 L1 一次性唤醒, 且需先走 archive_wakeup 通道" }
  },

  // ===== 配额 (judge ③ 校验) =====
  "quota": {
    "weekly_iteration_quota":     3,   // 自然周内最多 3 次迭代
    "monthly_cross_skill_quota":  2    // 自然月内最多 2 次 L3 跨技能吸收
  },

  // ===== L1 参数突变阈值 (judge ⑤ 校验) =====
  "l1_param_delta_max_pct":  0.50,    // ±50%; 超阈值自动升级 L2

  // ===== L3 准入门槛 (judge ⑥ 校验) =====
  "l3_admission": {
    "source_success_rate":     0.95,  // 源技能成功率 ≥ 95%
    "similarity_threshold":    0.80,  // 向量/结构相似度 ≥ 0.80
    "min_sample_size":          100,  // 源技能样本量 ≥ 100
    "stability_hours":           72   // 源技能稳定运行 ≥ 72 小时
  },

  // ===== 熔断 (judge ⑦ 校验) =====
  "circuit_breaker_consecutive_failures": 3,  // 单技能连续进化失败 ≥ 3 次触发熔断

  // ===== 灰度配置 (executor L3 执行时读取) =====
  "l3_canary": {
    "canary_pct":          0.01,        // 1% 影子流量
    "canary_duration_hours": 24,        // 持续 24 小时
    "metrics": ["error_rate", "p95_latency_ms", "shadow_match_rate"]
  },

  // ===== 止损 (auditor 触发冻结) =====
  "stop_loss": {
    "quarterly_rollback_threshold":  3,  // 季度内 ≥ 3 次非预期回滚
    "p0_minutes_threshold":          5   // P0 事故持续 ≥ 5 分钟
  }
}
```

### 3.1 字段 → 引用方映射

| 字段路径                              | 读取方                          | 校验时机                                |
|---------------------------------------|---------------------------------|------------------------------------------|
| `pain.*`                              | monitor 计算 + judge ① 校验     | monitor 出 EvolveContext 时; judge 审 ChangePlan 时 |
| `archive_wakeup.*`                    | monitor 监测 + executor 执行    | monitor 投递 archive_wakeup_application; judge 走特殊路径 |
| `skill_permission.*`                  | judge ②                         | judge 审核时                             |
| `quota.*`                             | monitor 统计 + judge ③          | monitor 写台账; judge 校验               |
| `l1_param_delta_max_pct`              | judge ⑤                         | judge 审核时                             |
| `l3_admission.*`                      | judge ⑥                         | judge 审核时                             |
| `circuit_breaker_consecutive_failures`| judge ⑦                         | judge 审核时                             |
| `l3_canary.*`                         | executor L3 路径                | 通过 JudgeResult.verification.thresholds 间接消费 |
| `stop_loss.*`                         | auditor 触发冻结                | auditor 季度统计时                        |

---

## 4. 版本约定

### 4.1 semver 字段

`rules.json` 必须含 `"version": "<MAJOR>.<MINOR>.<PATCH>"`。

### 4.2 兼容窗口

- **MINOR 升级**（如新增可选字段）：所有 agent 至少 1 周的灰度期，期间旧字段值与新字段值可共存。
- **MAJOR 升级**（字段重命名 / 删除 / 含义变更）：**冻结全局全自动进化能力**——由 judge 检测到 major bump 升级后立即输出 `{"freeze": true, "reason": "rules_major_bump"}`；人工审计 + 修改完 agent.md 后再解冻。

### 4.3 不兼容时如何冻结全局

1. judge 启动或热加载时若发现 `version` MAJOR 提升：
   - 输出 `{ "freeze": true, "reason": "rules_major_bump", "from": "<old>", "to": "<new>" }`
   - 拒绝任何 `ChangePlan` 审核请求（仅输出 frozen 状态，不产出 JudgeResult）
2. 4 个非 judge agent 通过「judge 拒绝产出 JudgeResult」的现象自动感知冻结；不得自行解除。
3. 人工修复流程：
   - 同步升级 5 份 `agent.md` 中所有引用本规则字段的代码路径
   - 同步升级 `JudgeResult.schema.md`（如 schema 字段语义受影响）
   - auditor 写入升级报告，签字后解冻

---

## 5. 「agent body 内数字」处理原则

### 5.1 硬规则

> **5 份 `agent.md` 中不得硬编码以下任何数字：**
>
> - 疼痛触发三件套的 3 个数字（15% / 30 / 3）
> - Archive 唤醒的 2 个数字（25% / 2h）
> - 技能权限矩阵中的等级列表
> - 配额的 2 个数字（3 / 2）
> - L1 参数突变阈值（50%）
> - L3 准入门槛的 4 个数字（95% / 0.80 / 100 / 72h）
> - 熔断的 1 个数字（3）
> - 灰度配置的 3 个数字（1% / 24h / 3 metrics）
> - 止损的 2 个数字（3 / 5min）

### 5.2 三种合法引用方式

1. **首选 — 显式指向本文档**：

   ```markdown
   周失败率阈值详见 `RULE-FILE-CONVENTION.md` § 3 pain.failure_rate_threshold
   ```

2. **次选 — 显式指向 rules.json 路径**：

   ```markdown
   读取 `~/.mavis/agents/skill-evolution-shared/rules.json` 的 `pain.failure_rate_threshold` 字段
   ```

3. **保留示例值（仅限文档）**：

   ```markdown
   周失败率 ≥ 15% <!-- 示例值, 以 rules.json 为准 -->
   ```

   - **约束**：示例值必须用 `<!-- 示例值, 以 rules.json 为准 -->` HTML 注释标注。
   - **约束**：示例值必须与当前 `rules.json` 实际值一致；rules.json 升级时同步更新。
   - **禁止**：把示例值放在代码块 / 任务清单 / 决策表里——那等于绕过了引用约束。

### 5.3 不允许的写法

- ❌ `agent.md` 段落里直接写「周失败率 15%」而不带任何引用标记。
- ❌ `agent.md` 中维护「参数漂移检测清单」之类的二级表格。
- ❌ 在 prompt 中以「建议阈值 X%」的方式「软引导」agent 改阈值——这就是「临时放宽」的入口，必须从源头堵死。

### 5.4 校验脚本

下一轮 patch 阶段，建议在 `~/.mavis/agents/skill-evolution-shared/scripts/check-no-hardcoded-thresholds.cjs` 落一个简单扫描器：

- 扫 5 份 `agent.md` 中出现的「数字 + % / 倍 / 次 / 小时 / 分钟」组合
- 与 `rules.json` 字段值做 diff
- 不一致时输出违例清单 + 阻断 patch 合并

---

## 6. 与本文档配套使用的元数据

- `JudgeResult.schema.md` — judge → executor 契约
- `WORKFLOW.md` — 5 Agent 编排流（含 orchestrator 扩展位）
- `rules.json` — 本文档约定的物理文件
- `CHANGELOG.md` — 字段变更流水（本目录待建）
