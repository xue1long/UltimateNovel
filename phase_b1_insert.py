#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Phase B1 — Permission Matrix 落地：
1) MESSAGE-BUS.md 追加 §6.5
2) 5 个 agent.md 在 Proactivity 段之后追加"Permission Matrix 落点"
"""
import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent

BUS_PATH     = ROOT / "shared" / "MESSAGE-BUS.md"
AGENTS_DIR   = ROOT / "agents"

# 幂等性检查：在 main() 开始前提前声明 5 个 agent 文件清单（仅用于预检，仅需 name）
AGENT_FILE_NAMES = [
    "skill-evolution-monitor",
    "skill-evolution-analyzer",
    "skill-evolution-judge",
    "skill-evolution-executor",
    "skill-evolution-auditor",
]  # main() 内仍组装 (name, payload) tuple 用于正文插入

# ---------------------------------------------------------------------------
# §6.5 主体（嵌入 MESSAGE-BUS.md）
# ---------------------------------------------------------------------------
BUS_SECTION_65 = r"""

---

## §6.5 Permission Matrix（跨 Agent 行动许可）

### 总则

每个 Agent 想做"对外动作"（读 / 写 / 调 / 改 / 启）时，必须先查本表确认对应 (目标Agent, 动作类型) 的许可等级。许可等级沿用 Proactivity 个体边界的四级：

- **DO (D)**: 可直接执行
- **SUGGEST (S)**: 可提议，需对方 Agent 或人工确认
- **ASK (A)**: 必须先调用 `bus.permission_check(actor, target, action_type)` 拿到批准才能继续
- **NEVER (N)**: 禁止；如被检测到，bus 自动写审计 + 拒绝执行

### 主体 = Actor，客体 = Target Agent

"我要对 X 做 Y 类动作" → 查 `(Actor, Target=X, ActionType=Y)` 的等级

### 5 × 5 × N 矩阵定义

| Actor \ Action→     | execute_action | judge_action | audit_action | spawn_subagent | modify_rules | read_state |
|---------------------|----------------|---------------|--------------|----------------|--------------|------------|
| **Monitor** → Analyzer | S | N | S | N | N | D |
| **Monitor** → Judge | S | N | S | N | N | D |
| **Monitor** → Executor | N | N | S | N | N | D |
| **Monitor** → Auditor | S | N | S | N | N | D |
| **Analyzer** → Monitor | S | N | S | N | N | D |
| **Analyzer** → Judge | **D** | S | S | N | N | D |
| **Analyzer** → Executor | N | N | S | N | N | D |
| **Analyzer** → Auditor | S | N | **D** | N | N | D |
| **Judge** → Monitor | S | N | S | N | **N** | D |
| **Judge** → Analyzer | **D** (一票否决权) | N | S | N | N | D |
| **Judge** → Executor | **D** (唯一指令源) | N | S | N | N | D |
| **Judge** → Auditor | S | N | S | N | N | D |
| **Executor** → Monitor | S | N | S | N | **N** | D |
| **Executor** → Analyzer | N (不回写) | N | S | N | N | D |
| **Executor** → Judge | S (回报结果) | N | S | N | N | D |
| **Executor** → Auditor | S | N | **D** (留痕) | N | **N** | D |
| **Auditor** → Monitor | S | N | S | N | **N** | D |
| **Auditor** → Analyzer | S | N | S | N | **N** | D |
| **Auditor** → Judge | S | S (复审) | S | N | **N** | D |
| **Auditor** → Executor | S (复盘) | N | S | N | **N** | D |

### 说明

- **D** 单元格大部分是"读状态"，因为读是安全的。
- **粗体 D** 是核心权力：Judge→Analyzer 的"一票否决权"、Judge→Executor 的"唯一指令源"、Analyzer→Judge 的"投递审核"、Executor→Auditor 的"留痕交付"、Analyzer→Auditor 的"知识归档"。
- **N** 单元格大部分涉及"modify_rules"——所有 Agent 都不能修改 rules.json（规则唯一源铁律）。
- **N** 单元格也涉及"spawn_subagent"——本架构不允许动态 spawn（5 个 agent 是固定清单）。
- 跨 Agent 投递/咨询默认 S（SUGGEST），即"提议而非强制"。

### 与个体 Proactivity 边界的关系

| 维度 | Proactivity（个体内部） | Permission Matrix（跨 Agent） |
|------|-----------------------|---------------------------|
| 边界对象 | 一个 agent 自己的 action 边界 | agent 对另一个 agent 的 action 边界 |
| 等级 | D / S / A / N | D / S / A / N（同四级，便于记忆） |
| 决策时机 | agent 计划做某事时自查 | agent 准备越界调下家时自查 |
| 执行入口 | agent 自身逻辑 | bus.permission_check() 中间件 |
| 失败兜底 | 静默 / 自杀 | 拒收 + 写审计 + 通知 Auditor |

### Permission Check 接口

```python
# bus 提供的统一接口
def permission_check(actor: str, target: str, action_type: str) -> Literal["D", "S", "A", "N"]:
    # 查询 Permission Matrix
    matrix_row = PERMISSION_MATRIX[(actor, target)][action_type]
    if matrix_row == "N":
        raise PermissionDeniedError(f"{actor}→{target}.{action_type} is NEVER")
    elif matrix_row == "A":
        approval = bus.request_approval(actor, target, action_type)
        if not approval:
            raise PermissionDeniedError(f"approval denied for {actor}→{target}.{action_type}")
    return matrix_row
```

### 决策落地：bus 在 update_task_stage 时强制检查

每次 `bus.update_task_stage(stage=X, ..., operator=Y)` 调用前，bus 必须自动查一次 `(operator=Y, target=task_owner, action_type=stage)`：
- N → 拒绝执行 + 写审计 + 通知 Auditor
- A → 走 `bus.request_approval()` 流程
- S / D → 直接放行

### 添加新 agent 时

如果未来扩展到 6+ agent，新增 (Actor, Target) 行，遵循同样四级体系。建议每季度 review 一次矩阵，重定义"粗体 D"列。
"""

# ---------------------------------------------------------------------------
# 5 个 agent.md 的"Permission Matrix 落点"段
# ---------------------------------------------------------------------------
PM_BLOCK_MONITOR = r"""---

## Permission Matrix 落点（流程边界 · B1 · 来源：行业 Permission Resolver 共识）

### 我的权限定位

- **D 类**：可直读所有 Agent 的状态 + 可读 rules.json
- **S 类**：对 Analyzer / Judge / Auditor 投递提议（需对方接收）
- **N 类**：不可调 Executor / 不可 spawn 子 agent / 不可改 rules

### 与 Proactivity 的边界

| Proactivity 个体 | Permission Matrix 跨 agent |
|---|---|
| 我对"读其他 Agent 的状态" | D（默认安全）|
| 我对"投递 ChangePlan 到 Analyzer" | S（Analyzer 可拒收）|
| 我对"调 Executor 跑某 L1 改" | N（必须经 Judge 签发）|
"""

PM_BLOCK_ANALYZER = r"""---

## Permission Matrix 落点（流程边界 · B1 · 来源：行业 Permission Resolver 共识）

### 我的权限定位

- **D 类**：可直接向 Judge 投递审核（D：投递审核）+ 可向 Auditor 写知识归档（D：归档交付）+ 读所有 Agent 状态
- **S 类**：对 Monitor / Auditor 投递提议（需对方接收）
- **N 类**：不可调 Executor / 不可回写 EvolveContext / 不可改 rules / 不可 spawn

### 与 Proactivity 的边界

| Proactivity 个体 | Permission Matrix 跨 agent |
|---|---|
| 我对"投递 ChangePlan 到 Judge" | D（默认安全，Judge 必须收）|
| 我对"写知识归档到 Auditor" | D（交付即归档，Auditor 无权拒）|
| 我对"读 Monitor 的 EvolveContext" | D（只读不写）|
| 我对"绕开 Judge 直调 Executor" | N（流程边界不可逾越）|
"""

PM_BLOCK_JUDGE = r"""---

## Permission Matrix 落点（流程边界 · B1 · 来源：行业 Permission Resolver 共识）

### 我的权限定位

- **D 类**：对 Analyzer 有"一票否决权"（D）+ 对 Executor 是"唯一指令源"（D）+ 读所有 Agent 状态
- **S 类**：对 Monitor / Auditor 投递提议（需对方接收）
- **N 类**：不可改 rules / 不可执行落地动作 / 不可 spawn 子 agent

### 与 Proactivity 的边界

| Proactivity 个体 | Permission Matrix 跨 agent |
|---|---|
| 我对"驳回 ChangePlan"（→Analyzer）| D（一票否决，强制落地）|
| 我对"签发 JudgeResult"（→Executor）| D（唯一指令源，强制执行）|
| 我对"投递驳回包到 Auditor" | S（留档请求，Auditor 接收）|
| 我对"调 Monitor 重新采集" | S（提议，Monitor 可拒）|
| 我对"修改 rules.json" | N（零权限）|
"""

PM_BLOCK_EXECUTOR = r"""---

## Permission Matrix 落点（流程边界 · B1 · 来源：行业 Permission Resolver 共识）

### 我的权限定位

- **D 类**：可向 Auditor 写执行留痕（D：留痕交付）+ 读所有 Agent 状态
- **S 类**：对 Monitor / Judge / Auditor 投递（回报结果 / 留档 / 告警）
- **N 类**：不可回写 EvolveContext / 不可改 rules / 不可直调 Monitor 或 Analyzer / 不可 spawn

### 与 Proactivity 的边界

| Proactivity 个体 | Permission Matrix 跨 agent |
|---|---|
| 我对"写执行日志到 Auditor" | D（留痕即落地，Auditor 必须收）|
| 我对"回报 Judge 执行结果" | S（回报非指令，Judge 不必回执）|
| 我对"读取 JudgeResult 字段" | D（输入契约刚性）|
| 我对"接受 Monitor 直发指令" | N（唯一指令源是 Judge）|
| 我对"回写 ChangePlan 字段" | N（不回写上游数据）|
"""

PM_BLOCK_AUDITOR = r"""---

## Permission Matrix 落点（流程边界 · B1 · 来源：行业 Permission Resolver 共识）

### 我的权限定位

- **D 类**：可读所有 Agent 状态 + 可读 rules.json（与 Judge 并列，详见 `RULE-FILE-CONVENTION.md §2.1`）
- **S 类**：对所有 Agent 投递审计请求 / 复盘建议（需对方接收）
- **N 类**：不可干涉日常迭代 / 不可改 rules / 不可改 core_body 基线 / 不可 spawn

### 与 Proactivity 的边界

| Proactivity 个体 | Permission Matrix 跨 agent |
|---|---|
| 我对"读任意 Agent 的状态" | D（审计身份特权）|
| 我对"复审 Judge 判决" | S（仅复审建议，不改判）|
| 我对"复盘 Executor 执行" | S（仅复盘建议，不加速/跳过）|
| 我对"改 rules.json" | N（零权限三连之一）|
| 我对"改 core_body 基线" | N（仅止损触发的回滚例外）|
"""

# ---------------------------------------------------------------------------
# 执行：插入 §6.5 到 MESSAGE-BUS.md，插入 PM 段到 5 个 agent.md
# ---------------------------------------------------------------------------
def insert_after_unique(text: str, anchor: str, payload: str, label: str) -> str:
    """Append payload AFTER anchor (only used for agent.md PM blocks)."""
    count = text.count(anchor)
    if count != 1:
        raise RuntimeError(f"[{label}] anchor '{anchor[:60]}...' matched {count} times (must be 1)")
    return text.replace(anchor, anchor + payload, 1)

def insert_before_unique(text: str, anchor: str, payload: str, label: str) -> str:
    """Prepend payload BEFORE anchor (used for MESSAGE-BUS §6.5)."""
    count = text.count(anchor)
    if count != 1:
        raise RuntimeError(f"[{label}] anchor '{anchor[:60]}...' matched {count} times (must be 1)")
    return text.replace(anchor, payload + anchor, 1)

def read_text(p: pathlib.Path) -> str:
    return p.read_text(encoding="utf-8")

def write_text(p: pathlib.Path, s: str) -> None:
    p.write_text(s, encoding="utf-8")

def report_bytes(p: pathlib.Path, before: int, after: int) -> None:
    delta = after - before
    print(f"  bytes: {before} → {after}  (+{delta})  | {p.name}")

def main():
    parser = argparse.ArgumentParser(description="Phase B1 — Permission Matrix 落地")
    parser.add_argument("--force", action="store_true",
                        help="强制重跑（跳过幂等性检查）")
    args = parser.parse_args()

    if not args.force:
        # Idempotency check: refuse to double-insert
        bus_text_check = read_text(BUS_PATH)
        if "## §6.5 Permission Matrix" in bus_text_check:
            print(f"[SKIP] {BUS_PATH.name} 已包含 §6.5 Permission Matrix，幂等性保护：拒绝重复插入。", file=sys.stderr)
            sys.exit(0)

        for name in AGENT_FILE_NAMES:
            agent_path = AGENTS_DIR / name / "agent.md"
            text_check = read_text(agent_path)
            if "## Permission Matrix 落点（流程边界 · B1" in text_check:
                print(f"[SKIP] {agent_path.name} 已包含 Permission Matrix 落点，幂等性保护：拒绝重复插入。", file=sys.stderr)
                sys.exit(0)

    print("=== MESSAGE-BUS.md ===")
    bus_text_before = read_text(BUS_PATH)
    bus_bytes_before = len(bus_text_before.encode("utf-8"))

    # 锚点：§6 接口规范 的结束 — 用 "## 7. 与 Agent 的边界" 作为"在它之前插入"的锚
    bus_anchor = "## 7. 与 Agent 的边界\n"
    bus_text_after = insert_before_unique(bus_text_before, bus_anchor, BUS_SECTION_65, "MESSAGE-BUS §6.5")
    write_text(BUS_PATH, bus_text_after)
    bus_bytes_after = len(bus_text_after.encode("utf-8"))
    bus_section_bytes = len(BUS_SECTION_65.encode("utf-8"))
    report_bytes(BUS_PATH, bus_bytes_before, bus_bytes_after)
    print(f"  §6.5 body bytes (UTF-8): {bus_section_bytes}")

    agent_files = [
        ("skill-evolution-monitor",   PM_BLOCK_MONITOR),
        ("skill-evolution-analyzer",  PM_BLOCK_ANALYZER),
        ("skill-evolution-judge",     PM_BLOCK_JUDGE),
        ("skill-evolution-executor",  PM_BLOCK_EXECUTOR),
        ("skill-evolution-auditor",   PM_BLOCK_AUDITOR),
    ]

    print("\n=== 5 个 agent.md ===")
    # 锚点策略：每个 agent.md 在"### 失败兜底"段末尾的"---"分隔之后插入
    # 但 5 个 agent 各自的"失败兜底"末尾结构不完全一致——为稳妥起见，逐个用唯一标识
    # 实际通用做法：用最后一个 "---" 分隔符作为锚点，但 monitor 在 100 行末尾没有 "---"
    # 故采用：每个 agent 找各自独有的"失败兜底"段标题 + "Proactivity" 锚点组合
    # ——更稳：找每个 agent Proactivity 段最后的"### 失败兜底" 段，作为定位
    # 最稳：用 "### 失败兜底" 段最后一次出现作为锚

    for name, payload in agent_files:
        p = AGENTS_DIR / name / "agent.md"
        text = read_text(p)
        before_bytes = len(text.encode("utf-8"))

        # 锚点：定位每个 agent 独有的"### 失败兜底"段（每个文件恰好 1 个）
        # 用最后出现的位置（用 rfind，但需要 count==1 校验）
        # 改用：每个 agent 唯一字符串作为锚
        unique_anchors = {
            "skill-evolution-monitor":
                "若 `~/proactivity/` 目录不可读 / 损坏，按既有\"数据不完整\"兜底流程走，不要因 buffer 不可用而改变 pain 判定结果。\n",
            "skill-evolution-analyzer":
                "`proactivity/patterns.md` 损坏时不要影响当次分析——patterns 是长期资产，单次任务失败不应阻塞。---\n",
            "skill-evolution-judge":
                "「无明确价值则沉默」：不要主动给 Analyzer 发\"优化建议邮件\"——Judge 只在收到 ChangePlan 时审核，不主动巡检。---\n",
            "skill-evolution-executor":
                "自愈失败**必须**上报 Auditor，不允许\"再试一次\"——审计留痕优先于自动恢复。\n",
            "skill-evolution-auditor":
                "告警通道全部失效时（极端情况），将告警写入 `proactivity/log.md` 并在下一周期重点巡检该 Skill——绝不静默失声。---\n",
        }
        anchor = unique_anchors[name]
        new_text = insert_after_unique(text, anchor, payload, f"agent:{name}")
        write_text(p, new_text)
        after_bytes = len(new_text.encode("utf-8"))
        report_bytes(p, before_bytes, after_bytes)
        print(f"  payload bytes (UTF-8): {len(payload.encode('utf-8'))}")

    # 矩阵可读性复检
    print("\n=== 矩阵可读性复检 ===")
    check_matrix(BUS_PATH)

def check_matrix(bus_path: pathlib.Path):
    text = read_text(bus_path)
    # 提取 §6.5 的表格
    marker = "### 5 × 5 × N 矩阵定义"
    idx = text.find(marker)
    assert idx > 0, "未找到矩阵定义锚"
    # 找下一个 "### 说明"
    end = text.find("### 说明", idx)
    table = text[idx:end]
    rows = [ln for ln in table.splitlines() if ln.strip().startswith("|") and "---" not in ln]
    print(f"  矩阵行数（含表头）: {len(rows)}")
    if len(rows) < 2:
        print("  !! 矩阵行数异常")
        return
    header = rows[0]
    sep    = rows[1]
    body   = rows[2:]
    cols   = [c.strip() for c in header.strip("|").split("|")]
    print(f"  列数: {len(cols)}  →  {[c for c in cols]}")
    print(f"  数据行数: {len(body)}（期望 20 = 5 actor × 4 target）")
    # 单元格颜色统计
    bold_d = sum(1 for ln in body if "**D**" in ln)
    plain_d = sum(1 for ln in body for cell in ln.split("|") if cell.strip() == "D")
    s_cnt  = sum(1 for ln in body for cell in ln.split("|") if cell.strip() == "S")
    n_cnt  = sum(1 for ln in body for cell in ln.split("|") if cell.strip() == "N")
    a_cnt  = sum(1 for ln in body for cell in ln.split("|") if cell.strip() == "A")
    print(f"  单元格：粗 D={bold_d} | 纯 D={plain_d - bold_d} | S={s_cnt} | A={a_cnt} | N={n_cnt}")

    # 每行单元格数应一致
    bad_rows = [(i, len([c for c in ln.split('|') if c.strip() != ''])) for i, ln in enumerate(body) if len([c for c in ln.split('|') if c.strip() != '']) != len(cols)]
    if bad_rows:
        print(f"  !! 列数不一致的行: {bad_rows}")
    else:
        print("  所有数据行列数一致 ✓")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)