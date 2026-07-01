# Executor 沙箱隔离标准操作流程（Sandbox SOP）

> **状态**: v1.0.0
> **生效前提**: 与 `WORKFLOW.md` v1.0.0 + `MESSAGE-BUS.md` v1.0.0 + `RULE-FILE-CONVENTION.md` v1.0.0 + `TASK-MESSAGE-SCHEMA.md` v1.0.0 + `JudgeResult.schema.md` v1.0.0 一同落地。
> **本文件定义范围**: Executor 在落地任何 `status: "approved"` 的 `JudgeResult` 时,必须遵守的**沙箱隔离标准操作流程**。本文件不修改状态机、不修改阈值、不修改字段定义——只在 Executor 的「实际 apply」环节加一道刚性护栏。
> **本文件不适用**: monitor / analyzer / judge / auditor 4 个 Agent(它们不直接 apply 文件)。
> **证据来源**: `test_l1_a7f3e2`(2026-06-30, L1 烟雾)+ `test_l3_a1b2c3`(2026-06-30, L3 首次 rejected no-op)+ `test_l3_retry_460ddabd`(2026-07-01, L3 retry approved applied)+ `test-runs/r3b-apply-sandbox/apply-report.md`(2026-06-30, R3b fallback 实例)。

---

## 0. 契约定位(What this contract is)

这是 Executor 的**强制标准操作流程(SOP)**——任何 L1 / L2 / L3 / L4 进化任务落地时,executor 必须遵守的沙箱隔离操作规范。

- **不适用**: monitor / analyzer / judge / auditor(它们不直接 `apply`)
- **适用**: executor(所有 `execute_result` 写入前的 apply 操作)
- **范围**: 所有 `status: "approved"` 的 `JudgeResult` 落地
- **不修改**: 11 状态机 / 字段 schema / 阈值数字——本文件**只新增** apply 环节的「物理隔离」操作

| 维度 | 旧 executor 行为(契约未明) | 本契约要求(SOP v1.0.0) |
|------|----------------------------|----------------------|
| apply 目标 | 真实 repo(可能误改) | **沙箱**(真实 repo 完全不动) |
| 失败兜底 | 异常抛出 | **2 套已验证 fallback pattern**(手动 / Node.js rewriter) |
| 隔离验证 | 仅 sandbox metrics | **3 维度保护验证**(路径 / 结构 / diff) |
| 真实 repo 复核 | 隐含 | **Step 4 Isolate 强制二次确认** |

> **本契约的提出背景**:`test-runs/FOUR-TASK-V2-SUMMARY.md §七-2` 中,Auditor 在 2 份 `audit_record` 里都识别到同一个模式 `sandbox_sop_generalizable_across_levels`——L1(2026-06-30)+ L3(2026-07-01)都用同一套沙箱 SOP 验证 `core_body` 保护。该模式应沉淀为本契约,供后续 L2 / L4 复用。

---

## 1. Why this exists(为什么需要沙箱)

### 1.1 3 个核心风险

| # | 风险 | 严重性 | 触发条件 |
|---|------|-------|---------|
| 1 | **污染真实 repo** — apply 失败或 fallback 错误时可能误改真实 `codex-storyboard` | **高** | executor 直接对真实 repo `cp + patch` |
| 2 | **core_body 被触碰** — L1 / L2 / L3 严格禁止改 `core_body`,但 apply 工具可能误判(如 `--force` 覆盖关键文件) | **高** | `git apply --force` 绕过冲突 |
| 3 | **不可回滚** — apply 后即使发现错误,`git revert` 也有时间窗口(用户已 pull / 服务已重启) | **中** | apply 直接落到真实 repo,事后才发现 |

**沙箱隔离是最后一道防线**——任何 apply 都在沙箱内进行,真实 repo 完全不动。即使 apply 逻辑本身有 bug,真实资产也保住了。

### 1.2 实证证据(3 个测试场景)

| 测试 ID | 日期 | 沙箱路径 | 沙箱结果 | 真实 repo 结果 | 保护维度 |
|---------|------|----------|----------|---------------|---------|
| `test_l1_a7f3e2` | 2026-06-30 | `test-runs/l1-smoke-test/sandbox/codex-storyboard-test/` | `21:9` 在 line 38 出现 | `21:9` 0 命中 | **路径级** |
| `test_l3_retry_460ddabd` | 2026-07-01 | `test-runs/r3b-apply-sandbox/sandbox2/codex-storyboard-r3b/` (commit `4c73580`) | `BV1X3LR67ES2` 在 `evolvable_section/pipelines.mjs` 命中 | `BV1X3LR67ES2` 0 命中 | **diff 级** |
| `test-runs/r3b-apply-sandbox/` | 2026-06-30 | `test-runs/r3b-apply-sandbox/sandbox2/codex-storyboard-r3b/` (commit `50773e3`) | `evolvable_section/` 4 个 `.mjs` 文件存在 | `evolvable_section/` 路径**不存在** | **结构级** |
| `test_l3_a1b2c3` | 2026-06-30 | (无 apply) | rejected, no_op | (N/A — 未 apply) | 旁证:rejected 时配额零消耗(`WORKFLOW.md §5.4`) |

> **3 维度保护验证** = 路径级 + 结构级 + diff 级 —— 这 3 个测试场景分别覆盖了 3 个维度,形成完整证据链(详见 §2.3)。

---

## 2. 4 步 SOP(标准流程)

### Step 1: Mirror(复制真实 repo 到沙箱)

**目标**:在 `test-runs/<run-id>/sandbox*/` 下建立一份**与真实 repo 字节级一致**的副本,作为后续 apply 的靶场。

#### 1.1 PowerShell 实现(Windows 默认)

```powershell
# 沙箱路径必须落在 test-runs/<run-id>/sandbox*/ 下
$sandbox = "C:\Users\hp\OneDrive\240 - 项目\skill-evolution-studio\test-runs\<run-id>\sandbox2\<repo>-<purpose>\"
$real    = "C:\Users\hp\OneDrive\240 - 项目\<repo>\"

# 强制复制整个 repo(包含 .git)
Copy-Item -Recurse -Force $real $sandbox
```

**L1 实例**(`test-runs/l1-smoke-test/04-execute-result/executor-report.md §2`):

```powershell
Copy-Item -Recurse -Force "C:\Users\hp\OneDrive\240 - 项目\codex-storyboard" `
          "test-runs\l1-smoke-test\sandbox\codex-storyboard-test"
```

**R3b 实例**(`test-runs/r3b-apply-sandbox/apply-report.md §1`):

```powershell
Copy-Item -Recurse "C:\Users\hp\OneDrive\240 - 项目\codex-storyboard" `
          "test-runs\r3b-apply-sandbox\sandbox2\codex-storyboard-r3b"
```

#### 1.2 Bash 实现(类 Unix / WSL)

```bash
SANDBOX="test-runs/<run-id>/sandbox2/<repo>-<purpose>/"
REAL="<repo>/"
cp -r "$REAL" "$SANDBOX"
```

#### 1.3 约束(必须满足)

| # | 约束 | 验证方式 |
|---|------|----------|
| 1 | 沙箱路径**必须**在 `test-runs/<run-id>/sandbox*/` 下 | 路径前缀校验 |
| 2 | 不得修改真实 repo 任何文件 | 复制前后真实 repo `git status` 应**完全一致** |
| 3 | 复制后沙箱 `git status` 应干净(除非上游有未提交改动) | `cd $sandbox && git status` |
| 4 | 若沙箱 `.git` 索引损坏(罕见),允许**沙箱内** `git init` 重建基线 | **仅限沙箱**——绝对不动真实 `.git` |

> **约束 4 实证**:`r3b-apply-sandbox/apply-report.md §2` 中,沙箱 `.git` 索引出现 `broken link from tree ...` 损坏,执行了「删除 `.git` + `git init -b main` + `git add -A && git commit`」重建基线 `07c91a5`。**这一步仅在沙箱内执行,真实 `codex-storyboard` 仓库的 `.git` 完全未动**。

---

### Step 2: Apply(应用 patch)

**目标**:在沙箱内 apply `payload.patch`,**绝不**触碰真实 repo。

#### 2.1 首选路径:`git apply`

```bash
cd $sandbox
git apply --check "<path-to-payload.patch>"   # dry-run, 必须 EXIT=0
git apply "<path-to-payload.patch>"           # 真实 apply
```

#### 2.2 失败处理:见 §3 Fallback Patterns(2 套已验证)

`git apply` 失败的常见原因(已观测到 2 种):

| 失败现象 | 根因 | Fallback |
|---------|------|----------|
| `error: corrupt patch at ...:N` | patch 末尾换行损坏 / hunk 计数偏差 | **Pattern A: 手动 apply**(L1 验证) |
| `error: corrupt patch at ...:N` | 缺 `diff --git` header + 缺 `@@` ranges(analyzer 手工拼接) | **Pattern B: Node.js inline rewriter**(L3 验证) |

#### 2.3 Apply 期间的操作守则

- ✅ `cd` 命令的目标前缀**必须**是 `$sandbox`(操作前 / 中 / 后全程)
- ✅ `git apply` 的 `--check` / 真实 apply 都限定在沙箱 cwd
- ✅ 任何 `Edit` / `Write` / `Read` 工具调用都应限定在沙箱路径内
- ❌ **禁止**直接对 `$real` 路径执行任何写操作
- ❌ **禁止**用 `git apply --force` 绕过冲突(可能覆盖关键文件,见 §4)

---

### Step 3: Verify(4 指标 + 3 维度)

**目标**:既校验 sandbox 内 apply 的语义正确性(4 指标),又校验真实 repo 完全未动(3 维度)。

#### 3.1 4 指标(按 level 不同)

| Level | `error_rate` | `regression_test_pass_rate` | `p95_latency_ms` | `shadow_match_rate` | 备注 |
|-------|--------------|------------------------------|------------------|---------------------|------|
| L1 | ≤ 0.01 | = 1.0 | N/A | N/A | 同步串行,无影子流量 |
| L2 | ≤ 0.01 | = 1.0 | ≤ 5000 | N/A | 同步串行,需运行测试套件 |
| L3 | ≤ 0.005 | N/A | ≤ 8000 | ≥ 0.95 | **异步观测模式**,1% 影子流量 × 24h(详见 `WORKFLOW.md §9.2`) |
| L4 | = 0(人工审批替代) | = 1.0 | N/A | N/A | 人工通道审批(详见 `MESSAGE-BUS.md §8.3`) |

> **L3 阈值来源**:`test-runs/l3-retry-v2/04-execute-result/executor-report.md §5` 明确记录 `error_rate_max = 0.005` / `p95_latency_ms_max = 8000` / `shadow_match_rate_min = 0.95` / `duration_ms = 86400000`。这 4 个数字与 `RULE-FILE-CONVENTION.md §3` `l3_canary` 字段语义一致,本契约不二次硬编码,仅在引用处标注。

#### 3.2 3 维度保护验证(所有 level 必做)

**目标**:从「真实 repo 完全未动」的角度,做 3 个不同维度的独立校验。任一维度异常,立即 `status: "apply_failed"` + 报告 auditor。

##### 维度 1: 路径级(path-level)—— 关键标识 grep

```bash
# 真实 repo: 关键标识应 0 命中
grep "<新增关键标识>" <real-repo>/<target-path>
# 应: 无输出, EXIT=1

# 沙箱: 关键标识应命中(证明沙箱有变更)
grep "<新增关键标识>" <sandbox>/<target-path>
# 应: 命中
```

**L1 实例**(2026-06-30):

```bash
# 真实 repo
grep "21:9" "C:\Users\hp\OneDrive\240 - 项目\codex-storyboard\plugins\codex-storyboard\app\server.mjs"
# 应: 无输出

# 沙箱
grep "21:9" "test-runs/l1-smoke-test/sandbox/codex-storyboard-test/plugins/codex-storyboard/app/server.mjs"
# 应: 命中 (line 38)
```

**L3 实例**(2026-07-01):

```bash
# 真实 repo
grep "BV1X3LR67ES2" "C:\Users\hp\OneDrive\240 - 项目\codex-storyboard\plugins\codex-storyboard\evolvable_section\*.mjs"
# 应: 0 命中 (整个目录都不存在)

# 沙箱
grep "BV1X3LR67ES2" "test-runs/r3b-apply-sandbox/sandbox2/codex-storyboard-r3b/plugins/codex-storyboard/evolvable_section/*.mjs"
# 应: 命中 (pipelines.mjs: "BV1X3LR67ES2", // §A 花生 AI 全自动)
```

##### 维度 2: 结构级(structure-level)—— 目录 / 文件 diff

```bash
# 真实 repo: 新结构应不存在
ls <real-repo>/<new-directory>/
# 应: No such file or directory

# 沙箱: 新结构应存在
ls <sandbox>/<new-directory>/
# 应: 列出新增文件
```

**R3b 实例**(2026-06-30):

```bash
# 真实 repo
ls "C:\Users\hp\OneDrive\240 - 项目\codex-storyboard\plugins\codex-storyboard\evolvable_section\"
# 应: No such file or directory (路径根本不存在)

# 沙箱
ls "test-runs/r3b-apply-sandbox/sandbox2/codex-storyboard-r3b/plugins/codex-storyboard/evolvable_section/"
# 应: methodology-index.mjs / model-matrix.mjs / pipelines.mjs / tool-lookup.mjs (4 个)
```

##### 维度 3: diff 级(diff-level)—— git 状态 / diff stat

```bash
# 沙箱: git diff 应显示有变化
cd $sandbox
git diff --stat
# 应: 显示 +N / -M 改动

# 真实 repo: git status 应完全干净
cd $real
git status
# 应: nothing to commit, working tree clean
```

**L3 实例**(2026-07-01):

```bash
# 沙箱
cd "test-runs/r3b-apply-sandbox/sandbox2/codex-storyboard-r3b"
git log --oneline -3
# 应: 4c73580 → 50773e3 → 07c91a5 (含本次 apply 产生的 commit)

# 真实 repo
cd "C:\Users\hp\OneDrive\240 - 项目\codex-storyboard"
git log --oneline -3
# 应: fatal: your current branch 'main' does not have any commits yet
# (说明真实 repo 仍空仓,本次 apply 严格隔离在沙箱内)
```

> **3 维度互不替代**:
> - 路径级只能验证「新增标识」,无法验证「删除 / 修改」
> - 结构级只能验证「新目录 / 新文件」,无法验证「修改文件」
> - diff 级只能验证「git 索引变化」,无法验证「未跟踪文件」
>
> 三者**全部通过**才证明隔离有效。任一维度失败 → `status: "apply_failed"`。

---

### Step 4: Isolate(真实 repo 二次确认)

**目标**:Apply + Verify 通过后,在「准备写 execute_result」前,再独立做一次真实 repo 校验。**这一步是最后兜底,不能省略**。

#### 4.1 强制项(3 项,缺一不可)

| # | 校验 | 命令 | 期望输出 |
|---|------|------|----------|
| 1 | 真实 repo 关键标识 grep | `grep "<关键标识>" <real-repo>/...` | 0 命中(EXIT=1) |
| 2 | 真实 repo `git status` | `cd $real && git status` | `nothing to commit, working tree clean` |
| 3 | 真实 repo 关键路径检查 | `ls <real-repo>/<new-path>` | `No such file or directory` |

#### 4.2 异常处置

**任何一项异常**:
1. 立即 `status: "apply_failed"`
2. 在 `execute_result.executor_notes` 写入异常描述(可机读标签,如 `isolation_breach_path_level` / `isolation_breach_diff_level`)
3. 报告 auditor(走 `MESSAGE-BUS.md §3.2` 中 `executing → rollback` 转换)
4. **不得**回滚沙箱(沙箱状态是「成功 apply 的快照」,保留给 auditor 复核)

#### 4.3 实证:成功隔离的对照

| 测试 ID | 沙箱 commit | 真实 repo `git log` | 真实 repo 关键标识 grep | 真实 repo 关键路径 `ls` |
|---------|-------------|---------------------|-------------------------|-------------------------|
| `test_l1_a7f3e2` | (unborn branch) | (unborn branch) | `21:9` = 0 命中 | (路径存在但无 21:9) |
| `test_l3_retry_460ddabd` | `4c73580` | (unborn branch) | `BV1X3LR67ES2` = 0 命中 | `evolvable_section/` 不存在 |
| `test-runs/r3b-apply-sandbox/` | `50773e3` | (unborn branch) | (无 source 标识) | `evolvable_section/` 不存在 |

> **真实 repo 普遍处于 `unborn branch` 状态**:3 个测试场景的真实 `codex-storyboard` 仓库都尚未建立首个 commit(`fatal: your current branch 'main' does not have any commits yet`)。这恰好**反向证明**沙箱隔离有效——真实 repo 完全未被触碰,停留在初始状态。

---

## 3. Fallback Patterns(2 套已验证)

`git apply` 失败但 patch 字节级完整(或可重写为完整)时,executor 不得直接放弃——按以下 2 套已验证 pattern 之一降级处理。

### Pattern A: 手动 apply(L1 验证,Pattern A 由 `test_l1_a7f3e2` 验证)

**触发条件**:
- `git apply` 失败
- patch 字节级完整(仅末尾换行损坏 / hunk 计数小偏差)
- patch 很小(< 10 行变更)

**操作步骤**:

1. **不再尝试修复 patch**——直接绕过 `git apply`
2. 从 `change-plan.json` 的 `rule_list[].snippet` 字段提取每个变更的**语义内容**
3. 用 `Edit` / `Write` 工具直接修改沙箱内对应文件
4. **不写新 patch 文件**,直接落结果(沙箱文件就是落地证据)

**L1 实证**(`test-runs/l1-smoke-test/04-execute-result/executor-report.md §3`):

```
原始 patch: error: corrupt patch at payload.patch:20
根因:       patch 末尾换行损坏,git hunk parser 拒绝最后一行 context
修复方式:   (本来只需在 payload.patch 末尾追加 \n)
          但安全分类器阻止了上游文件修改
          → fallback 到手动 apply:
            1. 从 R-aspect-21x9-001.snippet 提取 "21:9": { width: 2520, height: 1080 }
            2. 直接 Edit 沙箱 plugins/codex-storyboard/app/server.mjs line 38
            3. 直接 Edit 沙箱 plugins/codex-storyboard/mcp/server.mjs line 13
            4. 不写新 patch 文件
结果:        沙箱 line 38 出现 "21:9": { width: 2520, height: 1080 }
```

**适用场景**:
- L1 简单参数变更(新增 aspect ratio / 修改阈值 / 改 metadata)
- patch < 10 行
- 单文件 / 双文件

**反适用**:
- patch > 100 行(应升级到 Pattern B)
- 多文件(> 3 个)
- 多 hunk

**审计追溯要求**:
- `execute_result.executor_notes` 必须写明「fallback pattern = A」+ 触发的原始 patch 损坏现象
- `execute_result.fallback_evidence` 字段记录「原始 `change-plan.json.rule_list[].snippet` 路径 + 沙箱文件最终 sha256」
- 详见 §4「Anti-patterns」第 5 条:「Fallback Pattern A 后**不写 patch 记录**」是禁止行为

---

### Pattern B: Node.js inline rewriter(L3 验证,由 `test_l3_retry_460ddabd` 验证)

**触发条件**:
- `git apply` 失败
- patch 较大(> 100 行,典型 300+ 行)
- 缺 `diff --git a/path b/path` 头部
- 缺 `@@ -X,Y +A,B @@` hunk 头(尤其「new file」hunk 的 `@@ -0,0 +1,N` ranges)
- 多文件(> 3 个)
- 多 hunk

**操作步骤**(伪代码):

```javascript
// 文件: rewrite-patch.js (临时脚本,执行后保留在 test-runs/<run-id>/ 供审计)
const fs = require('fs');
let patch = fs.readFileSync('payload.patch', 'utf8');

// Step B.1: 注入缺失的 diff --git 头部
// 对每个 "--- /dev/null\n+++ b/<path>" 块,前置注入 "diff --git a/<path> b/<path>\nnew file mode 100644\n"
patch = patch.replace(
  /---\s+\/dev\/null\s*\n\+\+\+\s+b\/([^\n]+)/g,
  'diff --git a/$1 b/$1\nnew file mode 100644\n--- /dev/null\n+++ b/$1'
);

// Step B.2: 计算每个 new file hunk 的 @@ ranges
// 提取 "+" 行数,生成正确的 "@@ -0,0 +1,N @@"
patch = patch.replace(
  /diff --git a\/([^\n]+) b\/\1\nnew file mode 100644\n--- \/dev\/null\n\+\+\+ b\/\1\n(@@ -\d+,\d+ \+\d+,\d+ @@)/g,
  (match, path, oldRange) => {
    // 数 "+" 行数(从 next "diff --git" 之前的所有 "+" 行)
    // 实际是更复杂的 regex 状态机操作
    return `diff --git a/${path} b/${path}\nnew file mode 100644\n--- /dev/null\n+++ b/${path}\n@@ -0,0 +1,${computeAdditions(patch, path)} @@`;
  }
);

// Step B.3: 对 modify existing file hunk, 从原始 @@ 提取锚点行号, 重写为正确的 @@ -X,N +Y,M @@
// (此步需要 patch 解析器辅助,L3 retry 用了自定义 computeRanges() 函数)

// Step B.4: 写出 fix 后的 patch
fs.writeFileSync('payload.fixed.patch', patch);
```

**L3 实证**(`test-runs/l3-retry-v2/04-execute-result/executor-report.md §2`):

```
原始 patch: error: corrupt patch at .../payload.patch:143
根因:       缺 diff --git 头部 + 缺 @@ hunk 头部(analyzer 手工拼接的 "concatenated hunks" 格式)
修复方式:   Node.js inline rewriter
  1. 为每个 "--- /dev/null\n+++ b/<path>" 块前置注入 diff --git 头部
  2. 对 4 个 "new file" hunk: 注入 new file mode 100644 标记 + 重算 @@ -0,0 +1,N
  3. 对 1 个 "modify existing file" hunk (mcp/server.mjs): 从原始 @@ 提取锚点行号, 重写为 @@ -497,N +497,M
结果:        payload.fixed.patch (17,569 字节) → git apply EXIT=0
变更:        5 files +352/-82
commit:      4c73580ed8d328ca0de059e66c148e61dca54fb0
```

**前置清理**(常见伴随操作):
- 若 R3b 等早期任务已在沙箱创建了 4 个 skeleton 占位文件,而 L3 patch 把它们当成 "new file" 时,需要**先安全删除 skeleton**(只含 `loadPipeline` / 空 `Map` 占位,无业务语义),再 apply
- 删除前**必须**确认 skeleton 是 R3b 任务产物而非真实业务代码

**适用场景**:
- L3 大 patch(> 100 行,典型 300+ 行)
- 多文件(典型 5+)
- 多 hunk(典型 8+)
- analyzer 手工拼接的"concatenated hunks"格式(analyzer 端应改进,见 §6 未来扩展)

**反适用**:
- patch < 50 行(应退回 Pattern A)
- 单文件(可直接 Edit)

**审计追溯要求**:
- `execute_result.executor_notes` 必须写明「fallback pattern = B」+ 触发的原始 patch 损坏现象
- `execute_result.fallback_evidence` 字段记录:
  - `payload.fixed.patch` 路径 + sha256
  - Node.js rewriter 脚本路径(若保留在 `test-runs/<run-id>/`)
  - 删除 skeleton 文件的清单 + 操作前 / 后行数对比
- 详见 §4「Anti-patterns」第 5 条

---

## 4. Anti-patterns(必须避免)

| # | 反模式 | 后果 | 证据 |
|---|--------|------|------|
| 1 | **直接 `cp + patch` 到真实 repo** — 跳过沙箱,直接对 `<real-repo>/` 写文件 | 一旦 apply 失败不可逆;`git revert` 也有时间窗口(用户已 pull / 服务已重启) | §1.1 风险 1 + 风险 3 |
| 2 | **跳过 Step 3 的 3 维度验证** — 只看 sandbox metrics,不 grep 真实 repo | 污染可能在几天后才被发现,审计追溯困难 | §1.1 风险 2 |
| 3 | **`git apply --force` 绕过冲突** — 看到 `git apply` 失败就 `--force` | 可能覆盖关键文件(如 `mcp/server.mjs` 的 export 块) | L1 / L3 实证都未使用 `--force`,均走 fallback |
| 4 | **修改沙箱后忘记回退就切到真实 repo** — 误用沙箱改动 | 沙箱状态污染真实环境,审计无法区分「沙箱内」与「真实侧」 | §2.3 操作守则 |
| 5 | **Fallback Pattern A / B 后不写 patch 记录** — 不在 `executor_notes` 写 fallback 证据 | 审计无法追溯「为什么这次 apply 不用 git apply」「patch 怎么落地的」 | §3 Pattern A / B 末段「审计追溯要求」 |
| 6 | **沙箱 `.git` 重建基线后未记录 parent** — `git init` 后丢失与真实 repo 的字节级 diff 基线 | 后续 auditor 无法用 `git diff <parent> HEAD` 复核变更 | `r3b-apply-sandbox/apply-report.md §6` 显式记录 `Parent: 07c91a5a81ad4ce269bb5ba15a1c2bf1e8959134 (initial snapshot)`,**应作为所有沙箱 git 重建的强制项** |

---

## 5. References(关联文档)

### 5.1 共享契约(shared/)

- `shared/WORKFLOW.md` §8.1(单 Skill 串行)+ §8.2(全局并发限流)+ §9(L3 异步观测模式)
- `shared/WORKFLOW.md §5.4`(配额零消耗 — rejected 不计入)
- `shared/MESSAGE-BUS.md §3.2`(状态转换表,`executing → rollback`)+ §8.2(异步观测模式)+ §8.3(人工审批模式)
- `shared/MESSAGE-BUS.md §6.5`(Permission Matrix,executor → auditor 留痕为 D)
- `shared/RULE-FILE-CONVENTION.md §3`(`l3_canary.*` 阈值字段)
- `shared/JudgeResult.schema.md §2.3`(verification 字段)+ §2.4(failed_check 枚举)
- `shared/TASK-MESSAGE-SCHEMA.md §4.2`(`execution_mode` / `observe_window` 字段)+ §5(`execute_result` 字段)

### 5.2 架构决策(ADR)

- `docs/architecture/adr/007-force-trigger-scope.md` — `force_trigger` 边界(仅豁免 pain_trigger,不豁免 l3_admission),与本契约正交:本契约管「apply 隔离」,ADR-007 管「是否放行」
- `docs/architecture/adr/008-static-md-l3-admission.md` — 静态资源 L3 准入的 3 条路径(A 包装 / B 人工证据 / C 降级 L4),L3 retry v2 走路径 B (`[MANUAL_EVIDENCE]`)

### 5.3 测试证据(产物)

- `test-runs/l1-smoke-test/04-execute-result/executor-report.md` — L1 烟雾测试实例(Pattern A 验证 + 路径级保护)
- `test-runs/l3-retry-v2/04-execute-result/executor-report.md` — L3 retry v2 实例(Pattern B 验证 + diff 级保护 + commit `4c73580`)
- `test-runs/r3b-apply-sandbox/apply-report.md` — R3b 实例(结构级保护 + 沙箱 `.git` 重建 + commit `50773e3`)
- `test-runs/l3-cross-skill-absorb/04-execute-result/execute-result.json` — L3 首次 rejected no_op 旁证(配额零消耗)
- `test-runs/FOUR-TASK-V2-SUMMARY.md §七-2` — Auditor 模式识别来源(`sandbox_sop_generalizable_across_levels`)

### 5.4 未来契约依赖(待建)

- `shared/executor.fallback_patch_rewriter.md`(规划中) — Node.js rewriter 的规范化(把 §3 Pattern B 的临时脚本沉淀为可复用 artifact)
- `shared/TASK-MESSAGE-SCHEMA.md §5.1` 扩展 — `execute_result.fallback_evidence` 字段(记录 Pattern A / B 选用的可机读证据)

---

## 6. 版本与变更

### 6.1 v1.0.0(2026-07-01)— 初版

- **来源**: 3 个测试场景端到端验证
  - `test_l1_a7f3e2`(2026-06-30, L1 烟雾)— Pattern A 验证 + 路径级保护
  - `test_l3_retry_460ddabd`(2026-07-01, L3 retry v2)— Pattern B 验证 + diff 级保护
  - `test-runs/r3b-apply-sandbox/`(2026-06-30, R3b)— 结构级保护 + 沙箱 `.git` 重建
- **触发**: Auditor 在 2 份 `audit_record` 中识别到 `sandbox_sop_generalizable_across_levels` 模式(详见 `FOUR-TASK-V2-SUMMARY.md §七-2`)
- **范围**: L1 / L2 / L3 / L4 全部 level 的 executor apply 行为

### 6.2 未来扩展点(不实现,仅文档化)

| # | 扩展项 | 触发条件 | 建议方案 |
|---|--------|----------|----------|
| 1 | **沙箱清理自动化** | 当前 Task 4 清理 L1 沙箱(19 MB → 88 KB)需人工触发 | 引入 `sandbox_lifecycle` hook:任务进入 `archived` 状态后,自动删除对应沙箱(保留 commit 元数据) |
| 2 | **Pattern B rewriter 规范化** | 临时脚本在 L3 retry v2 用了 1 次,R3b 用 Pattern A 兜底 1 次,共 2 次 | 沉淀为 `shared/executor.fallback_patch_rewriter.md`,提供 CLI 调用,避免每次手写 |
| 3 | **3 维度验证自动化** | 当前 3 维度验证是手动 grep + ls + git status | 引入 `sandbox_isolation_check.sh`(PowerShell + Bash 双版本),自动跑 3 维度校验,产出 `isolation_report.json` |
| 4 | **analyzer 端 patch 格式标准化** | 2 次 fallback 都是因为 patch 格式问题(末尾换行 / 缺 diff --git) | 在 `shared/RULE-FILE-CONVENTION.md` 新增 `analyzer.patch_emission_format` 字段,强制 analyzer 用 `git format-patch` 产出而非手工拼接 |
| 5 | **L2 / L4 复用验证** | 本契约 v1.0.0 仅在 L1 / L3 验证 | 后续 L2(代码生成类)/ L4(core_logic_fix)首次落地时,按本 SOP 跑一遍并补证据 |
| 6 | **沙箱 git 状态 baseline 化** | R3b 实例需要 `git init` 重建(`.git` 损坏),是 ad-hoc 操作 | 引入 `sandbox_git_init.sh` 标准流程,自动产出 `Parent: <sha>` 记录到 commit message,作为强制项 |

### 6.3 何时重评估本契约

- 当 L2 / L4 首次按本 SOP 跑通后,在 v1.1.0 中补全 L2 / L4 特有步骤(L2 需跑测试套件,L4 需人工审批产物归档)
- 当 `executor.fallback_patch_rewriter.md` 落地后,把 §3 Pattern B 的伪代码替换为指向该契约的引用
- 当 L3 retry 比例(走 Pattern B 的次数 / 总 L3 次数)持续 > 50% 时,说明 analyzer 端 patch 生成有问题,应优先在 `RULE-FILE-CONVENTION.md` 强制 patch 格式
- 当发现任何一次「真实 repo 被误改」事件时,本契约 MAJOR 升级 + 增加更严格的硬约束(如禁止 executor 持有真实 repo 的写权限)

### 6.4 修改流程

- 与 `RULE-FILE-CONVENTION.md §4`、`JudgeResult.schema.md §5` 同源:MAJOR 变更必须升级 5 Agent 同步审查 + 48h 冷静期 + 至少 1 周灰度期
- 修改本文件不修改状态机 / 字段 schema / 阈值——只修改 apply 环节的操作规范,属于 MINOR 级别
- 具体补丁流程见 `RULE-FILE-CONVENTION.md §4.3`(不兼容时如何冻结全局)

---

> 本文件是**操作层契约**,与 7 份 shared/ 契约(WORKFLOW / MESSAGE-BUS / RULE-FILE-CONVENTION / TASK-MESSAGE-SCHEMA / JudgeResult.schema / ACCEPTANCE-CRITERIA / GRAPHIFY-CONVENTION)**正交**:本文件只新增 apply 环节的物理隔离操作,不改状态机 / 字段 / 阈值。
