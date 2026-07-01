# ADR-016 · auto_archive 与信用衰减归档

> **状态**:Proposed(V1.1 M5 引入)
> **生效日期**:2026-07-01
> **作者**:Skill Evolution Studio Team
> **配套 ADR**:ADR-011(skill_repo 三级目录)+ ADR-014(pain_grade)

## 背景

V1.1 Factory 子系统建立后,Skill 的生命周期由 `knowledge/skill_registry/<id>.json` 中 `risk_level ∈ {core, tool, archive}` 标识。当 Skill 的 `success_rate_30d` 持续低于某个阈值时,理应降级为 `archive` —— 但当前没有自动化机制,只能靠人工 / 偶发 audit 触发。

痛点:
- 长期低信用 Skill 占用 `raw/` 目录,污染 warehouse
- 人工 audit 频率低,反应滞后
- 一旦 Skill 已被 Refine/Fusion 改过,回看时已丢失原始 baseline
- 阈值缺乏明文规则,无法审计

## 决策

### 1. 新增第四级目录:`_deprecated/`

```
skill_repo/
├── raw/            (V1.1 已有,baseline 只读)
├── iterations/     (V1.1 已有,append-only)
├── fused/          (V1.1 已有,append-only)
└── _deprecated/    ← V1.1 M5 新增,append-only 归档层
    └── <skill_id>/
        └── <YYYY-MM-DD>_<NN>/
            ├── baseline.md          # cp from raw/<id>/<version>.md
            ├── baseline.sha256      # sha256(baseline.md)
            ├── archive_metadata.json  # 10 字段
            └── .lock                # Skill 级锁(临时)
```

**目录命名规则**:`<date>_<seq>`,`<seq>` = per-skill 每日计数器,2 位零补,01 起跳。

### 2. 新增 rules.json 块:`auto_archive`

```json
"auto_archive": {
  "success_rate_threshold": 0.6,   // 低于此值视为低信用
  "consecutive_days": 7,          // 持续 N 天低于阈值才触发(由 monitor 端持久化判断)
  "min_call_count_30d": 5,        // 冷门 Skill 豁免(< 5 次不归档)
  "archive_trigger": "auto_credit_decay"
}
```

四字段均为可调阈值,改动需经 §ARCH-CHANGE 流程(详见 `shared/RULE-FILE-CONVENTION.md` §4)。

### 3. 完整 9 步状态机

```
┌──────────────────────────────────────────────────────────────┐
│  Step 1: Cron 触发(monitor 计算后投递 archive_wakeup_application)│
└──────────────────────────────────────────────────────────────┘
                           ↓
┌──────────────────────────────────────────────────────────────┐
│  Step 2: auto_archive_runner.py 启动                         │
│          → acquire_global_lock(.locks/auto_archive_runner.pid)│
└──────────────────────────────────────────────────────────────┘
                           ↓
┌──────────────────────────────────────────────────────────────┐
│  Step 3: 加载 rules.json 阈值                                │
└──────────────────────────────────────────────────────────────┘
                           ↓
┌──────────────────────────────────────────────────────────────┐
│  Step 4: 扫描 SKILL_REGISTRY_DIR 下所有 <id>.json            │
└──────────────────────────────────────────────────────────────┘
                           ↓
┌──────────────────────────────────────────────────────────────┐
│  Step 5: 对每个 Skill 判定 success_rate_30d < threshold     │
│          && call_count_30d >= min_calls                      │
└──────────────────────────────────────────────────────────────┘
                           ↓
┌──────────────────────────────────────────────────────────────┐
│  Step 6: 对命中 Skill acquire_skill_lock(_deprecated/<id>/.lock)│
└──────────────────────────────────────────────────────────────┘
                           ↓
┌──────────────────────────────────────────────────────────────┐
│  Step 7: cp raw/<id>/<version>.md →                         │
│          _deprecated/<id>/<date>_<seq>/baseline.md           │
└──────────────────────────────────────────────────────────────┘
                           ↓
┌──────────────────────────────────────────────────────────────┐
│  Step 8: 写 baseline.sha256 + archive_metadata.json(10 字段)│
│          archive_metadata.json:                              │
│            - archive_seq                                     │
│            - archive_date                                    │
│            - archive_trigger                                 │
│            - archive_reason                                  │
│            - last_success_rate_30d                           │
│            - archived_baseline_path                          │
│            - archived_baseline_sha256                        │
│            - original_version                                │
│            - original_raw_path                               │
│            - archive_operator                                │
└──────────────────────────────────────────────────────────────┘
                           ↓
┌──────────────────────────────────────────────────────────────┐
│  Step 9: mutate skill_registry/<id>.json:                   │
│          risk_level = "archive"                              │
│          evolution_history.append({kind: archive, ...})      │
└──────────────────────────────────────────────────────────────┘
```

### 4. 双锁机制(并发防护 R3)

| 层 | 锁文件 | 作用 | 失败时 |
|---|---|---|---|
| **全局 PID 锁** | `.locks/auto_archive_runner.pid` | 防多进程同时跑 | 进程已死则 unlink 续跑;活则跳过本次 |
| **Skill 级锁** | `_deprecated/<id>/.lock` | 防同 Skill 多 Cron 重叠 | 直接 SKIP |
| **per-skill 每日 seq** | `_deprecated/<id>/<date>_<NN>/` 目录名 | 防同日重复归档 | 自增 seq(NN → NN+1) |

R3 三重防护 = 全局 + Skill + seq 自增,确保任意并发场景不出现「归档覆盖归档」「归档丢失」。

### 5. archive_metadata.json 10 字段

```json
{
  "archive_seq": 1,
  "archive_date": "2026-07-01",
  "archive_trigger": "auto_credit_decay",
  "archive_reason": "success_rate_30d=0.42 < threshold 0.6 for 7d",
  "last_success_rate_30d": 0.42,
  "archived_baseline_path": ".workspaces/skill-evolution/skill_repo/_deprecated/docx/2026-07-01_01/baseline.md",
  "archived_baseline_sha256": "sha256:abc123...",
  "original_version": "1.4.2",
  "original_raw_path": ".workspaces/skill-evolution/skill_repo/raw/docx/1.4.2.md",
  "archive_operator": "auto_archive_runner.py"
}
```

10 字段由 `scripts/check_skill_repo_layout.py:validate_deprecated_layer()` 强校验,缺一即 FAIL。

### 6. 校验入口

- `scripts/check_skill_repo_layout.py`:新增 `validate_deprecated_layer()` 第 4 validator(OPT-6 Option A + OPT-7 sha256 校验)
- 触发方式:常规 `python scripts/check_all.py` 自动跑过
- 校验内容:
  1. 目录名匹配 `^\d{4}-\d{2}-\d{2}_\d{2}$`
  2. `archive_metadata.json` 存在 + JSON 合法
  3. 10 必填字段齐
  4. `archive_seq` 与目录名尾段一致
  5. baseline.sha256 ↔ raw/<id>/<version>.sha256 OPT-7 一致性

### 7. monitor 触发计算(只统计不决策)

monitor agent 在每次心跳周期内新增一个统计项:
- 计算每个 Skill 的 `success_rate_30d`
- 若低于 `rules.auto_archive.success_rate_threshold` 持续 `consecutive_days` 天 → 投递 `archive_wakeup_application` 给 judge
- 复用既有 §Archive唤醒路径(不进 analyzer,直送 judge)
- judge 签发 `archive_wakeup` 指令后,executor 调用 `auto_archive_runner.py --skill-id <id>` 落地

monitor 端**不**直接调 runner(走 judge 一站一站过,符合三权分立)。

## 副作用与缓解

### R1 误归档风险

冷门 Skill 偶发低样本导致 success_rate 抖动 → 误归档。

**缓解**:
- `min_call_count_30d = 5` 硬门槛(< 5 次不归档)
- `consecutive_days = 7` 持续性约束(一天不达标不算)
- archive 是**软降级**(risk_level 改 archive 但 raw/ baseline 仍保留),人工可逆

### R2 存储膨胀

每次归档 cp 一份 baseline,长期累积 `_deprecated/` 会膨胀。

**缓解**:
- baseline.md 是只读快照,后续可通过 `tar.gz` 压缩归档季度
- 监控 `_deprecated/` 大小,超过阈值告警
- 提供 `scripts/compact_deprecated.py`(V1.2 待办)做季度压缩

### R3 并发安全

两个 cron 实例同时跑 → 归档覆盖归档。

**缓解**:见 §4 双锁机制 + per-skill seq 自增,共三重防护。

### R4 归档不可逆

一旦 `_deprecated/<id>/<date>_<seq>/` 写入,**不可再覆盖**(append-only 约束)。

**缓解**:
- `pre_write_hook.py` 不拦 `_deprecated/`,但归档目录一旦建好,archive_operator 内部走 `os.replace` 原子写(避免半写状态)
- 反归档 SOP 见 `docs/runbooks/skill-auto-archive.md` §Reverse

### R5 baseline 不一致

`_deprecated/<id>/baseline.md` 的 sha256 与 raw/<id>/<version>.sha256 不一致 → 归档损坏。

**缓解**:`validate_deprecated_layer` 步骤 5 强校验 OPT-7;`auto_archive_runner.py` Step 6 写入前自校验,mismatch 则 `shutil.rmtree(archive_dir)` 回滚。

### R6 monitor 端持久化

`consecutive_days` 需要跨心跳周期记忆,仅靠 in-memory 不可靠。

**缓解**:由 monitor 把 `success_rate_30d` 写入 `proactivity/<skill_id>_history.jsonl`(日级滚动);下一周期读历史判断是否连续 7 天。当前**已实现** monitor 持久化(详见 monitor.md §Heartbeat)。

## 与其他 ADR 关系

| ADR | 关系 |
|---|---|
| ADR-011 skill_repo 三级目录 | _deprecated/ 是第四级扩展(append-only) |
| ADR-012 知识库 4 层 | skill_registry/<id>.json mutation 受 ADR-012 §13.2 约束 |
| ADR-014 pain_grade | auto_archive 走 monitor 的统计,但不入 evolution_log(M5 起 auto_archive 不写 evolution_log 流水) |
| ADR-013 evolution_log 双轨 | auto_archive 事件**不**写 thought/fault.jsonl(独立事件,不入 11 状态机) |

## 待办

- [ ] V1.2 引入 `scripts/compact_deprecated.py` 季度压缩
- [ ] V1.2 引入 `_deprecated/` 大小监控告警
- [ ] V1.2 全量扫描模式(`auto_archive_runner.py` 当前仅支持 `--skill-id` 单 Skill 调试)
- [ ] V1.2 archive_metadata 接入 Graphify L3 节点(可视化归档链路)
- [ ] V1.3 反归档 SLA:从 archive → tool 的允许窗口(暂定 30 天,与 archive_wakeup 锁定期对齐)