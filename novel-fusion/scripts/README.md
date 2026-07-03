# novel-fusion/scripts

`check_fusion_manifest.py` 及其 pytest 套件的入口目录。所有脚本遵循
`skill-evolution-studio` 的"原子 checker"风格:单文件 `main() -> int`、UTF-8 输出、
退出码即结果。

## §1 用途

扫描 `packages/*/fusion-manifest.json`,对照 `docs/fusion-manifest.schema.md` §7
列出的 10 条静态规则逐条校验。Fusion 子角色(`skill-evolution-fusion`)起草
manifest 后,本 checker 是 CI / pre-commit 第一道闸口。

## §2 用法

```bash
# 从 novel-fusion/ 根目录跑(默认 --root=novel-fusion/,但相对路径按 cwd 解析)
cd novel-fusion/
python scripts/check_fusion_manifest.py

# 显式指定根 + 逐 rule 详细输出
python scripts/check_fusion_manifest.py --root novel-fusion/ --verbose

# 跑测试套件
pytest scripts/test_check_fusion_manifest.py -v
```

## §3 输出格式

每个 manifest 一段,先列路径,再列出失败 rule 的具体消息。`--verbose` 时
额外打印 10 条规则的逐条状态(✓/✗/⚠)。最后是汇总:扫描数 / 解析成功 /
每条 rule 失败次数 / 警告数。

```
=== check_fusion_manifest: 发现 N 个 manifest ===

  · packages/memory/fusion-manifest.json

=== 汇总 ===
  扫描 manifest 数: N
  规则失败数:
    schema_valid: 1
  ✓ 全部通过
```

## §4 退出码

| 退出码 | 含义                       | 触发 rule                       |
| --- | ------------------------ | ------------------------------ |
| 0   | 全部通过                     | —                              |
| 1   | `--root` 路径不存在           | —                              |
| 2   | `packages/` 下无 manifest    | —                              |
| 3   | schema 违反                 | R1 `schema_valid`              |
| 4   | license 协议不兼容            | R3 `license_compatible`        |
| 5   | quality_gate weight 之和偏离 | R5 `qg_weights_sum_to_one`     |
| 6   | rules_path top-level 非法   | R8 `rules_path_resolvable`     |
| 7   | 其他多规则失败                 | R2/R4/R7/R9/R10               |

## §5 10 CHECKED_RULES

完整规则定义与失败判定见
[`docs/fusion-manifest.schema.md`](../docs/fusion-manifest.schema.md) §7。

| ID                              | 简述                                |
| ------------------------------- | --------------------------------- |
| `schema_valid`                  | 顶层必填字段 + 关键子结构类型                 |
| `layer_qg_coupling`             | L5 novelforge dims ≥3 + L2 用 rule-linter |
| `license_compatible`            | copyleft 协议必须 reuse ∈ {none, idea-only} |
| `deps_version_resolved`         | dependencies.modules[].min_version 合法 semver |
| `qg_weights_sum_to_one`         | quality_gates.dimensions[].weight 之和 ≈ 1.0(±0.05) |
| `source_aggregate_hash_matches` | audit hash == sha256(sorted lineage) |
| `rollback_vector_format`        | rollback.vector 匹配 `executor:snapshot:rollback_to:[id]` |
| `rules_path_resolvable`         | configuration[].rules_path 属 15 个 top-level key |
| `fixtures_aligned_with_runner`  | tests.fixtures[].fixture_path 命中 `scripts/__fixtures__/*.json` |
| `audit_metadata_complete`       | audit.{fused_at,last_verified_at,source_aggregate_hash} 全齐 |

## §6 Stub-phase caveat(R6 warning-only)

R6 `source_aggregate_hash_matches` 在 Phase 0 stub 阶段强制降级为
**warning-only**:当 `lineage[].commit_sha` 含 `<stub>` 占位符时,checker
不会判定 fail,只输出一条 stub-phase 提示。Phase 1 替换为完整 jsonschema +
真实 commit SHA 后,本规则会自动升级为 error 退出码。