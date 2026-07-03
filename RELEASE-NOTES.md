# Release Notes · Skill Evolution Studio

> 单源:`RELEASE-NOTES.md`,每行 commit 锚定 git history。改动类型 tag 含义:
> - `[feat]` 新功能 / 子系统
> - `[perf]` 性能 + 吞吐
> - `[fix]` bug fix(无 schema 改)
> - `[chore]` 内部 + 文档 + 配置
> - `[break]` schema 改 / 行为不向后兼容
> - `[borrow]` 借鉴第三方(本期 V1.1.2 起)

---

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
