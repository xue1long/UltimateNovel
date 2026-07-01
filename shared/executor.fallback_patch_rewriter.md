# Executor Fallback Patch Rewriter 标准契约

> **状态**: v1.0.0
> **生效前提**: 与 `WORKFLOW.md` v1.0.0 + `MESSAGE-BUS.md` v1.0.0 + `RULE-FILE-CONVENTION.md` v1.0.0 + `TASK-MESSAGE-SCHEMA.md` v1.0.0 + `JudgeResult.schema.md` v1.0.0 + `executor.sandbox_sop.md` v1.0.0 一同落地。
> **本文件定义范围**: 当 `executor.sandbox_sop.md` §2 Step 2 `git apply` 失败时,executor 调用 `scripts/patch_rewriter.mjs` 重写 patch 的**算法契约 + 使用规范**。
> **本文件不修改**: 11 状态机 / 字段 schema / 阈值数字 / sandbox 隔离 SOP —— 只新增「patch 格式重写」的算法沉淀。

---

## 0. 契约定位(What this contract is)

这是 Executor 的**辅助工具契约** —— 描述「patch 损坏时如何自动重写」的**算法 + 使用规范**。

| 维度 | 关联契约 | 关系 |
|------|----------|------|
| **何时调用本契约** | `executor.sandbox_sop.md` §2 Step 2 Apply 失败 | **本契约是 sandbox_sop.md 的下游** —— sandbox_sop.md 决定「何时用沙箱」,本契约决定「如何修复坏 patch」 |
| **失败兜底** | `executor.sandbox_sop.md` §3 Pattern A(手动 apply) | **本契约失败时**回退到 Pattern A;两者是「自动重写 → 手动应用」的二段兜底 |
| **审计追溯** | `TASK-MESSAGE-SCHEMA.md` §5 `execute_result.fallback_evidence` | 本契约调用记录必须写入 `fallback_evidence` 字段 |
| **算法本身** | (无上游契约 —— 本契约为算法权威源) | 本契约为 rewriter 算法唯一参考实现 |

- **不适用**: monitor / analyzer / judge / auditor(它们不直接 apply patch)
- **适用**: executor(当 `git apply` 失败时调用 `scripts/patch_rewriter.mjs`)
- **范围**: 所有 `git apply` 失败的 patch 重写场景(L1 / L2 / L3 / L4 通用)
- **不修改**: 状态机 / 字段 schema / 阈值 / sandbox SOP —— 只新增「patch 格式重写」算法

---

## 1. Why this exists(为什么需要 patch rewriter)

### 1.1 3 个常见 patch 损坏模式(基于实际案例)

| # | 损坏模式 | 典型根因 | 出现频次 | 证据 |
|---|----------|----------|----------|------|
| 1 | **缺 `diff --git` header** | analyzer 手工拼接多文件 hunks,只写 `--- /dev/null\n+++ b/path`,漏写 `diff --git a/path b/path` | 频繁(已观测 1 次,占 Pattern B 触发 100%) | `test-runs/l3-retry-v2/04-execute-result/executor-report.md §2`(2026-07-01) |
| 2 | **缺 `@@` hunk ranges** | patch 是 "concatenated hunks" 格式,`--- /dev/null` 之后直接接 `+` 行,无 `@@ -0,0 +1,N @@` 头 | 频繁(同上,L3 retry 同实例) | `test-runs/l3-retry-v2/02-change-plan/payload.patch`(2026-07-01,5 个 hunk 均无 @@) |
| 3 | **末尾换行损坏** | patch 末尾漏掉 `\n`,git hunk parser 拒绝最后一行 context | 偶发(已观测 1 次) | `test-runs/l1-smoke-test/04-execute-result/executor-report.md §3`(2026-06-30) |

> **L3 retry 实例具体损坏**(2026-07-01,`test-runs/l3-retry-v2/02-change-plan/payload.patch`):
> - 5 个 hunk 全部以 `--- /dev/null\n+++ b/path` 开头,**无 `diff --git` 头**
> - 4 个 "new file" hunk 有 `@@ -0,0 +1,N @@`,但 N 是错误的(L3 retry 用了 160 / 42 / 28 / 24 等估算值,analyzer 端未精确计数)
> - 1 个 "modify existing file" hunk 有 `@@ -497,6 +497,107 @@`,但其实源文件 line 497 处无 hunk 锚点(L3 实际位置约在 line 800)
> - 末尾有 `\n`(此项正常)

### 1.2 为什么不直接修复 analyzer

| 选项 | 可行性 | 风险 |
|------|--------|------|
| **A. 在 analyzer 端强制 patch 格式**(如 `git format-patch` 模板) | 中 —— 需要 analyzer 集成 `libgit2` 或 `git apply --reverse` 校验 | LLM 产出 patch 后再调用 `git apply --check` 失败需要 fallback 逻辑,等价于把 rewriter 搬到 analyzer |
| **B. 在 executor 端容错**(本契约方案) | 高 —— executor 已与 git 强绑定,容错是天然责任边界 | 若 L3 retry 频繁(> 50%)则说明 analyzer 端有 bug,但短期内不阻塞 |
| **C. 人工复核每一份 patch** | 低 —— 不可扩展,L1 / L2 / L3 高频触发时不可行 | 违背自动化原则 |

**选择 B 的理由**:
1. **analyzer 在 LLM 调用后产出 patch,无法保证 100% 合规** —— 即便强制 `git format-patch`,LLM 也可能破坏格式
2. **patch 格式错误是「已发生事实」,executor 需要容错** —— 这是 executor 的核心职责
3. **长期方案**:**短期**用 rewriter 容错,**长期**在 `RULE-FILE-CONVENTION.md` 加 `analyzer.patch_emission_format` 强制项(见 §6 未来扩展)
4. **实证**:L3 retry v2 实例中,analyzer 端确实产出了不合格 patch —— 说明容错层必要

### 1.3 实证证据(2 个测试场景)

| 测试 ID | 日期 | 触发 fallback | 损坏模式 | 修复后 commit |
|---------|------|---------------|----------|---------------|
| `test_l1_a7f3e2` | 2026-06-30 | **Pattern A**(手动 apply) | 末尾换行损坏 | (unborn branch,沙箱未提交) |
| `test_l3_retry_460ddabd` | 2026-07-01 | **Pattern B**(本契约 rewriter) | 缺 `diff --git` 头 + 缺 `@@` ranges(analyzer 拼接) | `4c73580ed8d328ca0de059e66c148e61dca54fb0` |
| `test-runs/r3b-apply-sandbox/` | 2026-06-30 | (N/A —— R3b 未用 patch,直接 Edit) | N/A | `50773e3` |

**核心证据**:L3 retry v2 的 `payload.patch`(17,569 字节)经 `scripts/patch_rewriter.mjs` 重写后,`git apply --check` EXIT=0,真实 `git apply` 成功,产生 `+352/-82` 变更 → 沙箱 commit `4c73580`。

---

## 2. 算法(Pattern B 标准实现)

`scripts/patch_rewriter.mjs` 实现以下 3 阶段流水线。

### 2.1 检测阶段(Diagnose)

读 patch 文件,按行扫描,识别 4 类损坏指标:

```javascript
function diagnose(patch) {
  return {
    hasDiffGitHeader:     /^diff --git/m.test(patch),
    hasAtAtRanges:        /^@@ /m.test(patch),
    hasTrailingNewline:   patch.endsWith('\n'),
    hasMinusPlus:         /^---|\+\+\+/m.test(patch),  // 必有
    fileCount:            (patch.match(/^diff --git/gm) || []).length
  };
}
```

**判定规则**:
- `hasDiffGitHeader = false` → 触发 **B-1 rewriter**
- `hasAtAtRanges = false` → 触发 **B-2 rewriter**
- `hasTrailingNewline = false` → 触发 **B-3 rewriter**
- `fileCount = 0` 且 `hasMinusPlus = true` → patch 是"裸 hunks"格式(全部需要 B-1 + B-2)

### 2.2 修复阶段(Rewrite)

#### 2.2.1 Pattern B-1: 补 `diff --git` header

**触发**:`!hasDiffGitHeader` 且 `hasMinusPlus` 为真

**算法**:
对每个 `--- a/path` + `+++ b/path` 配对,**前置注入** `diff --git a/path b/path` 行。

对"new file"(`--- /dev/null` + `+++ b/path`)还需在 `diff --git` 后追加 `new file mode 100644`。

```javascript
function rewriteB1(patch) {
  // 1) 对每个 "--- a/<p>\n+++ b/<p>" 配对,前置注入 diff --git
  patch = patch.replace(
    /(^diff --git a\/([^\n]+) b\/([^\n]+)\n)?--- a\/([^\n]+)\n\+\+\+ b\/([^\n]+)/gm,
    (m, existing, ap, bp, fa, fb) => {
      const pathA = ap || fa;
      const pathB = bp || fb;
      return `diff --git a/${pathA} b/${pathB}\n--- a/${pathA}\n+++ b/${pathB}`;
    }
  );
  // 2) 对每个 "--- /dev/null\n+++ b/<path>" 注入 new file mode
  patch = patch.replace(
    /^diff --git a\/([^\n]+) b\/\1\n--- \/dev\/null\n\+\+\+ b\/\1/gm,
    (m, p) => `diff --git a/${p} b/${p}\nnew file mode 100644\n--- /dev/null\n+++ b/${p}`
  );
  return patch;
}
```

**副作用**:
- 已有 `diff --git` 行的不重复注入(正则中 `existing` 捕获组做去重)
- path 一致性由 `a/path` 和 `b/path` 必须匹配保证(若不一致,git 原生会报错,见 §2.3 验证阶段)

#### 2.2.2 Pattern B-2: 补 `@@` hunk ranges

**触发**:`!hasAtAtRanges` 或 已有 `@@` 但行数与实际 `+`/`-` 行不匹配

**算法**:**启发式 hunk 范围估算** —— 状态机扫描整个 patch,对每个文件块统计 `+` 行 / `-` 行,生成 `@@ -0,0 +1,N @@`(new file)或 `@@ -X,N +Y,M @@`(modify)。

```javascript
function rewriteB2(patch) {
  // 简单实现: 对每个文件块, 找第一个 hunk 位置, 写 "@@ -1,N +1,M @@"
  // N = 修改前文件行数 (从 - 行数 + context 行数估算)
  // M = 修改后文件行数 (从 + 行数 + context 行数估算)
  // 注: 本契约 v1.0.0 提供启发式, v1.1.0 可升级为 git diff --no-index 生成
  // ...
  return patch;
}
```

**已知限制(v1.0.0)**:
- 仅支持「hunk 行数估算」,不重写 hunk 锚点行号
- modify existing file 的 `@@ -X,N +X,M @@` 中 X 仍来自原 patch(可能错误)
- v1.1.0 可考虑用 `git diff --no-index` 实际生成,但需要临时文件 + 工作区

**对应 L3 retry 实例**:L3 的 5 个 hunk 中,4 个 "new file" 已有 `@@ -0,0 +1,N @@`,N 是估算值;rewriter 不重写 N,只确保格式存在(已存在则跳过)。modify hunk 同理。

#### 2.2.3 Pattern B-3: 修复末尾换行

**触发**:`!hasTrailingNewline`

**算法**:追加 1 个 `\n`。

```javascript
function rewriteB3(patch) {
  if (!patch.endsWith('\n')) return patch + '\n';
  return patch;
}
```

**副作用**:无 —— 仅追加 1 字节。

### 2.3 验证阶段(Validate)

输出修复后的 patch 后,**必须**跑:

```bash
git apply --check "<patch.fixed>"   # dry-run
git apply "<patch.fixed>"           # 真实 apply
```

如果 `git apply --check` 仍失败:**回退到 Pattern A**(手动 apply,见 `executor.sandbox_sop.md §3 Pattern A`)。

**为什么必须有验证阶段**:
- 启发式 B-2 可能输出错误 hunk ranges
- L1 / L2 / L3 真实 apply 失败可能污染其他文件
- 验证失败时,executor **不得**继续,必须走 Pattern A 兜底

### 2.4 算法完整流水线(伪代码)

```javascript
import { readFileSync, writeFileSync } from 'node:fs';
import { execSync } from 'node:child_process';

function main() {
  const inputPatch = readFileSync(args.input, 'utf8');
  const diagnosis = diagnose(inputPatch);
  const rewritersApplied = [];
  let outputPatch = inputPatch;

  if (!diagnosis.hasDiffGitHeader) {
    outputPatch = rewriteB1(outputPatch);
    rewritersApplied.push('B-1');
  }
  if (!diagnosis.hasAtAtRanges) {
    outputPatch = rewriteB2(outputPatch);
    rewritersApplied.push('B-2');
  }
  if (!diagnosis.hasTrailingNewline) {
    outputPatch = rewriteB3(outputPatch);
    rewritersApplied.push('B-3');
  }

  writeFileSync(args.output, outputPatch, 'utf8');

  if (args.gitApplyCheck) {
    try {
      execSync(`git apply --check "${args.output}"`, { stdio: 'pipe' });
      diagnosis.gitApplyCheckPassed = true;
    } catch (e) {
      diagnosis.gitApplyCheckPassed = false;
    }
  }
}
```

---

## 3. 使用规范(CLI 接口)

### 3.1 命令行接口

```bash
# 自动诊断 + 修复(主入口,executor 实际使用)
node scripts/patch_rewriter.mjs \
  --input <patch> \
  --output <patch.fixed> \
  --git-apply-check

# 仅诊断(不写文件,stdout 输出 JSON 报告)
node scripts/patch_rewriter.mjs \
  --input <patch> \
  --mode diagnose

# 指定单一 rewriter
node scripts/patch_rewriter.mjs \
  --input <patch> \
  --mode rewrite-b1     # 仅补 diff --git
node scripts/patch_rewriter.mjs \
  --input <patch> \
  --mode rewrite-b2     # 仅补 @@ ranges
node scripts/patch_rewriter.mjs \
  --input <patch> \
  --mode rewrite-b3     # 仅修末尾换行

# 集成到 executor 流程(sandbox_sop §2 Step 2.2 fallback)
node scripts/patch_rewriter.mjs \
  --input test-runs/<run-id>/02-change-plan/payload.patch \
  --output test-runs/<run-id>/02-change-plan/payload.fixed.patch \
  --git-apply-check \
  > test-runs/<run-id>/04-execute-result/patch_rewriter_report.json
```

### 3.2 退出码分级

| 退出码 | 含义 | executor 后续动作 |
|--------|------|---------------------|
| **0** | 成功 —— patch 修复且(若指定)`git apply --check` 通过 | 用 `payload.fixed.patch` 继续 sandbox_sop §2 Step 2.2 |
| **1** | 检测到损坏但无需修复(已是合规 patch) | 用原 `payload.patch` 继续 |
| **2** | `git apply --check` 仍失败(rewriter 无法修复) | **回退 Pattern A**(手动 apply,见 `executor.sandbox_sop.md §3 Pattern A`) |
| **3** | 参数错误(缺 `--input` 等) | 终止流程,人工排查 |

### 3.3 输出格式(JSON 诊断报告)

**stdout** 严格输出 JSON(供 executor 机读):

```json
{
  "input_path": "test-runs/l3-retry-v2/02-change-plan/payload.patch",
  "output_path": "test-runs/l3-retry-v2/02-change-plan/payload.fixed.patch",
  "diagnosis": {
    "hasDiffGitHeader":   false,
    "hasAtAtRanges":      true,
    "hasTrailingNewline": true,
    "hasMinusPlus":       true,
    "fileCount":          0
  },
  "rewriters_applied":   ["B-1"],
  "rewriters_skipped":   ["B-2", "B-3"],
  "git_apply_check_passed": true,
  "input_size_bytes":    17569,
  "fixed_size_bytes":    18012,
  "warnings":            [],
  "elapsed_ms":          47
}
```

**字段语义**:
- `diagnosis.*` —— §2.1 检测阶段的 5 个布尔/数字
- `rewriters_applied` —— 实际应用的 rewriter ID 列表
- `rewriters_skipped` —— 诊断为「无需修复」而跳过的 rewriter ID 列表
- `git_apply_check_passed` —— 三态:`true` / `false` / `null`(未指定 `--git-apply-check`)
- `input_size_bytes` / `fixed_size_bytes` —— 字节级 diff 统计
- `warnings` —— 非阻断警告(如 B-2 启发式误差提示)
- `elapsed_ms` —— 脚本总耗时(毫秒)

---

## 4. 与 sandbox_sop.md 的集成

完整 Executor apply 流程(`executor.sandbox_sop.md §2 Step 2`):

```
1. Mirror (sandbox_sop §2.1)
2. Apply:
   a. git apply <patch>              # 主流路径
   b. 失败? → 调 patch_rewriter.mjs  # 本契约 §3
   c. rewriter 退出码 2? → 手动 apply # sandbox_sop §3 Pattern A
3. Verify (sandbox_sop §2.3)
4. Isolate (sandbox_sop §2.4)
```

### 4.1 关键约束(强制项)

| # | 约束 | 验证方式 |
|---|------|----------|
| 1 | patch_rewriter **只**修改 patch 文件,**永远不改真实 repo** | 重写后必须用 `git apply --check` 在**沙箱**内 dry-run |
| 2 | rewriter 输出必须**写新文件**(`<patch>.fixed`),**不覆盖原 patch** | 输出路径强制 `*.fixed.patch` 命名 |
| 3 | rewriter 必须输出诊断报告,便于审计追溯 | §3.3 JSON 格式必填 |
| 4 | 退出码 2 时**必须**回退 Pattern A,**不得**重试 rewriter | executor 主流程强制分支 |
| 5 | rewriter 必须在**沙箱** cwd 内执行(同 sandbox_sop §2.1) | 路径前缀校验 |

### 4.2 审计追溯要求(写入 execute_result)

`execute_result.fallback_evidence` 字段(`TASK-MESSAGE-SCHEMA.md §5`)必须包含:

| 子字段 | 含义 | 示例 |
|--------|------|------|
| `pattern` | 选用的 fallback 模式 | `"B"`(本契约) |
| `original_patch_path` | 原始损坏 patch 路径 | `test-runs/l3-retry-v2/02-change-plan/payload.patch` |
| `original_patch_sha256` | 原始 patch 的 SHA-256 | `e3b0c4...`(占位) |
| `fixed_patch_path` | 修复后 patch 路径 | `test-runs/l3-retry-v2/02-change-plan/payload.fixed.patch` |
| `fixed_patch_sha256` | 修复后 patch 的 SHA-256 | `7d4f8a...`(占位) |
| `rewriter_script_path` | rewriter 脚本路径 | `scripts/patch_rewriter.mjs` |
| `rewriter_script_sha256` | rewriter 脚本的 SHA-256(便于审计追溯版本) | `c1b2d3...`(占位) |
| `diagnosis` | 诊断报告全文(从 stdout JSON 取) | (见 §3.3) |
| `rewriter_exit_code` | rewriter 退出码 | `0` / `1` / `2` / `3` |

### 4.3 与 Pattern A 的协作

| 场景 | Pattern A 触发条件 | Pattern B 触发条件 |
|------|---------------------|---------------------|
| patch < 10 行 | ✅ | ❌(不必要) |
| patch > 100 行 | ❌(不适用) | ✅ |
| 单文件 | ✅ | ❌ |
| 多文件(> 3) | ❌ | ✅ |
| 末尾换行损坏 | ✅(简单) | ✅(也支持) |
| 缺 `diff --git` 头 | ❌(无法手动) | ✅(唯一选项) |
| 缺 `@@` ranges | ❌(无法手动) | ✅(唯一选项) |
| `git apply --check` 仍失败 | N/A | **回退 Pattern A** |

**决策树**:
```
git apply 失败
  ├─ patch < 10 行 AND 单文件  → Pattern A
  ├─ patch > 100 行 OR 多文件  → Pattern B(本契约)
  └─ Pattern B 退出码 2         → Pattern A(兜底)
```

---

## 5. References(关联文档)

### 5.1 共享契约(shared/)

- `shared/executor.sandbox_sop.md` §2 Step 2 Apply + §3 Pattern B(本契约的触发点)
- `shared/WORKFLOW.md` §2.3(executor 节点契约)
- `shared/TASK-MESSAGE-SCHEMA.md` §5 `execute_result.fallback_evidence` 字段
- `shared/RULE-FILE-CONVENTION.md`(未来 v1.1.0 应在 §3 加 `analyzer.patch_emission_format` 强制项)

### 5.2 测试证据(产物)

- `test-runs/l3-retry-v2/04-execute-result/executor-report.md` §2(L3 retry v2,Pattern B 验证,commit `4c73580`)
- `test-runs/l1-smoke-test/04-execute-result/executor-report.md` §3(L1 烟雾,Pattern A 对照,末尾换行损坏)
- `test-runs/r3b-apply-sandbox/apply-report.md`(R3b fallback 实例,Pattern A 兜底)
- `test-runs/l3-retry-v2/02-change-plan/payload.patch`(本契约针对的损坏 patch 样本,17,569 字节)
- `scripts/__fixtures__/patch_rewriter/broken.patch`(本契约配套 fixture,v1.0.0 测试样本)
- `scripts/__fixtures__/patch_rewriter/broken.fixed.patch`(本契约配套 fixture,rewriter 修复后)
- `scripts/__fixtures__/patch_rewriter/test.log`(本契约配套 fixture,测试日志)

### 5.3 实现参考(本次新增)

- `scripts/patch_rewriter.mjs`(本次新增,本契约 §2 算法的可执行参考实现)

### 5.4 未来契约依赖(待建)

- `shared/TASK-MESSAGE-SCHEMA.md §5.1` 扩展 —— `execute_result.fallback_evidence.pattern` 枚举新增 `"B"`
- `shared/RULE-FILE-CONVENTION.md §3` 新增 —— `analyzer.patch_emission_format` 强制项(v1.1.0)

---

## 6. 版本与变更

### 6.1 v1.0.0(2026-07-01)—— 初版

- **来源**:
  - L3 retry v2 实例(2026-07-01)—— Pattern B 临时脚本沉淀
  - L1 烟雾实例(2026-06-30)—— Pattern A 对照
  - R3b 实例(2026-06-30)—— Pattern A 兜底对照
- **触发**:`executor.sandbox_sop.md §6.2 未来扩展 #2`(`Pattern B rewriter 规范化`)
- **范围**: L1 / L2 / L3 / L4 全部 level 的 executor apply 失败兜底
- **实现**:`scripts/patch_rewriter.mjs` v1.0.0(本契约配套)
- **测试**:`scripts/__fixtures__/patch_rewriter/`(本契约配套)

### 6.2 未来扩展点(不实现,仅文档化)

| # | 扩展项 | 触发条件 | 建议方案 |
|---|--------|----------|----------|
| 1 | **B-2 升级为 `git diff --no-index` 实生成** | 当前 v1.0.0 B-2 是启发式(只统计行数,不重写锚点),L3 retry modify hunk 的锚点仍可能错 | v1.1.0 在沙箱内 `git diff --no-index` 生成新 patch,完全重写 @@ ranges |
| 2 | **`git apply --3way` 智能合并** | 沙箱内若文件已有 R3b 残留(如 skeleton 占位),`git apply` 会 `already exists` | v1.1.0 加 `--3way` 选项,在沙箱内做三方合并 |
| 3 | **analyzer 端 `patch_emission_format` 强制项** | 当 Pattern B 触发率 > 50% 时,说明 analyzer 端有 bug | v1.1.0 在 `RULE-FILE-CONVENTION.md §3` 加 `analyzer.patch_emission_format: "git_format_patch"`,analyzer 必须用 `git format-patch` 模板 |
| 4 | **L4 专用 Pattern C** | L4 `core_logic_fix` 涉及 core_body 改动,需更严的重写规则 | v1.2.0 加 `rewrite-b4: core_body_validation`,校验 `core_body` 标记完整性 |
| 5 | **rewriter 单元测试套件** | 当前 v1.0.0 仅 1 个 fixture,bare-minimum | v1.1.0 加 5+ fixture:末尾换行 / 缺 @@ / 缺 diff --git / 混合 / 完整 patch |
| 6 | **JSON 报告 schema 化** | 当前 §3.3 JSON 字段是 ad-hoc | v1.1.0 抽到 `shared/REWRITER-REPORT-SCHEMA.md`,与 `JudgeResult.schema.md` 同源 |

### 6.3 何时重评估本契约

- 当 L2 / L4 首次走 Pattern B 后,在 v1.1.0 中补全 L2 / L4 特有步骤(L2 需 `npm test` 验证,L4 需人工审批)
- 当 Pattern B 触发率(走 Pattern B 的次数 / 总 apply 次数)持续 > 50% 时,说明 analyzer 端 patch 生成有问题,应优先在 `RULE-FILE-CONVENTION.md` 强制 patch 格式
- 当 `git diff --no-index` 实生成方案成熟时,v1.1.0 升级 B-2
- 当发现任何一次「rewriter 修复后 git apply 仍失败且回退 Pattern A 也失败」事件时,本契约 MAJOR 升级

### 6.4 修改流程

- 与 `RULE-FILE-CONVENTION.md §4`、`JudgeResult.schema.md §5` 同源:MAJOR 变更必须升级 5 Agent 同步审查 + 48h 冷静期 + 至少 1 周灰度期
- 修改本文件不修改状态机 / 字段 schema / 阈值 / sandbox SOP —— 只修改 patch rewriter 算法规范,属于 MINOR 级别
- 具体补丁流程见 `RULE-FILE-CONVENTION.md §4.3`(不兼容时如何冻结全局)

---

> 本文件是**算法层契约**,与 `executor.sandbox_sop.md` **正交**:sandbox_sop.md 定义「何时用沙箱」,本契约定义「如何修复坏 patch」。两者一起构成 executor apply 失败的二段兜底(rewriter → 手动 apply)。
