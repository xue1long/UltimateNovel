# Claude Code Subagent 模式适配设计文档

> **版本**：v1.0.0
> **生效时间**：2026-07-01（与 V5.1 studio 同步）
> **作者**：Skill Evolution Studio 改造组
> **配套 plan**：`~/.claude/plans/distributed-juggling-llama.md`

## 1. 背景与目标

`skill-evolution-studio` 原架构基于 **Mavis 多 Agent 编排平台**（命令：`mavis agent new` / `mavis cron self` / 全局目录 `~/.mavis/agents/`）。本设计把整套系统搬到 **Claude Code subagent 模式**，目标：

1. **保留所有宪法级约束**：11 状态机、6 模块、Permission Matrix、rules.json 唯一源、三权分立、L1/L2/L3/L4 风控分级、core_body 绝对禁区
2. **复用现有资产**：7 份 shared 契约 + 8 个 checker 几乎零改动
3. **降级兼容**：Mavis 旧版本 agent.md 作为归档快照保留，可双平台追溯

## 2. 架构映射

| Mavis 概念 | Claude Code 对应 | 落地位置 |
|---|---|---|
| Mavis daemon 持续进程 | Claude Code subagent + CronCreate 事件 | `.claude/agents/*.md` |
| 5 个 agent (`mavis agent new`) | 5 个 subagent (`name: skill-evolution-*`) | `.claude/agents/skill-evolution-{monitor,analyzer,judge,executor,auditor}.md` |
| 顶层调度 (`mavis cron self`) | 第 6 个 orchestrator subagent | `.claude/agents/skill-evolution-orchestrator.md` |
| `~/.mavis/agents/skill-evolution-shared/rules.json` | 项目内 `.claude/rules.json` | `.claude/rules.json` |
| `shared/message_bus.py` 中心化总线 | `scripts/task_*.py` + `bus.py` + `pre_write_hook.py` | `scripts/` |
| 11 状态机强校验 | `scripts/state_machine.py` CLI + `assert_valid_transition` | `scripts/state_machine.py` |
| 6 模块所有权 | `scripts/task_update.py` `MODULE_OWNER` 字典 | `scripts/task_update.py` |
| `mavis agent info` 检查 prompt | `python scripts/check_agents_consistency.py --root .` | `scripts/check_agents_consistency.py` |
| Pre-tool hook (Mavis 缺失) | Claude Code `PreToolUse` 钩子 | `.claude/settings.json` + `scripts/pre_write_hook.py` |

## 3. 目录结构

```
skill-evolution-studio/
├── .claude/                                   [新] Claude Code 入口
│   ├── agents/                                [新] 6 个 subagent 定义
│   │   ├── skill-evolution-monitor.md         [新+迁] 195 行
│   │   ├── skill-evolution-analyzer.md        [新+迁] 240 行
│   │   ├── skill-evolution-judge.md           [新+迁] 291 行
│   │   ├── skill-evolution-executor.md        [新+迁] 211 行
│   │   ├── skill-evolution-auditor.md         [新+迁] 270 行
│   │   └── skill-evolution-orchestrator.md    [新]   163 行
│   ├── rules.json                             [迁] 从 ~/.mavis/.../rules.json 复制
│   ├── settings.json                          [新] Pre-tool hook + 权限白名单
│   └── state_machine.json                     [新] 11 状态合法转换表（独立 JSON 持久化）
│
├── .workspaces/                               [新] 模拟消息总线（gitignore）
│   └── skill-evolution/
│       ├── tasks/{evolve-*.json, archive/}
│       ├── drafts/<skill-id>/<task-id>.patch
│       ├── knowledge/{audit.log, cases/, graph-cache/}
│       └── proactivity/{cost.jsonl, session-state.md, log.md}
│
├── scripts/                                   [改+新] 复用 + 新增 CLI
│   ├── state_machine.py                       [新] 102 行
│   ├── task_create.py                         [新] 137 行
│   ├── task_update.py                         [新] 189 行（核心）
│   ├── task_archive.py                        [新] 74 行
│   ├── task_freeze.py                         [新] 141 行
│   ├── bus.py                                 [新] 208 行
│   ├── pre_write_hook.py                      [新] 94 行（5 重保护）
│   ├── deploy-claude-code.sh                  [新] POSIX 部署
│   ├── deploy-claude-code.ps1                 [新] Windows 部署
│   └── (复用) check_*.py + check_all.py       [改默认路径]
│
├── shared/                                    [保] 7 份契约 + message_bus.py 原位不动
├── agents/                                    [保] Mavis 旧版本作为归档快照
└── docs/CLAUDE-CODE-ADAPTATION.md             [本文件]
```

## 4. 6 个 Subagent 职责分工

| Role | tools | model | 核心权限 | 文件路径 |
|---|---|---|---|---|
| `monitor` | Read, Glob, Grep, Bash, Write | sonnet | 写 `.workspaces/.../tasks/` + `proactivity/` | `.claude/agents/skill-evolution-monitor.md` |
| `analyzer` | Read, Glob, Grep, Bash, Write | sonnet | 写 `drafts/` + 任务文件 change_plan | `.claude/agents/skill-evolution-analyzer.md` |
| `judge` | Read, Glob, Grep, Bash | **opus** | **不写文件**；唯一直接读 `.claude/rules.json` | `.claude/agents/skill-evolution-judge.md` |
| `executor` | Read, Glob, Grep, Bash, Write, **Edit** | sonnet | **唯一**可 Edit Skill 正式文件；core_body 零弹性禁区 | `.claude/agents/skill-evolution-executor.md` |
| `auditor` | Read, Glob, Grep, Bash, Write | sonnet | 写 `knowledge/` + 任务文件 audit_record | `.claude/agents/skill-evolution-auditor.md` |
| `orchestrator` | Read, Glob, Grep, Bash, Write | sonnet | 接受 CronCreate 代替 `mavis cron self`；不判定风险 | `.claude/agents/skill-evolution-orchestrator.md` |

## 5. 消息总线替代方案（关键设计）

### 5.1 11 状态机（`scripts/state_machine.py`）

`state_machine.py` 把 `shared/message_bus.py:33-44` 的 `allowed_status_flow` 字典抽出，独立成 CLI：

```python
ALLOWED_FLOW = {
    "pending":         {"analyzing", "rejected"},
    "analyzing":       {"planned", "rejected"},
    "planned":         {"judging", "rejected"},
    "judging":         {"executing", "pending_approve", "rejected"},
    "executing":       {"observing", "finished", "rollback"},
    "observing":       {"finished", "rollback"},
    "pending_approve": {"executing", "rejected"},
    "finished":        {"archived"},
    "rejected":        {"archived"},
    "rollback":        {"archived"},
    "archived":        set(),
}
```

**校验时机**：每次 `task_update.py` 调用前自动跑 `assert_valid_transition()`。

### 5.2 6 模块所有权（`scripts/task_update.py`）

```python
MODULE_OWNER = {
    "context":        "monitor_agent",  # monitor 唯一写
    "change_plan":    "analyze_agent",  # analyzer 唯一写
    "judge_result":   "judge_agent",    # judge 唯一写
    "execute_result": "execute_agent",  # executor 唯一写
}
```

任何 operator 写非自己负责的 stage → 抛 `PermissionError`（exit 2）。

### 5.3 增量合并（防覆盖）

```python
task[stage].update(stage_data)  # dict.update() 增量
# 永远不调用 dict.clear() / dict.replace() 之类的覆盖式
```

### 5.4 audit_record 强制追加

每次 `update_task_stage` 内部自动追加：

```python
task["audit_record"].append({
    "stage": stage,
    "time": datetime.now().isoformat(),
    "status": new_status,
    "operator": operator,
    "note": note,
})
```

**不可绕过**：agent 不得直接 Write 任务文件（pre_write_hook 硬拦截）。

## 6. Pre-tool hook（5 重保护）

`.claude/settings.json` 配置：

```json
{
  "hooks": {
    "PreToolUse": [{
      "matcher": "Write|Edit",
      "hooks": [{
        "type": "command",
        "command": "cd \"c:/Users/HP/OneDrive/240 - 项目/skill-evolution-studio\" && python scripts/pre_write_hook.py",
        "timeout": 5000
      }]
    }]
  }
}
```

`pre_write_hook.py` 硬拦截：

| # | 规则 | 命中 → 阻断 |
|---|---|---|
| 1 | `core_body` 路径 | WORKFLOW.md §6.2 绝对禁区 + JudgeResult.schema §3 |
| 2 | `.claude/rules.json` | RULE-FILE-CONVENTION §1 铁律：唯一规则源 |
| 3 | `.claude/agents/*.md` | subagent 定义不可运行时修改（防 prompt 漂移） |
| 4 | `.workspaces/.../tasks/evolve-*.json` 直写 | 必须走 `task_update.py` 增量合并 |
| 5 | (运行时) 已存在的 agents/*.md 二次修改 | 防止多次部署产生漂移 |

## 7. 与原 Mavis 架构的兼容性

### 7.1 完全保留的资产

- ✅ `shared/` 7 份契约 — 宪法层，不动
- ✅ `shared/message_bus.py` 269 行 — 作为参考实现保留，**不删**
- ✅ `agents/skill-evolution-*/agent.md` 5 份 Mavis 原版 — 归档快照保留
- ✅ `scripts/check_*.py` 7 个 checker — body 逻辑零改动
- ✅ `scripts/__fixtures__/*.json` — 全部原样保留
- ✅ `docs/architecture/adr/*.md` 8 份 ADR — 决策记录保留
- ✅ `docs/runbooks/*.md` 4 份 runbook — 故障剧本保留

### 7.2 已知差异与对齐计划

| 维度 | Mavis 现状 | Claude Code 现状 | 对齐计划 |
|---|---|---|---|
| **rules.json 字段命名** | V4.0（`skill_level` / `l1_param.delta_max_pct` 等） | **保留 V4.0**（未做 V4.1 rename） | 待用户授权后做字段名迁移（见 `RULE-FILE-CONVENTION.md` V4.1） |
| **`monthly_cross_skill_quota` 值** | 5 | 5（V4.1 修正应为 2） | 待用户授权后改 |
| **Graphify `graph_path`** | `~/.mavis/agents/skill-evolution-shared/proactivity/graph/graph.json` | 复制后保留原路径 | Claude Code 模式下未实际使用 graph（包成 Skill） |

> **设计原则**：任何"实质性规则值变化"必须由用户显式授权，不在改造过程中擅自修改。结构性 rename 也只在用户确认后做。

## 8. 不可 100% 复刻的 Mavis 能力（已知降级）

| Mavis 能力 | Claude Code 复刻度 | 降级方案 |
|---|---|---|
| 进程级隔离 | ❌ 0% | frontmatter `tools` + pre_write_hook + 任务文件 append-only |
| 中心化总线强类型 | ⚠️ 30% | CLI 内部校验 + 7 份 checker 兜底 |
| Proactivity Heartbeat | ❌ 0% | orchestrator 接受 CronCreate 模拟心跳 |
| `mavis cron self` | ❌ 0% | CronCreate + orchestrator 派发 |
| 全局配额统计（内存态） | ⚠️ 70% | `bus.py get-weekly-evolve-count` 每次扫文件，慢但准 |
| Audit 实时同步推送 | ⚠️ 50% | auditor 每次 Read 后写 `knowledge/audit.log`（异步） |
| **11 状态机** | ✅ 100% | `state_machine.py ALLOWED_FLOW` 强制 |
| **6 模块所有权** | ✅ 100% | `task_update.py MODULE_OWNER` 字典 |
| **rules.json 唯一源** | ✅ 100% | pre_write_hook 阻断 + 物理唯一路径 |
| **三权分立** | ⚠️ 70% | frontmatter + prompt 强约束；executor "拒收"而非被强阻塞 |
| **7 份 checker** | ✅ 100% | 几乎原样复用，只改默认路径 |
| **core_body 绝对禁区** | ✅ 100% | pre_write_hook 硬拦截 |

## 9. 部署与验证

### 9.1 部署命令

```bash
# POSIX
bash scripts/deploy-claude-code.sh

# Windows
powershell -ExecutionPolicy Bypass -File scripts\deploy-claude-code.ps1
```

### 9.2 自检

```bash
# 7 个 checker 串跑（必须全 PASS）
python scripts/check_all.py --root .

# 状态机 dump
python scripts/state_machine.py --dump

# 端到端 5 条主链冒烟
python test-runs/claude-code-adaptation/run_e2e.py
```

### 9.3 关键里程碑

- **M1**：6 个 subagent 可被 Claude Code 识别；rules.json + state_machine.json + settings.json 全部就位
- **M2**：4 个 task_*.py + bus.py CLI 全部 PASS；7 个 checker 全部 PASS
- **M3**：L1 / L3 / 驳回 / 回滚 / 冻结 5 条主链全部跑通
- **M4**：文档 + 部署脚本就绪

## 10. 风险清单（与 plan §9 对齐）

| # | 风险 | 降级方案 | 状态 |
|---|---|---|---|
| 1 | subagent 共享 working dir | pre_write_hook 强路径白名单 | ✅ 已落地 |
| 2 | 中心化强类型缺失 | CLI 增量合并 + 7 份 checker | ✅ 已落地 |
| 3 | Proactivity Heartbeat 缺失 | orchestrator CronCreate 模拟 | ✅ 已落地 |
| 4 | Graphify 进程内调用受限 | 包成 Skill 工具（待办） | 📋 后续迭代 |
| 5 | subagent 上下文不共享 | 每次 Task 派发传任务文件路径 | ✅ 已落地 |
| 6 | rules.json 一致性漂移 | auditor SHA-256 比对（待办） | 📋 后续迭代 |
| 7 | permission matrix 软约束 | prompt 强提示 + checker 兜底 | ⚠️ 已接受降级 |
| 8 | archive 唤醒 5 步中途崩溃 | audit_record 重建进度 | ✅ 已设计 |
| 9 | L3 24h 期间 session 过期 | orchestrator CronCreate 24h 后重新派发 | ✅ 已设计 |
| 11 | pre_write_hook 被绕过 | frontmatter `tools` + 任务交付协议 | ⚠️ 多重防线 |
| 13 | frozen 状态无强制落地 | `task_create.py` 启动调 `task_freeze.py --check` | ✅ 已设计 |

## 11. 与 V5.x 系列升级的协同

- **V5.0 ADR 001-006**：本改造未修改任何 ADR；8 份决策记录原位保留
- **V5.0 runbook 1-3**：原 runbook 适用于 Claude Code 模式（熔断 / L4 人工终审 / 季度止损）
- **V5.1 ADR 007-008**：本改造新增的 orchestrator + 第 6 个 agent 与 ADR 008（force_trigger 边界）兼容

## 12. 后续迭代计划

| 迭代 | 内容 | 估算 |
|---|---|---|
| V1.1 | rules.json V4.1 rename（用户授权后） | 0.5h |
| V1.2 | Graphify 包成 Claude Code Skill | 2h |
| V1.3 | auditor 自动 SHA-256 校验 + freeze_on_drift | 1h |
| V1.4 | thread_id UI 化（让用户可视化跨 task 业务线索） | 3h |
| V1.5 | 季度 ROI dashboard（基于 `.workspaces/.../knowledge/audit.log`） | 4h |

---

> 本文档与 `shared/MESSAGE-BUS.md` / `JudgeResult.schema.md` / `RULE-FILE-CONVENTION.md` 配套使用。任何对本文档的修改需同步升级到对应契约层。