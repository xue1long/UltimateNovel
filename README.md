[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Version: v1.0.0](https://img.shields.io/badge/version-v1.0.0-blue.svg)](https://github.com/xue1long/skill-evolution-studio/releases/tag/v1.0.0)
[![Branch: feat/claude-code-adaptation](https://img.shields.io/badge/branch-feat%2Fclaude--code--adaptation-orange.svg)](https://github.com/xue1long/skill-evolution-studio/tree/feat/claude-code-adaptation)
[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org)
[![Status: 7/7 PASS](https://img.shields.io/badge/checker-7%2F7%20PASS-brightgreen.svg)](#快速启用)
[![Status: 5/5 e2e](https://img.shields.io/badge/e2e-5%2F5%20PASS-brightgreen.svg)](#快速启用)

# 技能进化工作室 (Skill Evolution Studio)

> 多 Agent 协作的 Skill 自进化系统，遵循 MAPE-K 闭环 + 三权分立 + 规则唯一源 架构原则。

## 🚀 两种运行模式

本系统支持 **两种** 部署模式，可任选其一或并存：

### 模式 A：Mavis 多 Agent 编排平台（原始模式，V0-V5.1）

需要 `mavis` CLI 守护进程。完整部署步骤见 [§快速上手](#快速上手) 5 个步骤。

### 模式 B：Claude Code Subagent 模式（V1.0 新增）

利用 Claude Code 的 subagent 机制（`.claude/agents/<name>.md`）+ Task 工具 + 文件系统模拟消息总线。

**快速启用**（已运行 Mavis 模式的用户）：

```bash
# POSIX
bash scripts/deploy-claude-code.sh

# Windows PowerShell
powershell -ExecutionPolicy Bypass -File scripts\deploy-claude-code.ps1
```

**从零启用**：

1. 创建 `.claude/rules.json`（从 `~/.mavis/agents/skill-evolution-shared/rules.json` 复制）
2. 创建 `.claude/state_machine.json`（11 状态合法转换表）
3. 创建 `.claude/settings.json`（含 PreToolUse hook）
4. 复制 5 份 `agents/skill-evolution-*/agent.md` → `.claude/agents/skill-evolution-*.md`，加 frontmatter
5. 创建第 6 个 `.claude/agents/skill-evolution-orchestrator.md`（顶层路由）
6. 跑 `python scripts/check_all.py --root .` 自检（必须 7/7 PASS）

**架构对照**：见 [docs/CLAUDE-CODE-ADAPTATION.md](docs/CLAUDE-CODE-ADAPTATION.md)

> ⚠️ **不可 100% 复刻的能力**：进程级隔离、中心化强类型、Proactivity Heartbeat、`mavis cron self` 实时心跳。降级方案见 CLAUDE-CODE-ADAPTATION.md §8。

## 是什么

一套支持 **Mavis + Claude Code 双模式** 部署的 **5 Agent + 7 共享契约** 系统，专门用于 Skill（技能）的自动化迭代优化。覆盖从「故障观测 → 根因归因 → 风控判决 → 落地执行 → 审计兜底」的全链路，具备：

- **三权绝对分立**：决策、执行、监督三者完全隔离
- **规则唯一源**：所有风控阈值由 JSON 机器规则驱动，Agent 无规则修改权限
- **中心化消息总线**：所有 Agent 仅经 MessageBus 接口交互，无点对点通信
- **状态机强约束**：11 个状态 + 合法转换表，禁跳步、禁反向回退
- **四级风险分级**：L1 直放行 / L2 沙盒回归 / L3 24h 影子灰度 / L4 人工终审
- **单 Skill 串行 + 全局并发限流**：max_concurrent = 3
- **异步观测模式**：L3 灰度不阻塞主队列
- **季度 ROI 硬止损 + 核心完整性守护**

## 系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                    中心化消息总线 (MESSAGE-BUS)                  │
│  11 状态机 │ 单 Skill 串行 │ 全局并发 3 │ FIFO 队列 │ 配额统计   │
└─────────────────────────────────────────────────────────────┘
        │              │              │              │
        ▼              ▼              ▼              ▼
   ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌──────────┐
   │ 观测采集 │───▶│ 故障归因 │───▶│ 风险裁判 │───▶│ 执行调度 │
   │ (Monitor)│    │(Analyzer)│    │ (Judge) │    │(Executor)│
   └─────────┘    └─────────┘    └─────────┘    └──────────┘
        │              │              │              │
        └──────────────┴──────────────┴──────────────┘
                              │
                              ▼
                        ┌──────────┐
                        │ 审计兜底  │
                        │ (Auditor)│
                        └──────────┘
```

### 5 个 Agent 角色

| Agent | 流程位置 | 核心权力 | 核心约束 | Don't own |
|---|---|---|---|---|
| **观测采集 (Monitor)** | 起点·监控层 | 数据采集、任务发起 | 只统计不分析、客观无主观 | 不分析/不判决/不执行/不修改 |
| **故障归因 (Analyzer)** | 中间·分析层 | 方案设计、草案输出 | 只出方案不落地 | 不判决/不执行/不碰 core_body |
| **风险裁判 (Judge)** | 核心·风控层 | 一票否决、等级判定 | 只判不做、只读规则 | 不修改文件/不执行/不改规则 |
| **执行调度 (Executor)** | 末端·执行层 | 指令落地、版本回滚 | 只做不判、严格按指令 | 不变更风险等级/不跳灰度/不碰 core_body |
| **审计兜底 (Auditor)** | 全链路·监督层 | 审计止损、知识沉淀 | 只监督不干预 | 不干预业务/不改规则/不改方案 |

### 7 份共享契约

| 文档 | 作用 |
|---|---|
| `MESSAGE-BUS.md` | 消息总线契约：状态机、接口、并发约束、双模式流水线 |
| `TASK-MESSAGE-SCHEMA.md` | 6 模块任务结构字段定义（context / change_plan / judge_result / execute_result / audit_record / task_status） |
| `JudgeResult.schema.md` | judge → executor 单一契约：12 核心字段 + 4 异步模式字段 |
| `RULE-FILE-CONVENTION.md` | JSON 机器规则文件位置 + 9 类必备字段 + "body 不硬编码数字"原则 |
| `WORKFLOW.md` | 4 流程图（主链路 / 驳回 / 冻结 / Archive 唤醒）+ 并发串行 + 异步模式 |
| `ACCEPTANCE-CRITERIA.md` | 投产验收清单：9 章节 ~40 项可勾选 |
| `message_bus.py` | 中心化消息总线 Python 参考实现（269 行） |

## 快速上手

### 1. 部署 Agent

把 `agents/` 下的 5 个目录复制到你的 Mavis 全局 agent 目录：

```bash
# Linux / macOS
cp -r agents/skill-evolution-* ~/.mavis/agents/

# Windows PowerShell
Copy-Item -Recurse agents\skill-evolution-* $env:USERPROFILE\.mavis\agents\
```

> ⚠️ **部署坑预警：复制 `agent.md` 不等于注册成功**
>
> 仅把 5 个 `agent.md` 复制到 `~/.mavis/agents/` 下，**daemon 不会识别新 agent**——`mavis agent list` 仍然看不到，必须先用 `mavis agent new <name>` 注册，daemon 才会把它纳入 agent 表。
>
> **正确顺序（先注册 → 再覆盖 agent.md）：**
>
> 1. 先用 `mavis agent new <name>` 注册空骨架（必须传 `--engine opencode`）：
>
>    ```bash
>    mavis agent new skill-evolution-monitor --engine opencode --display-name "观测采集" --description "Skill 故障观测与任务发起"
>    ```
>
>    可选参数：
>    - `--display-name`：人类可读名
>    - `--description`：一行简介
>
> 2. 再把仓库里的 `agents/<name>/agent.md` 覆盖到 `~/.mavis/agents/<name>/agent.md`（此时 daemon 已经认识这个名字，system prompt 才会真正生效）。
>
> **5 个 agent 批量注册示例（Windows PowerShell）：**
>
> ```powershell
> $agents = @(
>     @{ name = 'skill-evolution-monitor';  display = '观测采集'; desc = 'Skill 故障观测与任务发起' },
>     @{ name = 'skill-evolution-analyzer'; display = '故障归因'; desc = '根因分析 + 进化草案输出' },
>     @{ name = 'skill-evolution-judge';    display = '风险裁判'; desc = '风险等级判定 + 一票否决' },
>     @{ name = 'skill-evolution-executor'; display = '执行调度'; desc = '灰度发布 + 版本回滚' },
>     @{ name = 'skill-evolution-auditor';  display = '审计兜底'; desc = '审计止损 + 知识沉淀' }
> )
> foreach ($a in $agents) {
>     mavis agent new $a.name --engine opencode --display-name $a.display --description $a.desc
> }
> ```
>
> 注册完再执行上面的 `Copy-Item` 命令覆盖 `agent.md` 即可。

### 2. 部署共享契约

```bash
# Linux / macOS
cp -r shared/* ~/.mavis/agents/skill-evolution-shared/

# Windows PowerShell
# 1) 创建目录
New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\.mavis\agents\skill-evolution-shared"
# 2) 复制文件
Copy-Item -Recurse shared\* "$env:USERPROFILE\.mavis\agents\skill-evolution-shared\"
```

### 3. 准备 JSON 规则文件

按 `RULE-FILE-CONVENTION.md` 的字段清单创建 `~/.mavis/agents/skill-evolution-shared/rules.json`：

```json
{
  "version": "1.0.0",
  "pain": {
    "failure_rate_threshold": 0.15,
    "sample_size_threshold": 30,
    "consecutive_error_threshold": 3
  },
  "archive_wakeup": {
    "archive_failure_rate": 0.25,
    "archive_duration_hours": 2,
    "post_wakeup_lock_days": 30
  },
  "skill_permission": {
    "core":    { "allowed_levels": [] },
    "tool":    { "allowed_levels": ["L1", "L2"] },
    "archive": { "allowed_levels": ["L1"] }
  },
  "quota": {
    "weekly_iteration_quota": 3,
    "monthly_cross_skill_quota": 2
  },
  "l1_param_delta_max_pct": 0.50,
  "l3_admission": {
    "source_success_rate": 0.95,
    "similarity_threshold": 0.80,
    "min_sample_size": 100,
    "stability_hours": 72
  },
  "circuit_breaker_consecutive_failures": 3,
  "l3_canary": {
    "pct": 0.01,
    "duration_hours": 24,
    "metrics": ["error_rate", "p95_latency"]
  },
  "stop_loss": {
    "quarterly_rollback_threshold": 3,
    "p0_minutes_threshold": 5
  }
}
```

### 4. 验证

```bash
# 检查 5 个 agent 注册成功
mavis agent list | grep skill-evolution

# 抽查单个 agent
mavis agent info skill-evolution-judge
```

> ⚠️ **`list` 看到名字 ≠ agent 真的可用**。仅靠 `mavis agent list | grep skill-evolution` 只能确认"daemon 认得这个名字"，无法确认 `agent.md` 的 system prompt 是否加载成功。
>
> **必须用 `mavis agent info <name>` 抽查至少 1 个 agent**，重点看：
>
> | 字段 | 期望值 | 说明 |
> |---|---|---|
> | `engine` | `opencode` | 注册时指定，否则 daemon 会拒绝调度 |
> | `system_prompt` / `agent.md` 路径 | 指向 `~/.mavis/agents/<name>/agent.md` | 确认覆盖生效 |
> | `system_prompt` 首行 | 与仓库 `agents/<name>/agent.md` 第一行一致 | 防止复制错目录 / 旧文件残留 |
>
> 建议 5 个 agent 全部跑一遍 `mavis agent info` 验证，尤其是 `skill-evolution-judge`（风控核心）和 `skill-evolution-executor`（指令落地），这两个 prompt 出错会直接击穿业务。

### 5. 触发首次任务

通过 Mavis 顶层路由或 cron 触发 Monitor：

```bash
# 定时触发（每日 03:00）
mavis cron self skill-evolution-monitor --every 1d --prompt "执行观测采集与进化触发"

# 或显式 plan 任务触发
# 在 plan 中 assign skill-evolution-monitor → ... → skill-evolution-auditor
```

### 6. 运行自检（可选但推荐）

仓库根目录的 `scripts/check_all.py` 串跑 8 个原子契约 checker，用于在迭代后回归校验 README / shared / agents / rules.json / 状态机 / 跨 agent 一致性。

```bash
# 正确：工作目录在项目根
python scripts/check_all.py
```

> ⚠️ **`check_all.py` 必须在项目根目录运行，不要 `cd scripts/`**
>
> checker 内部用 **相对路径** 向上查找 `README.md`、`shared/`、`agents/`、`.gitignore` 等锚点文件。如果你 `cd scripts` 再 `python check_all.py`，所有 `Path("README.md")` 都会找不到，报 "锚点文件缺失" 类错误。
>
> **正确姿势**（workdir = 项目根）：
>
> ```bash
> # Linux / macOS
> cd <项目根> && python scripts/check_all.py
>
> # Windows PowerShell
> Set-Location "<项目根>"; python scripts\check_all.py
> ```
>
> **错误姿势**（从 `scripts/` 子目录跑）：
>
> ```bash
> cd scripts && python check_all.py   # ❌ 锚点全部找不到
> ```
>
> 想看单个 checker 也必须从项目根跑，例如 `python scripts/check_conventions.py`。

## 仓库结构

```
skill-evolution-studio/
├── README.md                          # 本文件
├── LICENSE                            # MIT
├── .gitignore
├── agents/                            # 5 个 Mavis agent
│   ├── skill-evolution-monitor/agent.md
│   ├── skill-evolution-analyzer/agent.md
│   ├── skill-evolution-judge/agent.md
│   ├── skill-evolution-executor/agent.md
│   └── skill-evolution-auditor/agent.md
├── shared/                            # 8 份共享契约
│   ├── JudgeResult.schema.md
│   ├── RULE-FILE-CONVENTION.md
│   ├── WORKFLOW.md
│   ├── MESSAGE-BUS.md
│   ├── message_bus.py
│   ├── TASK-MESSAGE-SCHEMA.md
│   ├── ACCEPTANCE-CRITERIA.md
│   └── GRAPHIFY-CONVENTION.md       # V3.0 新增（数据层硬约束）
├── scripts/                          # V4.0 新增（8 个原子契约 checker）
│   ├── check_change_plan.py
│   ├── check_judge_result.py
│   ├── check_audit_record.py
│   ├── check_rules_json.py
│   ├── check_agents_consistency.py
│   ├── check_state_machine_legality.py
│   ├── check_conventions.py
│   └── check_all.py                  # 串跑 runner
└── docs/                              # 文档归档
    ├── V0-source-spec.txt             # 5 Agent 角色定位初版
    ├── V2-production-spec.md          # Meta-Skill 宪法 V1.1 正式投产版
    ├── architecture/adr/              # 架构决策记录(ADR)
    │   ├── 000-adr-template.md        # 模板
    │   ├── 001-three-powers-separation.md
    │   ├── 002-rules-json-as-only-source-of-truth.md
    │   ├── 003-11-state-machine-no-skip.md
    │   ├── 004-proactivity-as-individual-layer.md
    │   ├── 005-graphify-as-advisory-only.md
    │   └── 006-async-l3-shadow-mode.md
    └── runbooks/                      # 故障响应剧本
        ├── README.md                  # 索引
        ├── circuit-breaker-triggered.md
        ├── l4-manual-review.md
        └── quarterly-stop-loss.md
```

## 升级路径

| 版本 | 状态 | 关键能力 |
|---|---|---|
| **V0** | ✅ | 5 Agent 角色定义 |
| **V1** | ✅ | 修复 4 个红点（字段对齐 / Archive 唤醒 / 规则唯一源 / orchestrator 文档化） |
| **V2** | ✅ | 新增消息总线 + 任务结构 schema + 并发串行约束 + 异步模式 + 投产验收清单 |
| V2.1 | 📋 | executor 补强 MESSAGE-BUS 引用 + 降级容错 playbook + 分阶段落地计划 |
| **V2.5** | ✅ | 引入 **Proactivity 个体行为层**（ivangdavila/Proactivity · T3），5 个 agent 各追加行为补丁（Heartbeat / Working Buffer / Reverse Prompting / Self-Heal / Relentless Resourcefulness），与团队协作层叠加而非替换 |
| **V3.0** | ✅ | 引入 **Graphify 数据层**（safishamsi/graphify · MIT），新增 \shared/GRAPHIFY-CONVENTION.md\ 硬契约（数据出域零容忍 + \[ADVISORY]\ 标注），3 个 agent（Analyzer / Judge / Auditor）追加图查询 MCP 工具，Monitor / Executor 不接入；rules.json 新增 \graphify\ 配置块；与 Proactivity + 三权分立形成三层架构 |
| **V4.0** | ✅ | **Phase A+B · GRAPH 校准落地**：A1 `scripts/check_*.py` 8 个原子 checker + `check_all.py` runner；A2+B3 rules.json 加 `cost` + `harness.compatible_models` + 5 agent.md 落地；A3+B2 schema §3.7 self_check + §X thread_id + Analyzer/Judge/Auditor Back-Pressure / Thread 三级评测 prompt；B1 MESSAGE-BUS §6.5 Permission Matrix 5×4×6（DO/SUGGEST/NEVER 三级）+ 5 agent.md 跨 agent D/S/A/N 落地 |
| **V4.1** | ✅ | **Phase C · 契约 checker 硬化 + rules.json 命名对齐**：C1 修 `check_all.py` 不转发 `--root` 的 bug（`ROOT_AWARE_CHECKERS` frozenset + 透传 `--root` 给 3 个文件系统型 checker）；C2 让 `check_judge_result.py` 真正校验 semver（`SEMVER_PATTERN`）+ ISO8601（regex + `datetime.fromisoformat` + Z-shim），错误信息与代码对齐；C3 `check_all.py` 自动注入 3 份 `scripts/__fixtures__/*.fixture.json`，默认跑 7/7 不再 ⊘ skip；C4 `check_rules_json.py` 新增 `--strict` 模式 + `REQUIRED_BLOCKS_STRICT` 9 块（对齐 `RULE-FILE-CONVENTION.md §3`）；C5 **rules.json 命名漂移修复**——`skill_level`→`skill_permission`（嵌套结构）、`l1_param.delta_max_pct:50`→`l1_param_delta_max_pct:0.50`、`l3_准入`→`l3_admission`、`circuit_breaker.consecutive_failures`→`circuit_breaker_consecutive_failures`、`monthly_cross_skill_quota:5→2`，README §3 模板同步对齐 |
| **V5.0** | ✅ | **决策归档 + 故障剧本**：从 `distributed-agent-cluster` 借鉴 ADR / Runbook 模式，补齐 studio 缺失的"决策可追溯 + 故障可响应"两块——`docs/architecture/adr/` 6 份 ADR（三权分立 / 规则唯一源 / 11 状态机 / Proactivity 个体层 / Graphify 数据层 / L3 异步灰度）+ 1 份模板；`docs/runbooks/` 3 份剧本（熔断触发 / L4 人工终审 / 季度止损）+ 1 份索引。**注意：本版本不修改任何 shared/ 契约与 agents/ prompt，纯文档新增，向后兼容** |
| **V5.1** | ✅ | **Force trigger 边界 + 静态资源 L3 准入**：从 test_l3_a1b2c3 与 4 任务并行执行沉淀 2 个新 ADR (007/008)；007 量化 5 项闸门豁免矩阵，008 提供静态 Markdown 资源 3 条工程路径 (A 包装 / B 人工证据 / C 降级 L4)；**纯文档新增，向后兼容** |

## 架构决策记录 (ADR)

完整 ADR 列表见 [docs/architecture/adr/](docs/architecture/adr/)。

| ADR | 标题 | 状态 |
|---|---|---|
| 001 | 三权分立 | Accepted |
| 002 | 规则唯一源 | Accepted |
| 003 | 11 状态机 | Accepted |
| 004 | Proactivity 个体层 | Accepted |
| 005 | Graphify 数据层 | Accepted |
| 006 | L3 异步灰度 | Accepted |
| 007 | force_trigger 边界 | Accepted (2026-06-30) |
| 008 | 静态资源 L3 准入 | Accepted (2026-06-30) |

## 设计原则

- **规则唯一源**：所有阈值仅由 JSON 规则驱动，Agent 无规则修改权限
- **三权绝对分立**：决策、执行、监督三者完全隔离
- **单向数据流**：信息仅沿「观测→归因→裁判→执行→审计」正向流转
- **单任务串行**：同一 Skill 同一时间仅 1 条进化任务
- **故障最小爆炸半径**：单 Agent 故障不击穿全局
- **双层职责隔离**：本系统采用「团队协作层 + 个体行为层」双层架构——
  - **团队协作层**（三权分立 + 11 状态机 + 中心化消息总线 + 规则唯一源）管 **Agent 之间** 的边界（谁能调谁、谁能进入下一状态）。
  - **个体行为层**（[Proactivity](https://hub.cocoloop.cn/skills/10195) · T3 来源 · 仅团队内部使用）管 **Agent 内部** 的边界（在当前状态能主动做什么、不能主动做什么），通过 DO/SUGGEST/ASK/NEVER 四级行动边界落地。
  - 两层职责严格划分，不互相替代：状态机不取代主动行为决策，主动行为不绕过状态机流转。每个 agent body 末尾的「Proactivity 行为补丁」是个体行为层的具体落地。
- **三层职责隔离**：本系统在「团队协作层 + 个体行为层」基础上，再加一层 **数据层（Graphify 知识图谱）**——
  - **数据层 L1**（[Graphify](https://github.com/safishamsi/graphify) · MIT · 个人使用）管 **静态代码/文档结构**——把 Skills 仓库转成可查询的知识图谱，供 Analyzer / Judge / Auditor 调用 `query_graph` / `get_neighbors` / `shortest_path` 等 MCP 工具。
  - **协作层 L2**（三权分立 + 11 状态机 + 规则唯一源）管 **流程边界**——谁能调谁、谁能进入下一状态。
  - **个体行为层 L3**（Proactivity）管 **个体主动性**——DO/SUGGEST/ASK/NEVER 四级行动边界。
  - 三层职责零重叠：数据层只读静态代码不参与决策，协作层只判流程不主动预判，行为层只控个体主动性不改规则。Graph 是「辅助证据 [ADVISORY]」，**永远以 rules.json 为准**。完整硬约束详见 `shared/GRAPHIFY-CONVENTION.md`。

## 致谢

本系统严格遵循 **Meta-Skill 宪法 V1.1** 的所有约束，由「5 Agent 权责分离、流水线串行、中心化消息调度、规则唯一溯源」架构原则演化而来。

数据层（Graphify 集成）参考自 [safishamsi/graphify](https://github.com/safishamsi/graphify)（MIT License · YC S26 · 74k+ stars），仅作个人本地代码知识图谱使用，**所有 LLM 调用强制 `--backend ollama` 或 `--backend claude-cli`**，禁止使用云端 backend（claude/openai/gemini 等）以避免数据出域。完整硬约束详见 `shared/GRAPHIFY-CONVENTION.md`。

## 许可

MIT License — 详见 [LICENSE](LICENSE)。
