# Skill Evolution Studio · V1.1.1 修复方案(精简版)

> 基准:`docs/1.md` V2 投产版为合同基线,2026-07-01 质检报告为缺陷源。
> 原则:只修 bug 不修设计;设计漂移走 P1 评审。

## 0. 优先级矩阵

| 类别 | 数量 | 范围 |
|---|---|---|
| P0 · 无歧义 bug | 7 | 脚本缺失、参数错位、锁逻辑、误伤 |
| P1 · 设计漂移(评审) | 4 | `skill_level` ↔ `skill_permission` 等 |
| P2 · 清理 | 3 | workspace 残留、argparse、settings.json |
| P3 · 重构(不做) | -- | V2.1 PRD |

## 1. P0 · 无歧义 bug

### 1.1 补 5 个缺失脚本(stub)

| 新文件 | 行为 |
|---|---|
| `scripts/knowledge_register.py` | 写 `skill_registry/<id>.json`,对齐 8 必填字段 |
| `scripts/knowledge_search.py` | 内存 grep `capability.tags` + `skill_id` |
| `scripts/embedding_rebuild.py` | `--backend ollama\|claude-cli`,占位向量 |
| `scripts/rebuild_graph.py` | 从 `skill_registry` 完全图写 `graph-cache/graph.json` |
| `scripts/rebuild_fulltext_index.py` | tag 反向索引写 `fulltext_index/inverted.json` |

每个 ≤ 60 行,`--root` 必须透传 `Path(args.root).resolve()`。

### 1.2 `check_refine_metadata.py` / `check_fusion_metadata.py` 的 `--root` 静默忽略

`scripts/bus.py` 改 `load_all_tasks(*, tasks_dir=None)`;3 个 checker 改为 `load_all_tasks(tasks_dir=root/"tasks")`。

### 1.3 `auto_archive_runner.py` 默认 `/tmp` + Windows 锁误判

```python
parser.add_argument("--lock-dir", default=tempfile.gettempdir())
try: os.kill(pid, 0)
except (ProcessLookupError, PermissionError, OSError): stale = True
if args.dry_run: release_skill_lock(skill_id, args.lock_dir); return 0
```

### 1.4 `pre_write_hook.py` `core_body` 误伤

```python
FORBIDDEN_PATTERNS = [
    (re.compile(r"\bcore_body\b", re.IGNORECASE), "core_body 改红牌"),
    (re.compile(r"(^|/)\.claude[/\]rules\.json$"), "rules.json 改红牌"),
    (re.compile(r"(^|/)\.claude[/\]agents[/\][^/\]+/agent\.md$", re.IGNORECASE),
     ".claude/agents/<name>/agent.md 改红牌"),
]
```

### 1.5 `factory_paths.py` 数字不一致 + 重复定义

```diff
- LOCKS_DIR = WORKSPACE_ROOT / "locks"
- SKILL_REPO_DEPRECATED_DIR = SKILL_REPO_DIR / "_deprecated"
- LOCKS_DIR = WORKSPACE_ROOT / "locks"          # 删重复
- SKILL_REPO_DEPRECATED_DIR = SKILL_REPO_DIR / "_deprecated"  # 删重复
- print(f"OK: created 13 directories ...")
+ n_dirs = sum(1 for p in WORKSPACE_ROOT.rglob("*") if p.is_dir())
+ print(f"OK: created {n_dirs} directories ...")
```

### 1.6 smoke_pdf / smoke_xls dependencies 与 capability 错位

```diff
# smoke_pdf_1782890428.json
- "dependencies": ["python-docx>=1.0"]
+ "dependencies": ["pypdf>=3.0"]
# smoke_xls_1782890428.json
- "dependencies": ["python-docx>=1.0"]
+ "dependencies": ["openpyxl>=3.0"]
```

### 1.7 audit-record.json:189 JSON 语法

`python -m json.tool` 报错位置补 `}`。

## 2. P1 · 设计漂移(评审,不修)

| # | 议题 | 处置 |
|---|---|---|
| D-1 | `skill_level` vs `skill_permission` (V2 vs V4.1) | 设计评审会裁决 |
| D-2 | agent 数 = 5 vs 9 (V2 vs V1.1) | V1.1 factory 合法地位 review |
| D-3 | `l3_canary/cost/harness` 块 (V2 没有) | V2 → V1.1 增量 ADR 齐备性 |
| D-4 | 回滚路径用 `git checkout` | 改为 cp v10_snapshots |

记录到 `docs/CHANGELOG-V1.1.1.md`。

## 3. P2 · 清理

```bash
# 3.1 workspace 残留
rm -rf .workspaces/skill-evolution/skill_repo/raw/docx_smoke/
rm -f .workspaces/skill-evolution/knowledge/skill_registry/test_skill2.json
ls .workspaces/skill-evolution/drafts/evolve-20260701-{a504df,abbbc5,ec9c17}_change_plan.json | xargs rm -f
python scripts/task_archive.py --task-id evolve-20260701-7775cd --reason "V1.0 残留"
```

```diff
# 3.2 scripts/check_all.py:115
- description="串跑 7 个 checker..."
+ description="串跑 15 个 checker(8 V1.0 + 7 V1.1)"

# 3.3 .claude/settings.json
- "Bash(python .claude/state_machine.py*)"
+ "Bash(python scripts/state_machine.py*)"
```

## 4. P3 · 不做

fusion 自评+judge 再验重复、Graphify 真后端、factory_paths 缺省策略、agent 硬墙、V2.1 PRD 重构。

## 5. 验收

| 步骤 | 命令 | 期望 |
|---|---|---|
| 5.1 | `Glob scripts/{knowledge_*,embedding_rebuild,rebuild_*}.py` | 5 个全存在 |
| 5.2 | `python scripts/check_refine_metadata.py --root /tmp` | 报错 |
| 5.3 | `python scripts/auto_archive_runner.py --dry-run --skill-id smoke_doc_1782890428` | lock 文件不存在 |
| 5.4 | `python -c "import json; json.load(open('...audit-record.json'))"` | OK |
| 5.5 | `python scripts/factory_paths.py print-paths` | 数字 = 实际目录数 |
| 5.6 | `python scripts/check_all.py --root .` | ≥15/15 PASS |
| 5.7 | `ls .workspaces/.../{skill_repo/raw/docx_smoke,test_skill2.json}` | not found |

## 6. 时间线

| Phase | 工作量 | 责任人 |
|---|---|---|
| P0 (1.1-1.7) | 1-1.5 天 | dev |
| P1 评审 | 0.5 天 | 设计 review |
| P2 清理 | 0.5 天 | dev |
| P3 验收 | 0.5 天 | dev + ops |
| **合计** | **3 天** | -- |

## 7. 与 V2 spec(`docs/1.md`)关系声明

本方案严格遵守以下 V2 铁律,不修改、不绕过、不重新解读:
- 规则唯一源(Agent 无权改 JSON 规则)
- 三权绝对分立(决策/执行/监督彻底隔离)
- 单任务串行(同 Skill 同时间仅 1 条任务)
- 核心不可触(`core_body` 哈希基线红线)
- 故障最小爆炸半径(单 Agent 故障不击穿全局)

工厂层(fusion/refine/workflow)是 V1.1 在 V2 之上叠加的扩展层,
本修复不评判其设计合理性,仅保证 V2 铁律的任何破坏性 bug 被修复;
设计漂移走 P1 评审流程由人工裁决。
