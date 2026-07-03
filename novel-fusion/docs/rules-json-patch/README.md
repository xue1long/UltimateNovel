# novel-fusion Phase 0 · rules.json Patch 包

> **任务**: Phase 0 · `evolution_factory` 段追加 2 个新键
> **日期**: 2026-07-03
> **作者**: skill-evolution-fusion
> **状态**: 待 V1.2 决策圈批准
> **关联**: `../../adr/0001-novel-fusion-architecture.md`（novel-fusion 框架仓 ADR 0001；父仓原编号 ADR-020） / `../license-audit.md` / `../ai-tic-unified-rule-table.md`

> **注**: 本文档已从父仓 skill-evolution-studio 归档到 novel-fusion 框架仓的 `docs/rules-json-patch/README.md`。所有相对路径已重写。

---

## 📦 包内容

```
novel-fusion/docs/rules-json-patch/
├── evolution_factory.additions.json    ← 待合并的 2 个新键 JSON 片段
├── apply_patch.py                       ← Python 应用脚本（自动备份 + 合并 + 写入）
├── rollback_patch.py                    ← Python 回滚脚本（找最新 .bak 恢复）
└── README.md                            ← 本文件
```

> **运行约束**：本 patch 必须在 **skill-evolution-studio 父仓**内 apply，因为 `.claude/rules.json` 是父仓文件，不在 novel-fusion 框架仓内。`apply_patch.py` / `rollback_patch.py` 中的 `REPO_ROOT` parents 索引在 novel-fusion 框架仓运行时需手动调整（详见两脚本顶部 NOTE）。

## 🎯 patch 增量（最小化）

在父仓 `.claude/rules.json → evolution_factory` 段下追加 **2 个新键**，不动其他任何字段：

| 新键 | 来源 | 回答 V1.2 开放问题 |
|---|---|---|
| `fusion_license_policy` | `../license-audit.md` §3 + §4 | Q3 "AGPL/GPL/BSL 零代码复用硬规则是否落 rules.json" |
| `novel_fusion` | `../ai-tic-unified-rule-table.md` §0 + §7 + `../fusion-manifest.schema.md` §3 | Q4 "AI-tic 59 行 patch 本 sprint 落地" |

不动字段：
- 顶层 `version` (`"1.1.1"`) ← 决策通过后再 bump
- `evolution_factory.version` (`"1.1.1"`) ← 同上
- `evolution_factory.skillopt_train` ← 现有 V1.1.1 配置零改动
- 其他顶层段（`pain`, `cost`, `harness`, ...）← 全部不动

## 🚀 应用步骤（V1.2 决策圈批准后执行）

### Step 1 · 应用 patch

```bash
cd "c:/Users/hp/OneDrive/240 - 项目/skill-evolution-studio"
PYTHONIOENCODING=utf-8 python novel-fusion/docs/rules-json-patch/apply_patch.py
```

> 父仓原命令（已 deprecated，路径位于父仓 skill-evolution-studio 仓内 `phase-0-design/rules-json-patch/`，novel-fusion 框架不内置此路径）

脚本会：
1. 读父仓 `.claude/rules.json`
2. 读 `evolution_factory.additions.json`
3. **冲突检查**：若父仓 `evolution_factory` 已有 `fusion_license_policy` 或 `novel_fusion`，拒绝覆盖（exit 5）
4. **自动备份**：生成 `.claude/rules.json.bak.<UTC timestamp>`
5. 合并写入，输出新的 evolution_factory 段所有 key 列表

### Step 2 · 验证 20/20 不破坏

```bash
cd "c:/Users/hp/OneDrive/240 - 项目/skill-evolution-studio"
PYTHONIOENCODING=utf-8 python scripts/check_all.py --root .
```

期望: `通过: 20 / 20`（与 patch 前一致）

### Step 3 · 可选：人工 spot check

```bash
# 看 evolution_factory 段确认合并正确
python -c "import json; r = json.load(open('.claude/rules.json')); print(json.dumps(r['evolution_factory'], indent=2, ensure_ascii=False))"
```

期望新增键：
- `fusion_license_policy.strict_license_prefixes`: `["AGPL-", "GPL-3.0", "BSL-", "SSPL-"]`
- `fusion_license_policy.forbidden_reuse_for_strict_licenses`: `["snippet", "full-file"]`
- `fusion_license_policy.default_reuse_for_unknown_license`: `"idea-only"`
- `fusion_license_policy.enforcement`: `"hard_reject_at_check_fusion_manifest"`
- `novel_fusion.ai_tic_caps.hard_rules_count`: `26`
- `novel_fusion.ai_tic_caps.soft_rules_count`: `31`
- `novel_fusion.ai_tic_caps.min_pass_rate_for_clean`: `0.875`
- `novel_fusion.manifest.schema_version`: `"1.0.0"`

## ⏪ 回滚（任何时候）

```bash
cd "c:/Users/hp/OneDrive/240 - 项目/skill-evolution-studio"
PYTHONIOENCODING=utf-8 python novel-fusion/docs/rules-json-patch/rollback_patch.py
```

> 父仓原命令（已 deprecated，路径位于父仓 skill-evolution-studio 仓内 `phase-0-design/rules-json-patch/`，novel-fusion 框架不内置此路径）

脚本会：
1. 找父仓最新的 `.claude/rules.json.bak.*`
2. 校验当前文件与备份是否一致（一致则无需操作）
3. 恢复备份内容
4. 删除备份文件

回滚后再跑 `check_all.py` 验证 20/20 PASS。

## 🛡️ 安全保证

1. **零破坏性写入**：脚本拒绝覆盖现有键（防止 patch 与已有配置冲突）
2. **自动备份**：每次 apply 生成 `.bak.<UTC ts>`，可追溯可回滚
3. **顶层 version 不动**：决策圈批准后才 bump 到 `1.2.0`
4. **不依赖 git**：直接文件读写，可在 .git/ 空仓库场景下工作
5. **强制 UTF-8**：避免 Windows GBK 编码陷阱（沿用 CLAUDE.md §"Hard environment rules"）

## 🧪 已验证

| 验证项 | 结果 |
|---|---|
| JSON 语法（additions.json） | ✅ 合法 |
| JSON 语法（rules.json 前后） | ✅ 合法 |
| `evolution_factory` 现有键无冲突 | ✅ 无 `fusion_license_policy` / `novel_fusion` 键 |
| `check_all.py` patch 前 | ✅ 20/20 |
| `check_all.py` patch 后（dry-run） | ⏳ 待 V1.2 决策圈批准后实测 |

> **dry-run 状态**：本次 Phase 0 设计交付时**未 apply** patch；脚本已写好，等决策圈批准后由 executor 实测 apply + check_all。

## 📋 配套写进 V1.2 决策材料

本 patch 包已附在 Phase 0 设计交付物中（novel-fusion 框架仓位置）：

| 文件 | novel-fusion 框架仓路径 |
|---|---|
| 主设计 | `../novel-fusion-design.md` |
| LICENSE 核实 | `../license-audit.md` |
| Manifest Schema | `../fusion-manifest.schema.md` |
| AI-tic 规则表 | `../ai-tic-unified-rule-table.md` |
| 时序图 | `../diagrams/sequence-diagrams.md` |
| **本 patch 包** | `./` (本目录) |
| ADR | `../../adr/0001-novel-fusion-architecture.md` |

> 父仓任务入口 `docs/fusion/README.md` 是父仓特有的 entry point；novel-fusion 框架仓使用本 README 目录（`docs/rules-json-patch/`）作为 patch 入口，并通过 `../../adr/0001-novel-fusion-architecture.md` 引用 ADR。
