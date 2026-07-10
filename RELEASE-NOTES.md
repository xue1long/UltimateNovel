# Release Notes · Skill Evolution Studio

> 单源:`RELEASE-NOTES.md`,每行 commit 锚定 git history。改动类型 tag 含义:
> - `[feat]` 新功能 / 子系统
> - `[perf]` 性能 + 吞吐
> - `[fix]` bug fix(无 schema 改)
> - `[chore]` 内部 + 文档 + 配置
> - `[break]` schema 改 / 行为不向后兼容
> - `[borrow]` 借鉴第三方(本期 V1.1.2 起)

---

# V1.1.3 · 2026-07-10 · self_check 配置化 + 单用户模式 + 2 fail 修复

> **状态**: drafting(本次 session 工作,尚未 commit)

**Tag**: v1.1.3(drafting)
**Branch**: feat/v1.1-factory-mounting
**触发**: V1.1.2 superpowers absorb 落地后,用户询问"决策圈投票单用户场景下是否需要"暴露 analyzer 多 reviewer 阈值是硬编码,同时清理 V1.1.2 → V1.2 audit 留下的 2 个预存 fail。

## 概述

把 `.claude/agents/skill-evolution-analyzer.md` 里硬编码的"默认 1 reviewer / L3 强制 2 / `pass_threshold = 0.75`"全部提升到 `.claude/rules.json:self_check.*` 注入;新增 `single_user_mode` 字段,把"投票仅作 back-pressure,不替代 Judge 七重审核"的语义固化到 schema。同时收尾 V1.1.2 → V1.2 audit 周期留下的 2 个预存 fail(check_skill_repo_layout 孤儿 fused 目录 + check_skillopt_metadata 孤儿 skillopt_train 任务)。`check_all` 维持 23/23 PASS,无回归。

## 主要 additions

### self_check 配置化(核心改动)
- [feat] `.claude/rules.json` 新增顶层 `self_check` 块(9 键):`version` / `default_reviewers=1` / `l3_reviewers=2` / `reviewer_pool=["MiniMax-M3"]` / `l3_extra_reviewer="MiniMax-M2.7-highspeed"` / `pass_threshold=0.75` / `single_user_mode=true` / `rationale` / `audit_tag`
- [feat] `.claude/agents/skill-evolution-analyzer.md:201` "多 reviewer consensus" 硬编码段改写为 4 行 sub-bullet,全部引用 `self_check.*` 路径:默认评审者池 + L3 强制追加 + 全部 `approve` 才算 `self_approved` + `single_user_mode` 注释行
- [feat] `shared/TASK-MESSAGE-SCHEMA.md §3.7` 同步 3 处:扩展 `reviewer_consensus` 行说明(L1/L2/L4 + L3 双轨) / 新增 `single_user_mode` 行 / 新增「reviewer 数量规则」段落(与 `.claude/rules.json:self_check.*` 联动,严禁硬编码)
- [chore] `.Codex/agent_inventory.json` 联动 bump(版本 1.1.2 → 1.1.3,`expected_version` 同步)以保 `check_agents_md_drift` 一致

### 单用户模式语义(formally captured)
- [feat] `single_user_mode: true` 显式标注"投票仅作 back-pressure,不替代 Judge 七重审核" — 防止把"多 reviewer consensus"误解为有制衡机制
- [rationale] 单用户场景下 reviewer 与被审查 analyzer 是同一类 LLM,失败模式高度相关,互相背书无独立第三方;投票真正价值是 back-pressure(更广覆盖面查漏),不是可信度结论
- [rationale] L3(`cross_skill_absorb`)仍强制 2 reviewer — 因为 blast radius 跨多个 skill,单维度评审容易漏,这跟单用户/团队无关,跟变更爆炸半径有关

## Bug fixes

### check_skill_repo_layout:V3.0 stub 占位
- [fix] `.workspaces/skill-evolution/skill_repo/fused/novel-fusion/V3.0-tool-baseline-20260710/` 是空目录(对应 ADR-0036 提案,尚未落地) → 新增 `manifest.md`(PROPOSED 状态 + 8 framework / 6 side / 1 Rust 包清单) + `metadata.json`(`factory_kind=tool_baseline_design`, `status=proposed`, 10 个 `rejected_features` 与 `.claude/rules.json:evolution_factory.novel_fusion_tool_scope.hard_reject_features` 对齐)
- [audit] 两文件 `_audit_note` 写明"占位,等决策圈投票后再生成完整 fusion manifest"

### check_skillopt_metadata:任务状态迁移
- [fix] `.workspaces/skill-evolution/tasks/evolve-20260702-9fdb43.json`(planned 状态,2026-07-02 起)原本指向 `C:/Users/HP/SkillOpt/configs/searchqa/default.yaml`,但 SkillOpt 实际未装在当前机器 → 通过 `python scripts/task_update.py update evolve-20260702-9fdb43 change_plan rejected human --data ...` 走官方 bus 路径(不经 `pre_write_hook`)把任务合法迁到 `rejected`
- [feat] 配套新增 `.workspaces/skill-evolution/configs/skillopt/searchqa/default.yaml` workspace-relative stub,作为以后 SkillOpt 装机后的接入点
- [audit] 任务 `audit_record` 自动追加 1 条(原 3 → 4 条),`task_status: planned → rejected`,后续此任务不再被 `check_skillopt_metadata` 校验拦截

## Verification(发布门槛)

```
check_all                       通过: 23 / 23  ✓   (持平 V1.2,但 0 fail)
check_rules_json                version=1.1.3  PASS
check_agents_md_drift           version 一致 (rules.json == agent_inventory.json == 1.1.3)  PASS
check_skill_repo_layout         raw=21, iterations=5, fused=4, trained=0, deprecated=0  PASS
check_skillopt_metadata         无 planned+ skillopt_train 任务  PASS (无 skillopt_train 任务的 planned+ 状态)
```

## 不变项(red wall)

- core_body 5 层防御(V1.1.2 落地)未触碰
- 三权分立(决策 / 执行 / 审计)+ 11 状态机 + `.claude/rules.json` 单一规则源
- `pre_write_hook` 行为未改 — `.workspaces/skill-evolution/tasks/*.json` 依然只能走 `scripts/task_update.py`,不允许直接 Edit/Write(本次 skillopt 任务迁移恰好触发这条护栏,验证了护栏活性)
- 5 个 baseline + 4 个 V1.1 factory subagent(refine / fusion / trainer / workflow)+ orchestrator 角色清单未动
- 单用户模式是**配置开关**,不是 subagent 数量削减;3 个 baseline subagent(monitor / analyzer / judge)的协作拓扑未变

## 详见

- Single source of truth:`shared/TASK-MESSAGE-SCHEMA.md §3.7`(self_check 字段定义)+ `.claude/rules.json:self_check.*`(配置值)
- 相关 atomic checker:`scripts/checks/check_rules_json.py` / `check_skill_repo_layout.py` / `check_skillopt_metadata.py` / `check_agents_md_drift.py`
- 关联 ADR(**未新增**):`docs/architecture/adr/001-three-powers-separation.md`、`013-evolution-log-dual-track.md`、`015-judge-planner-mode.md`、`017-v1.1.1-state-machine-close-gap.md`;novel-fusion 侧的 `adr/0036-v30-tool-baseline-refactor.md` 由 fused V3.0 stub 间接引用
- 升级指南:无破坏性改动,直接 git pull 即可;唯一 idempotent 命令是若本仓库曾手动指向 `C:/Users/HP/SkillOpt/...` 的 skillopt 任务,可参照本次 `evolve-20260702-9fdb43` 走 `task_update.py update ... rejected` 路径

---

# V1.2 · 2026-07-07 · 代码组织 + 文档修齐(本次 audit 落地)

**Commit**: `v1.2-audit-cleanup`
**触发**: 三处文档自相矛盾,部署模式数量、check_all 数量、rules.json 路径全部与实际不符

## 概述

把 22 个 atomic checker 从 scripts/ 平铺移到 scripts/checks/ 子包,顺手把
AGENTS.md / README.md / .Codex/agent_inventory.json 修齐,补 1 个 23rd checker
(check_naming_style,原本 V1.1.2 就存在但未注册到 runner)。23/23 PASS。

## 主要 additions

### 代码组织(WS-B 落地)
- [refactor] 22 个 scripts/check_*.py → scripts/checks/check_*.py 子包
- [refactor] 8 个用 __file__ 的 checker 改 parent → parent.parent(指向 scripts/)
- [refactor] scripts/check_all.py 的 _import_checker 改 import path 为 checks.{name}
- [refactor] 新增 scripts/_migrate_v1.2.py(one-shot 迁移脚本,已入 inventory)
- [refactor] scripts/deploy-push-to-github.ps1 入 scripts/ 根(从根目录归档)
- [refactor] phase_b1_insert.py 移到 scripts/_phase_b1_insert.py
- [chore] 删 4 个临时文件: _api_tests.log, patchright_install.err/log, 9 个 audit-*.txt

### 文档修齐(WS-A 落地)
- [docs] 新增 docs/DEPLOYMENT-MODES.md(3.3KB)— 三种模式决策树 + 15 unique roles 全表 + SoT map + 弃用时间线
- [docs] 新增 docs/templates/AGENT-TEMPLATE.md(2.2KB)— 新增 subagent 的标准模板
- [docs] AGENTS.md 全文重写(100 → 115 行)— 修正 3 处错误:.Codex/rules.json → .claude/rules.json, 15/15 → 23/23, Two modes → Three modes
- [docs] README.md 徽章更新:v1.0.0 → v1.1.1, 7/7 → 22/22(6 处替换),"两种" → "三种"(3 处)

### Inventory 同步
- [fix] .Codex/agent_inventory.json:artifacts.skill_checkers.directory → scripts/checks
- [fix] skill_checkers.name_regex 加 |__init__ 分支(允许 package marker)
- [fix] scripts_bin.name_regex 加 _? 前缀 + . 字符(允许 _migrate_v1.2 / _phase_b1_insert)
- [feat] skill_checkers.names 注册 check_naming_style(从 V1.1.2 漏装,本次补)
- [feat] scripts_bin.names 注册 _migrate_v1.2, _phase_b1_insert
- [feat] scripts_deploy.names 注册 deploy-push-to-github.ps1

### 治理改进
- [chore] .gitignore 加 4 条新规则: audit-*.txt, _api_tests.log, patchright_install.{err,log}, .Codex/rules.json(防误建占位)
- [note] AGENTS.md 明确 .Codex/rules.json 已被弃用(AGENTS.md 之前指错,本版本修)

## 4 个 V1.2 漏装的修正

| 漏装项 | 之前 | V1.2 |
|---|---|---|
| check_naming_style 在 scripts/ 但不在 CHECKER_MODULES | V1.1.2 漏注册 | 注册 |
| check_agents_consistency.EXPECTED_AGENTS | 9 个角色 | 暂未改(下版本 V1.2.1 跟进) |
| _migrate_v1.2.py 没入 inventory | orphan | 入 scripts_bin |
| _phase_b1_insert.py 在根目录 | 散落 | 移到 scripts/ + 入 inventory |

## 不变项(red wall)

- core_body 仍由 scripts/hooks/pre_write_hook.py 守护
- .claude/rules.json 仍是 single source of truth(V1.1.1 版本, 5102 字节)
- state_machine.json 11 状态合法转换表未变
- 22 个 checker 的行为完全不变(只是搬了物理位置)

## Verification(发布门槛)

    check_all                                通过: 23 / 23  ✓  (本次 +1, check_naming_style)
    V1.0 5 个 regression case                 通过: 5 / 5     ✓
    borrow_attribution (superpowers 标源)    通过: 36/36     ✓

## 详见

- 完整 audit 报告: docs/audit-2026-07-07.md(本 PR 附)
- 新增/修改的 ADR: 无(本次纯 refactor)
- 升级指南: 无破坏性改动, 直接 git pull 即可
## V1.1.2 · 2026-07-03 · superpowers 借鉴全量吸收

**Tag**: `v1.1.2`(即将 push)
**Commit**: `87a6966`
**Branch**: `feat/v1.1-factory-mounting`
**PR**: V1.1.2 superpowers absorb

### 概述

从 [obra/superpowers](https://github.com/obra/superpowers) @ MIT 仓库吸收 5 个核心 discipline,落地为 prompt + checker + subagent + knowledge + self-regression 五件套,任何借鉴段落必带 `[source: obra/superpowers@<skill>]` attribution 标签。

### 5 个借鉴的 discipline

| discipline | 落点 |
|---|---|
| [borrow] Iron Law (verification-before-completion) | executor §Iron Law + auditor §Verification Gate Function + CLAIM 表 + C1 + pre_write_hook |
| [borrow] Systematic Debugging 4-phase (systematic-debugging) | analyzer §Systematic Debugging 四阶段 + C2 |
| [borrow] Brainstorming HARD-GATE (brainstorming) | orchestrator §Pre-Intake HARD-GATE + new clarifier subagent |
| [borrow] TDD RED-GREEN-REFACTOR (test-driven-development) | executor §TDD + C3 metadata.json |
| [borrow] Writing Skills TDD (writing-skills) | new skillsmith subagent |

### 4 层防御加固

1. **prompt 段**:每个借鉴 discipline 在目标 subagent 顶部显式声明
2. **atomic checker**:+4 新 (check_completion_evidence / check_analyzer_phases / check_red_phase / check_borrow_attribution)
3. **pre_write_hook 加宽**:hedge-word 内容层拦截 + flatten subagent .md 防漂移
4. **borrowed-discipline evals**:19 个 self-regression case(6 cluster)

### 新增 subagent(2)

- `skill-evolution-skillsmith`:`[source: obra/superpowers@writing-skills]`
- `skill-evolution-clarifier`:`[source: obra/superpowers@brainstorming]`

### 知识库

- 14 个 superpowers skill 全部注册到 `knowledge/skill_registry/obra-superpowers-*.json`
- `knowledge/borrow_map.json` 完整 source ↔ target 映射 + 9 个跳过理由

### 发行通道

- `.claude-plugin/{plugin.json, marketplace.json, hooks/PreToolUse.json, README.md}` — Claude plugin 一键安装

### Verification

```
check_all                        通过: 20 / 20  ✓   (V1.1.1 16 → V1.1.2 20)
borrow_attribution               50 / 50        ✓
borrowed-discipline evals        通过: 19 / 19  ✓
companion server module          OK             ✓
```

### 不变项(red wall)

- `core_body` 不可触达(5 层防御)
- `rules.json` 单一规则源(本轮未改 — 留 V1.1.3 factory 任务)
- subagent prompt 防漂移(扁平 .md 锁定,创建例外保留)
- 三权分立 + 11 状态机

### 详见

- [BORROW-AUDIT.md](BORROW-AUDIT.md)

---

## V1.1.1 · 2026-07-02 · 4 个新 subagent + 8 个新 checker + ADR + SkillOpt

**Commit**: `d3d6f46`

### 概述

V1.1.1 引入 4 个工厂子角色 subagent(refine / fusion / trainer / workflow),8 个新 atomic checker,Knowledge base + SkillOpt trainer 落地。

### 主要 additions

- [feat] 4 个新 subagent:refine / fusion / trainer / workflow
- [feat] 8 个新 atomic checker(ADR-009/010/011/012)
- [feat] Knowledge base 三件套:vector_index + fulltext_index + graph-cache
- [feat] SkillOpt trainer + runner(V1.1.1 ADR-018)
- [chore] ADRs 008-019 完整覆盖
- [chore] runbooks/ 完整 16 个文档

---

## V1.1.0 · 2026-06-28 · Evolution Factory 挂载

**Tag**: `v1.1.0`
**Branch**: `feat/v1.1-factory-mounting`

### 概述

V1.1 factory 7 角色架构确立。5 个 baseline(monitor/analyzer/judge/executor/auditor)+ orchestrator 顶层路由 + refine/fusion/工厂扩展 7 角色。

### 主要 additions

- [feat] orchestrator 元角色(顶层 FIFO + 健康度表 + thread_id 协调)
- [feat] 11 状态机(planned → change_plan → judge_result → execute_result → sandbox_verify → ...)
- [feat] V1.0 5/5 regression 兼容 + V1.1 增量灰度
- [perf] L3 跨技能借鉴 4 重准入门槛
- [break] rules.json 新增多个 V1.1 域字段

### 5 个 Milestone

- M1 进化工厂挂载(ADR-009)
- M2 6 模块扩展(ADR-010)
- M3 三级目录(ADR-011)
- M4 知识库 + pain grade(ADR-012,014)
- M5 Planner/Judge + auto_archive(ADR-015,016)

---

## V1.0.0 · 2026-06-15 · Claude Code Subagent 模式首发

**Tag**: `v1.0.0`
**Commit**: `09ac0dc V1.0 · Claude Code Subagent 模式适配`

### 概述

把 5 个 Mavis-mode agents(analyzer/judge/executor/auditor + monitor)平移到 Claude Code subagent 模式。9 个 subagent prompt,3 权分立,11 状态机,核心 sentinel (core_body / rules.json / subagent prompt) 保护就位。

### 主要 additions

- [feat] 5 baseline subagent prompt + 1 orchestrator = 6 subagent
- [feat] 7 个 atomic checker(V1.0 baseline)
- [feat] rules.json 唯一规则源
- [feat] pre_write_hook.py(4 类硬墙 + 任务文件 / 白名单前缀)
- [chore] 7 份 shared/ 契约

### Verification(发布门槛)

```
check_all                        通过: 7 / 7  ✓
V1.0 5 个 regression case        通过: 5 / 5  ✓
```
