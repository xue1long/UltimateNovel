# Skill Auto-Archive 运维手册

> **生效日期**:2026-07-01
> **配套 ADR**:ADR-016 auto_archive + 信用衰减
> **配套 Runner**:`scripts/auto_archive_runner.py`
> **配套 Checker**:`scripts/check_skill_repo_layout.py::validate_deprecated_layer`

## 1. 概述

当 Skill 的 `success_rate_30d` 持续低于 `rules.auto_archive.success_rate_threshold`(默认 0.6)超过 `consecutive_days`(默认 7 天)时,Monitor Agent 会投递 `archive_wakeup_application` 给 Judge。Judge 签发后,Executor 调用 `auto_archive_runner.py` 把该 Skill 的 baseline 复制到 `_deprecated/` 目录,并把 `risk_level` 改为 `archive`。

本手册覆盖三类操作:
1. **日常运维**:监控、查询、状态检查
2. **手动触发**:单 Skill 归档 / 反归档
3. **故障处理**:归档失败、校验失败、SHA-256 不匹配

---

## 2. 日常运维

### 2.1 检查归档是否正常

```bash
# 跑 check_skill_repo_layout 校验(第 4 validator validate_deprecated_layer)
python scripts/check_skill_repo_layout.py
# 预期输出:PASS: skill_repo 布局校验通过(raw=X, iterations=Y, fused=Z, deprecated=N)

# 查看当前归档了哪些 Skill
ls .workspaces/skill-evolution/skill_repo/_deprecated/

# 查看具体 Skill 的归档历史
ls .workspaces/skill-evolution/skill_repo/_deprecated/<skill_id>/
# 预期:看到 <YYYY-MM-DD>_NN/ 目录
```

### 2.2 查询某个 Skill 的归档详情

```bash
cat .workspaces/skill-evolution/skill_repo/_deprecated/<skill_id>/<date>_<seq>/archive_metadata.json
```

字段说明见 ADR-016 §5。

### 2.3 监控触发队列

```bash
# 查看 monitor 是否投递了 archive_wakeup_application
grep "archive_wakeup" .workspaces/skill-evolution/proactivity/log.md | tail -20

# 查看 judge 是否签发 archive_wakeup
grep "archive_wakeup" .workspaces/skill-evolution/proactivity/audit.log | tail -20
```

---

## 3. 手动触发

### 3.1 单 Skill 归档(调试模式)

```bash
# Dry-run(只打印决策,不写盘)
python scripts/auto_archive_runner.py --dry-run --skill-id <id>

# 实际归档
python scripts/auto_archive_runner.py --skill-id <id> --lock-dir /tmp
```

**预期输出**:
- 命中阈值 → `OK: <id> -> <date>_<seq>`
- 未达阈值 → `SKIP: <id> success_rate=X >= 0.6` 或 `SKIP: <id> call_count=N < 5(冷门 Skill)`

### 3.2 全量扫描(M5 占位)

```bash
# V1.1 M5 全量扫描模式暂未实现,需逐 Skill 调用
python scripts/auto_archive_runner.py
# 预期输出:TODO: 全量扫描模式(暂未实现,使用 --skill-id 单 Skill)
```

详见 ADR-016 §7 待办。

### 3.3 反归档(archive → tool)

> **警告**:反归档是**软恢复**,需要人工判定 + auditor 留痕。

```bash
# Step 1: 查最近一次归档的 metadata
cat .workspaces/skill-evolution/skill_repo/_deprecated/<id>/<date>_<seq>/archive_metadata.json

# Step 2: 核对 baseline 与 raw/ 是否一致
sha256sum .workspaces/skill-evolution/skill_repo/_deprecated/<id>/<date>_<seq>/baseline.md
cat .workspaces/skill-evolution/skill_repo/raw/<id>/<original_version>.sha256

# Step 3: 若一致,手动改 skill_registry 的 risk_level
# (用 Edit 工具即可,_deprecated 不动作为审计留痕)
# .workspaces/skill-evolution/knowledge/skill_registry/<id>.json
#   "risk_level": "archive" → "tool"  (或 core,视情况)

# Step 4: 在 evolution_history 追加一条 unarchive
#   {"kind": "unarchive", "date": "...", "operator": "<your_name>",
#    "previous_archive_dir": "<date>_<seq>"}

# Step 5: 写一条 [ADVISORY-UNARCHIVE] 到 auditor log
echo "[ADVISORY-UNARCHIVE] skill=<id> prev_archive=<date>_<seq> operator=<your_name>" \
  >> .workspaces/skill-evolution/proactivity/audit.log
```

**SLA**:反归档后 30 天内不允许再次 auto_archive(对齐 `archive_wakeup.post_wakeup_lock_days`)。详见 ADR-016 §待办 V1.3。

---

## 4. 故障处理

### 4.1 归档失败:INTEGRITY-MISMATCH

**症状**:`auto_archive_runner.py` 输出 `INTEGRITY-MISMATCH: <id>`

**原因**:`_deprecated/<id>/<date>_<seq>/baseline.sha256` 与 `raw/<id>/<version>.sha256` 不一致。可能:
- raw/ baseline 已被外部修改(违反只读约束)
- 归档过程中 cp 损坏(磁盘故障)

**处理**:
```bash
# 1. 检查 raw/ 是否被改
ls -la .workspaces/skill-evolution/skill_repo/raw/<id>/
sha256sum .workspaces/skill-evolution/skill_repo/raw/<id>/<version>.md
cat .workspaces/skill-evolution/skill_repo/raw/<id>/<version>.sha256

# 2. 若 raw/ 被改 → 恢复 raw/(从 git history)
git checkout HEAD -- .workspaces/skill-evolution/skill_repo/raw/<id>/<version>.md
git checkout HEAD -- .workspaces/skill-evolution/skill_repo/raw/<id>/<version>.sha256

# 3. 清理损坏的 _deprecated 目录(runner 已自动 rmtree,无需手动)
ls .workspaces/skill-evolution/skill_repo/_deprecated/<id>/

# 4. 重跑 runner
python scripts/auto_archive_runner.py --skill-id <id>
```

### 4.2 校验失败:check_skill_repo_layout.py FAIL

**症状**:`PASS` 变 `FAIL`,错误形如:
- `_deprecated/<id>/<date>_<seq>/ 缺 archive_metadata.json`
- `_deprecated/<id>/<date>_<seq>/archive_metadata.json 缺字段 archive_seq`
- `archive sha256 mismatch for skill <id> @ <date>_<seq>`

**处理**:

```bash
# Case A: archive_metadata.json 缺失
# 该归档目录可能被人为 rm 掉了 meta 文件 → 重新跑 runner 会 SKIP(已是 archive)
# → 删目录(整目录作废)
rm -rf .workspaces/skill-evolution/skill_repo/_deprecated/<id>/<date>_<seq>

# Case B: 缺字段
# 检查 archive_metadata.json 是否被人为改过
# 若改过,git diff;若需要恢复,从 git history 找
git log --oneline -- .workspaces/skill-evolution/skill_repo/_deprecated/<id>/<date>_<seq>/archive_metadata.json
# 若无 git history(M5 新增),从 _deprecated/<id>/.lock 看是否归档中断

# Case C: sha256 mismatch
# 见 §4.1 完整流程
```

### 4.3 并发:全局锁未释放

**症状**:`auto_archive_runner.py` 输出 `[LOCK] 全局锁存在(pid=...),退出`

**可能原因**:
- 上一轮 runner 进程已死但 PID 文件残留(Windows OpenProcess 可能误判)
- 真的有另一个 runner 在跑

**处理**:
```bash
# Step 1: 确认是否有 runner 在跑
ps aux | grep auto_archive_runner  # Linux
tasklist | findstr auto_archive    # Windows PowerShell

# Step 2: 若无 → 手动删 PID 文件
rm /tmp/auto_archive_runner.pid   # Linux
del C:\Users\HP\AppData\Local\Temp\auto_archive_runner.pid  # Windows

# Step 3: 重跑
python scripts/auto_archive_runner.py --skill-id <id> --lock-dir /tmp
```

### 4.4 并发:Skill 级锁未释放

**症状**:同 Skill 重复触发,输出 `[LOCK] skill 级锁存在, skip <id>`

**处理**:
```bash
# Step 1: 检查 .lock 是不是残留(归档进程崩溃后未清理)
ls .workspaces/skill-evolution/skill_repo/_deprecated/<id>/.lock

# Step 2: 若归档目录已存在且完整 → 锁过期,删 .lock
rm .workspaces/skill-evolution/skill_repo/_deprecated/<id>/.lock

# Step 3: 若归档目录不存在 → 上一轮崩溃了,清干净
rm .workspaces/skill-evolution/skill_repo/_deprecated/<id>/.lock

# Step 4: 重跑
python scripts/auto_archive_runner.py --skill-id <id>
```

### 4.5 monitor 端未投递 archive_wakeup

**症状**:某个 Skill 持续低信用 30 天,但 runner 从未触发。

**排查**:
```bash
# 1. 确认 monitor 是否在跑
# (monitor 是 Claude Code session 内 subagent,不是独立 daemon,需用户启动 Claude Code)

# 2. 查 monitor 日志
grep -A 3 "auto_archive" .workspaces/skill-evolution/proactivity/log.md | tail -20

# 3. 查 skill_registry 是否被 monitor 更新 success_rate_30d
cat .workspaces/skill-evolution/knowledge/skill_registry/<id>.json | grep success_rate_30d

# 4. 若 monitor 未更新 success_rate_30d → monitor 失联,触发 fallback:
#    手动跑一次 runner 归档
python scripts/auto_archive_runner.py --skill-id <id>
```

---

## 5. 审计与留痕

### 5.1 归档事件追踪

每个 Skill 的 `skill_registry/<id>.json` 都有 `evolution_history`,归档事件会 append:

```json
{
  "kind": "archive",
  "seq": 1,
  "date": "2026-07-01",
  "trigger": "auto_credit_decay"
}
```

### 5.2 全链路 audit log

归档事件**不**写 `evolution_log/*.jsonl`(独立事件,不入 11 状态机)。审计需查:
- `skill_registry/<id>.json::evolution_history`
- `_deprecated/<id>/<date>_<seq>/archive_metadata.json`

### 5.3 季度 ROI 硬止损

Auditor 每季度比对:
- 归档次数 vs 反归档次数(健康比应 > 10:1)
- 归档后 30 天内是否再次 auto_archive(若 → 标记为"误归档")
- `_deprecated/` 总大小(> 1GB 告警,准备 compact)

---

## 6. 变更规则阈值

修改 `rules.auto_archive.*` 需走 ARCH-CHANGE 流程:

```bash
# 1. 改 rules.json
vim .claude/rules.json
#   "auto_archive": {
#     "success_rate_threshold": 0.5,   ← 0.6 → 0.5 更激进
#     ...

# 2. 校验 rules.json strict 模式是否还通过
python scripts/check_rules_json.py --strict
# 预期:PASS(11 块齐)

# 3. 跑全量 self-check
python scripts/check_all.py --root .
# 预期:15/15 PASS

# 4. 提 PR,标题包含 [ARCH-CHANGE]
gh pr create --title "[ARCH-CHANGE] auto_archive.threshold 0.6 → 0.5"
```

任何 ARCH-CHANGE 需 auditor 在 PR 上 sign-off。

---

## 7. 相关链接

- ADR-016: `docs/architecture/adr/016-auto-archive-credit-decay.md`
- FACTORY-CONVENTION §1.1: `_deprecated/` 四级目录定义
- FACTORY-CONVENTION §1.1.1: 双写流程
- check_skill_repo_layout.py: `scripts/check_skill_repo_layout.py`
- auto_archive_runner.py: `scripts/auto_archive_runner.py`
- shared/MESSAGE-BUS.md §4 Archive 唤醒路径(judge 侧)