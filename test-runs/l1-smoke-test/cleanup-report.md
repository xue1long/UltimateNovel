# L1 烟雾测试沙箱清理报告

**执行时间**: 2026/06/30
**清理脚本作者**: Skill Evolution Studio 清理工具
**清理目标**: `test-runs/l1-smoke-test/sandbox/`

---

## 磁盘空间统计

| 指标 | 数值 |
|------|------|
| **删除前 sandbox 大小** | 19 MB |
| **删除前 test-runs/l1-smoke-test 总大小** | 19 MB |
| **删除后 test-runs/l1-smoke-test 总大小** | 84 KB |
| **释放的磁盘空间** | ~19 MB (~19,404 KB) |

> 注：原始任务评估为约 16 MB，实际测得 19 MB（包含 .git/objects/pack/ 中的完整 git 历史）。

---

## 删除前确认

### Sandbox 内容（删除前）
- 完整 `codex-storyboard-test/` 副本（含 `.git/`）
- 主要占用来自 `.git/objects/pack/` (16.1 MB)
- 历史证据：21:9 已添加，真实 codex-storyboard 未动

### 5 个 phase 产物（删除前）
| 阶段 | 路径 | 文件 |
|------|------|------|
| 01 | `01-evolve-context/` | `evolve-context.json` |
| 02 | `02-change-plan/` | `change-plan.json`, `payload.patch` |
| 03 | `03-judge-result/` | `judge-result.json`, `judge-report.md` |
| 04 | `04-execute-result/` | `execute-result.json`, `executor-report.md` |
| 05 | `05-audit-record/` | `audit-record.json`, `auditor-report.md` |

---

## 删除后验证

### 剩余目录（仅 5 个 phase）
```
test-runs/l1-smoke-test/
├── 01-evolve-context/
├── 02-change-plan/
├── 03-judge-result/
├── 04-execute-result/
└── 05-audit-record/
```

### 关键文件验证
- `02-change-plan/change-plan.json` ✅ 在
- `02-change-plan/payload.patch` ✅ 在
- `05-audit-record/auditor-report.md` ✅ 在
- `04-execute-result/executor-report.md` ✅ 在
- 所有 9 个核心产物文件全部完好

---

## 证据保留状态

沙箱的对照证据已沉淀至：
- `test-runs/FOUR-TASK-SUMMARY.md` (总体摘要)
- `test-runs/l1-smoke-test/04-execute-result/executor-report.md` (执行报告)
- `test-runs/l1-smoke-test/05-audit-record/auditor-report.md` (审计报告)

虽沙箱目录已删除，但所有关键发现和对比结论已记录在以上三个文档中。

---

## 警告

**未来若需要重做 L1 测试**，需要：
1. 重新复制 `codex-storyboard` 完整代码库至 `sandbox/codex-storyboard-test/`
2. 重新初始化 `.git/`（约 16 MB 的 git pack 文件会重新生成）
3. 重新建立 21:9 baseline 对照组

**建议**：如计划多次重做 L1 烟雾测试，考虑将 sandbox 模板打包至 `test-runs/l1-smoke-test/sandbox-template.tar.gz` 以避免重复 16 MB 的 git 历史下载。

---

## 清理总结

- **删除项**: 1 个目录（`sandbox/`，含嵌套 `codex-storyboard-test/`）
- **保留项**: 9 个核心产物文件（JSON + MD 报告）
- **净释放空间**: ~19 MB
- **磁盘使用降幅**: 19 MB → 84 KB（降幅 99.6%）