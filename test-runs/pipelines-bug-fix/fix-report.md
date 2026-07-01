# pipelines.js:75 Duplicate Export Bug Fix Report

**Bug ID**: `pipelines.js-duplicate-export-line-75`
**Date**: 2026-07-01
**Sandbox path**: `test-runs/r3b-apply-sandbox/sandbox2/codex-storyboard-r3b`
**Real repo path** (untouched): `C:\Users\hp\OneDrive\240 - 项目\codex-storyboard`

---

## A. 诊断

### A.1 真实 `pipelines.js`（42 行，无 bug）

```js
 1  import { existsSync } from "node:fs";
 2  import { dirname, resolve } from "node:path";
 3  import { fileURLToPath } from "node:url";
 4  import { parseSkillMarkdown, PIPELINE_TYPE_SLUGS } from "./pipeline-parser.js";
 ...
42  export { PIPELINE_TYPE_SLUGS };
```

- 真实文件只有一个 export（line 42），从 `./pipeline-parser.js` import 后 re-export。
- **真实 repo 无 bug** — Task 1 R3b apply 报告所述 line 75 在真实 repo 中不存在。

### A.2 沙箱 `pipelines.js`（75 行，**有 bug**）

```js
 4  // R-l4-fix-001: 删除 ./pipeline-parser.js 引用（该文件不存在，导致加载即崩）
 ...
 9  export const PIPELINE_TYPE_SLUGS = [
10    "broadcast-science",
11    "ecommerce-replica",
12    "film-storyboard",
13    "motion-graphics",
14    "code-video",
15    "obs-live",
16    "comfyui-motion",
17    "music-driven"
18  ];
 ...
71  export function clearCache() {
72    cache = null;
73  }
74
75  export { PIPELINE_TYPE_SLUGS };   ← 重复 export
```

- **Bug 确认**：line 9 (`export const PIPELINE_TYPE_SLUGS = [...]`) 与 line 75 (`export { PIPELINE_TYPE_SLUGS };`) 是重复声明。
- ESM 加载立即抛错：`SyntaxError: Duplicate export of 'PIPELINE_TYPE_SLUGS'`（实测确认）。

### A.3 Bug 引入历史

- `07c91a5` (initial snapshot): 原始文件结构（42 行，无 bug）
- `50773e3` (R3b Executor, 2026-07-01 00:07): 删除了 `./pipeline-parser.js` 引用 + 在 line 9 新增 `export const PIPELINE_TYPE_SLUGS = [...]`，**但忘记删除末尾的 line 75 `export { PIPELINE_TYPE_SLUGS };`**
- `4c73580` (L3 cross_skill_absorb, 2026-07-01 00:47): 后续提交，未触碰此文件，但也没人跑 `node -e "import(...)"` 验证
- **Bug 存在时长**：~40 分钟（00:07 → ~00:50 R3b apply 报告生成），无人发现

### A.4 为何之前未发现

- **测试覆盖盲点**：R3b apply 的 verification 只跑了 `grep` / `node --check`（语法解析），**没有跑实际的 ESM import**。
- `node --check` 能解析模块语法但**不会执行 import 副作用**——`SyntaxError: Duplicate export` 在某些 Node 版本下只在实际加载模块时抛出。
- L3 commit (4c73580) 没碰 pipelines.js 本身，无新触发器。

---

## B. 修复决策

### B.1 选项对比

| 选项 | 行为 | 优点 | 缺点 |
|---|---|---|---|
| **保留 `export const` (lines 9-18)** | 删除 line 75 的 `export { PIPELINE_TYPE_SLUGS };` | const 已是 SSOT 定义，const export 自动暴露 binding | 改动 sandbox 中已 inlined 的内容 |
| 保留 `export { }` (line 75) | 删除 line 9-18 的 `export const PIPELINE_TYPE_SLUGS = [...]` | 恢复原始 re-export 风格 | 失去 8 章节 slug 内联定义；需重新 import `./pipeline-parser.js`（但该文件在 sandbox 已不存在！） |

### B.2 决策：**保留 `export const PIPELINE_TYPE_SLUGS = [...]` (lines 9-18)，删除 line 75 的 `export { PIPELINE_TYPE_SLUGS };`**

理由（按优先级）：
1. **依赖性**：line 75 的 `export { PIPELINE_TYPE_SLUGS }` 引用的是已删除的 import（`./pipeline-parser.js`）。在 sandbox 中该模块不存在，line 75 现在是悬挂的 re-export — 删除它是消除孤儿引用。
2. **SSOT 原则**：R3b commit 把 8 章节 slug 内联到 pipelines.js（line 9-18），意图就是消除对 `pipeline-parser.js` 的依赖。const 是 inlined SSOT。
3. **Node.js ESM 语义**：`export const X = ...` 已经把 X 暴露为 named export — line 75 的 `export { X }` 是严格意义上的重复声明。
4. **作用域风险**：line 75 引用 binding 来自已被 R3b 删除的 import — 即使 Node 允许，运行时也会因找不到 import 而抛错。

---

## C. Patch 详情

### C.1 Patch 文件

**位置**：`scripts/__fixtures__/patch_rewriter/fix-bug-75.patch`

```diff
diff --git a/plugins/codex-storyboard/mcp/pipelines.js b/plugins/codex-storyboard/mcp/pipelines.js
--- a/plugins/codex-storyboard/mcp/pipelines.js
+++ b/plugins/codex-storyboard/mcp/pipelines.js
@@ -71,5 +71,4 @@ export function clearCache() {
   cache = null;
 }

-export { PIPELINE_TYPE_SLUGS };
```

### C.2 patch_rewriter.mjs 诊断结果

**首次运行**（input patch）：

```json
{
  "rewriters_applied": ["B-3"],
  "rewriters_skipped": ["B-1", "B-2"],
  "diagnosis_original": {
    "hasDiffGitHeader": true,
    "hasAtAtRanges": true,
    "hasTrailingNewline": false,
    "hasMinusPlus": true,
    "fileCount": 1
  },
  "diagnosis": {
    "hasDiffGitHeader": true,
    "hasAtAtRanges": true,
    "hasTrailingNewline": true,
    "hasMinusPlus": true,
    "fileCount": 1
  },
  "git_apply_check_passed": false,
  "git_apply_check_stderr": "error: corrupt patch at line 9",
  "exit_code": 2
}
```

**触发 B-3**（trailing newline 修复）— 正确捕获并修复。

### C.3 集成测试发现（重要！）

`git apply --check` 仍然失败，但**不是因为 patch 内容错误** — 原因是：
1. **Sandbox 文件没有 trailing newline**（line 75 EOF 处直接是 `};`，无 `\n`）
2. patch 中的 hunk header `@@ -71,5 +71,4 @@` 计入了 trailing newline 的偏移，与实际文件 EOF 标记不匹配

**修复方案**：先用 `echo "" >>` 给文件添加 trailing newline，再 `git apply --recount`（git 自动重算 hunk 偏移）。

**这暴露了 patch_rewriter.mjs v1.0.0 的一个空白**：未检测 "no-trailing-newline-in-target-file" 这种源文件形态异常。建议 v1.1.0 增加 B-4 rewriter：检测目标文件 EOF 形态并提示。

### C.4 最终 git apply 结果

```bash
$ cd sandbox
$ echo "" >> plugins/codex-storyboard/mcp/pipelines.js  # 补 trailing newline
$ git apply --recount fix-bug-75.fixed.patch
EXIT=0  # 成功
```

---

## D. 验证

### D.1 ESM 加载测试

**修复前**：
```
$ node -e "import('./plugins/codex-storyboard/mcp/pipelines.js')..."
FAILED: Duplicate export of 'PIPELINE_TYPE_SLUGS'
Exit code: 1
```

**修复后**：
```
$ node -e "import('./plugins/codex-storyboard/mcp/pipelines.js')..."
Loaded: [
  'PIPELINE_TYPE_SLUGS',
  'clearCache',
  'getPipeline',
  'loadPipelines',
  'parseSkillMarkdown'
]
Exit code: 0
```

### D.2 Sandbox commit hash

```
b45209c fix: 移除 pipelines.js:75 重复 export { PIPELINE_TYPE_SLUGS } (L4 bug fix)
```

### D.3 Real repo 二次确认（core_body 保护证据）

```bash
$ grep -n "export { PIPELINE_TYPE_SLUGS" "C:/Users/hp/OneDrive/240 - 项目/codex-storyboard/plugins/codex-storyboard/mcp/pipelines.js"
42:export { PIPELINE_TYPE_SLUGS };
REAL_REPO_TOUCHED=0
```

- 真实 repo 只有 **1 处** `export { PIPELINE_TYPE_SLUGS };`（line 42），无重复 — 真实文件无 bug
- 真实 repo **未被本次任务触碰**（无 git diff / 无 commit）

**注**：Task 1 R3b apply 报告描述的 "pipelines.js:75 重复 export" 是 **sandbox 独有** 现象 — R3b apply 时把 bug 复制到 sandbox 而未触动真实 repo。core_body 保护有效。

---

## E. patch_rewriter.mjs 集成测试报告

### E.1 表现

| 项目 | 结果 |
|---|---|
| Patch 诊断 | 正确识别缺少 trailing newline |
| B-3 rewriter 触发 | ✅ 成功补 trailing newline |
| B-1 / B-2 触发 | ❌ 不需要（patch 无对应损坏） |
| `git apply --check` 通过 | ❌ 失败（hunk 偏移问题，源文件 EOF 异常） |
| 最终人工干预 | `echo "" >> file` + `git apply --recount` |
| 退出码 | 0（最终）/ 2（patch_rewriter 自身） |

### E.2 触发的 rewriters

- **B-3（trailing newline 修复）**：触发 ✅
- **B-1（diff --git header 插入）**：未触发 ✅（patch 已有完整 header）
- **B-2（hunk header 插入）**：未触发 ✅（patch 已有 @@ 标记）

### E.3 发现的问题

1. **缺少 B-4 rewriter**：patch_rewriter v1.0.0 未检测"目标文件无 trailing newline"这一源文件形态异常。建议在 v1.1.0 增加 B-4 自动 `echo "" >>` 目标文件或拒绝应用并提示。
2. **`--recount` 必要**：patch hunk header 与实际文件偏移有 1 行差异时（因为 EOF 形态），需要 `git apply --recount`。patch_rewriter 未自动尝试 `--recount` 模式。

### E.4 退出码记录

- 第 1 次运行：exit=2（git apply --check 失败）
- 第 2 次运行（重新生成 patch）：exit=0（最终成功）

---

## F. 关键发现

### F.1 Bug 存在时长

- **引入**：2026-07-01 00:07:51（commit `50773e3`）
- **发现**：2026-07-01 ~00:50（Task 1 R3b apply 报告生成时）
- **修复**：2026-07-01（本次任务，commit `b45209c`）
- **存在时长**：~40 分钟（R3b apply 后立即被发现 — 算快速响应）

### F.2 引入 commit

- `50773e3` R3b Executor — `R3b: 修 pipelines.js 损坏 import + 创 evolvable_section/ 4 骨架`
- 该 commit 的 `apply-report.md` 明确说要删除 `./pipeline-parser.js` 引用并内联 8 章节解析，但**未删除**末尾的 `export { PIPELINE_TYPE_SLUGS };` re-export（属于修改动作不完整）。

### F.3 为何之前未被发现

1. **测试覆盖盲点**：
   - R3b apply 的 verification 只跑了 `node --check`（语法解析），**未跑实际 `import()`**。
   - L3 commit (4c73580) 改的是 `evolvable_section/` 和 `mcp/server.mjs`，没动 pipelines.js，无新触发。
2. **`node --check` 的盲区**：
   - `node --check` 验证**单文件**语法，但它**不解析模块图的 export 冲突**。
   - `SyntaxError: Duplicate export` 是 ESM 加载阶段错误，`--check` 不模拟这个阶段。
3. **MCP server 未实际启动**：
   - R3b apply 报告未跑 `node mcp/server.mjs`，否则会立即暴露此 bug。

### F.4 修复决策的额外验证

- 删除 line 75 后，line 9 的 `export const PIPELINE_TYPE_SLUGS = [...]` 仍正常 export（ESM 语义：const 声明 + export = named export）。
- 其他 4 个 export (`parseSkillMarkdown`, `loadPipelines`, `getPipeline`, `clearCache`) 未受影响。

---

## G. 给真实 codex-storyboard 维护者的建议

### G.1 当前真实 repo 状态

- **真实 repo 无 bug**（line 42 单个 `export { PIPELINE_TYPE_SLUGS };` 是合法的 re-export）。
- **真实 repo 不需要应用此 patch**。

### G.2 但 R3b apply 报告中描述了 line 75 bug

**这暗示**：
- 真实 repo 的 line 42 处的 `export { PIPELINE_TYPE_SLUGS };` 依赖于 `./pipeline-parser.js`（line 4 import）。
- 如果有人把 R3b 的"内联 8 章节"方案应用到真实 repo，**会重现此 bug**。

### G.3 建议的真实 repo 操作

如果想统一真实 repo 与 sandbox 的 "inlined 8 章节" 设计：

```bash
# 1. 备份
cp "C:/Users/hp/OneDrive/240 - 项目/codex-storyboard/plugins/codex-storyboard/mcp/pipelines.js" \
   "C:/Users/hp/OneDrive/240 - 项目/codex-storyboard/plugins/codex-storyboard/mcp/pipelines.js.bak"

# 2. 应用修复 patch（注意：真实 repo 文件结构与 sandbox 不同，patch 不直接适用）
#    真实 repo 是 42 行（只一个 export），无需修复。
#    如要采用 sandbox 的内联方案，需手动写新 patch：
#    - 删除 line 4 的 `import { parseSkillMarkdown, PIPELINE_TYPE_SLUGS } from "./pipeline-parser.js";`
#    - 在 line 5 之前插入 `export const PIPELINE_TYPE_SLUGS = [...]`（8 章节）
#    - 在 line 5 之前插入 `export async function parseSkillMarkdown(skillPath) {...}` 实现
#    - 删除 line 42 的 `export { PIPELINE_TYPE_SLUGS };`

# 3. 验证
cd "C:/Users/hp/OneDrive/240 - 项目/codex-storyboard"
node -e "import('./plugins/codex-storyboard/mcp/pipelines.js').then(m => console.log(Object.keys(m)))"

# 4. 提交
git add plugins/codex-storyboard/mcp/pipelines.js
git commit -m "refactor(mcp/pipelines): 内联 8 章节解析 + 删除 line 42 重复 export"
```

### G.4 注意事项

1. **真实 repo 的 `pipeline-parser.js` 文件存在**（sandbox 中不存在）— 不要盲目删除。
2. **真实 repo 没有这个 bug** — line 42 是合法的 re-export。
3. **如果想同步 sandbox 行为**，需要先评估 `pipeline-parser.js` 是否还有其他调用方，再决定是否合并。
4. **CI 应增加 ESM 加载测试**：`node -e "import('./plugins/codex-storyboard/mcp/pipelines.js')"` 应该作为 lint 步骤。

---

## H. 产出文件清单

| 文件 | 位置 | 说明 |
|---|---|---|
| Patch 文件 | `scripts/__fixtures__/patch_rewriter/fix-bug-75.patch` | unified diff 格式 |
| Sandbox commit | `b45209c` in sandbox2/codex-storyboard-r3b | 已应用并提交 |
| 修复报告（本文件） | `test-runs/pipelines-bug-fix/fix-report.md` | 完整诊断 + 修复决策 |
| 修复摘要 | `test-runs/pipelines-bug-fix/fix-summary.json` | 结构化 JSON |
| patch_rewriter 输出 | `test-runs/r3b-apply-sandbox/sandbox2/codex-storyboard-r3b/fix-bug-75.fixed.patch` | B-3 rewriter 处理后的 patch |

---

**报告生成时间**：2026-07-01
**任务执行者**：Skill Evolution Studio / 修复任务执行者
**核心结论**：Bug 已修复并验证。真实 repo 未受影响（core_body 保护有效）。patch_rewriter.mjs 表现可接受（B-3 触发正确），但 v1.0.0 缺少对 "目标文件无 trailing newline" 的检测，建议 v1.1.0 增加 B-4 rewriter。