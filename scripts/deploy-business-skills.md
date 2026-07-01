# deploy-business-skills

校验业务 Skill 的 wrapper 是否在 `~/.mavis/agents/` 就位的部署脚本。

> **v1.0.0** · 2026-06-30 · 适用 skill-evolution-studio v2.x

---

## 用途

用户的两个业务 Skill:

| 名                          | 显示名         | 说明                  |
| --------------------------- | -------------- | --------------------- |
| `codex-storyboard`          | Codex 分镜台   | 视频分镜脚本生成      |
| `ai-video-pipeline`         | AI 视频流水线  | 多模型协作视频生成    |

这两个 wrapper 已经手写在用户的全局 mavis 目录里 (`~/.mavis/agents/<skill>/agent.md`)。
本脚本只做一件事:**校验它们还在不在,告诉用户文件大小,以及下一步该手动做什么**。

---

## 为什么这个脚本不调 mavis

**用户决策(2026-06-30)**: 「不使用 mavis CLI」。

技术原因:

1. **wrapper 不在仓库里** — wrapper 是用户手写的全局配置,文件位置是 `~/.mavis/agents/<skill>/agent.md`,不在本仓库 `agents/` 目录下。
2. **避免双真相源** — 如果脚本从仓库 `agents/codex-storyboard/agent.md` 复制到 `~/.mavis/agents/`,仓库一份全局一份,会自然漂移。MVP 阶段以「全局手写、脚本只校验」为单一真相。
3. **mavis CLI 在用户环境不可用/不稳定** — 用户已确认当前机器上没有可靠的 `mavis agent new` 通路,所以脚本不该假装能做。
4. **可恢复性更强** — 即便用户重新安装 mavis,只要 wrapper 文件还在,本脚本就能确认状态。

所以本脚本**只校验、不复制、不注册**。

---

## 怎么用

### PowerShell (Windows / pwsh)

```powershell
# 推荐:显式 bypass 执行策略
powershell -ExecutionPolicy Bypass -File .\scripts\deploy-business-skills.ps1

# 或者:在 PowerShell 里直接调用
& .\scripts\deploy-business-skills.ps1
```

### Bash (Linux / macOS / WSL / Git Bash)

```bash
bash ./scripts/deploy-business-skills.sh

# 或者先加可执行位
chmod +x ./scripts/deploy-business-skills.sh
./scripts/deploy-business-skills.sh
```

期望输出(全部就位时):

```
▶ 定位 ~/.mavis/agents/ 目录
  ✓ agents 根目录 = /home/user/.mavis/agents
  ✓ 目录存在

▶ 校验 wrapper 文件
  ✓ codex-storyboard  →  /home/user/.mavis/agents/codex-storyboard/agent.md  (2048 bytes)
  ✓ ai-video-pipeline →  /home/user/.mavis/agents/ai-video-pipeline/agent.md (3584 bytes)

▶ 汇总
  ✓ 以下 wrapper 已就位(2/2):
      - /home/user/.mavis/agents/codex-storyboard/agent.md (2048 bytes)
      - /home/user/.mavis/agents/ai-video-pipeline/agent.md (3584 bytes)

▶ 下一步建议
  ⚠️  注意: 本脚本不调用 mavis agent new

  如需启用这些 skill 在 mavis 中可调度, 请手动运行:
    mavis agent new codex-storyboard --engine opencode --display-name "Codex 分镜台" ...
    mavis agent new ai-video-pipeline --engine opencode --display-name "AI 视频流水线" ...

  或运行 mavis agent list 验证 5 个 skill-evolution-* agent 仍在

  ✓ 全部就位,无需任何操作
```

### 退出码

| 退出码 | 含义                  |
| ------ | --------------------- |
| `0`    | 全部 wrapper 就位     |
| `1`    | 部分缺失              |
| `2`    | 全部缺失(脚本早退)   |

CI / 调度器可以用退出码决定是否报警。

---

## 脚本做了什么 / 不做什么

| 行为                                | 做了吗 | 说明                                       |
| ----------------------------------- | ------ | ------------------------------------------ |
| 检查 `~/.mavis/agents/` 目录存在    | ✅     | 不存在则报错退出                           |
| 校验两个 wrapper 文件存在           | ✅     | 打印路径和字节数                           |
| 幂等(重复运行不报错)               | ✅     | 完全只读,无副作用                         |
| 从仓库 `agents/` 复制 wrapper       | ❌     | wrapper 不在仓库里                         |
| 调用 `mavis agent new`              | ❌     | 用户决策:不使用 mavis CLI                  |
| 调用 `mavis agent list`             | ❌     | 同上(脚本只在最后提示用户手动跑)          |
| 修改任何文件                        | ❌     | 只读检查                                   |

---

## 如果以后要自动调 mavis,怎么改

下面是一段**示意代码**,展示如果未来用户改变主意、希望脚本也调用 `mavis agent new` 时该怎么改。
不要现在就合入这段代码 —— 用户明确决定不用 mavis CLI。

### PowerShell 增量

在 `scripts/deploy-business-skills.ps1` 的「步骤 5: 下一步建议」之前插入:

```powershell
# ─── 4.5 (可选) 自动调 mavis agent new ─────────────────────────
Write-Step "自动注册到 mavis(可选)"

$mavis = Get-Command mavis -ErrorAction SilentlyContinue
if (-not $mavis) {
  Write-Warn "未检测到 mavis CLI,跳过自动注册"
} else {
  foreach ($w in $wrappers) {
    $name = $w.Name
    $disp = $w.DisplayName
    Write-Host "  → mavis agent new $name ..." -ForegroundColor Cyan
    & mavis agent new $name --engine opencode --display-name $disp --description "Auto-deployed"
    if ($LASTEXITCODE -ne 0) {
      Write-Warn "$name 注册失败(可能已存在),继续"
    } else {
      Write-Ok "$name 注册成功"
    }
  }
}
```

### Bash 增量

在 `scripts/deploy-business-skills.sh` 的「步骤 5: 下一步建议」之前插入:

```bash
# ─── 4.5 (可选) 自动调 mavis agent new ─────────────────────────
step "自动注册到 mavis(可选)"

if ! command -v mavis >/dev/null 2>&1; then
  warn "未检测到 mavis CLI,跳过自动注册"
else
  for entry in "${WRAPPERS[@]}"; do
    name="${entry%%|*}"
    disp="${entry##*|}"
    printf "  → mavis agent new %s ...\n" "${name}"
    if mavis agent new "${name}" --engine opencode --display-name "${disp}" --description "Auto-deployed"; then
      ok "${name} 注册成功"
    else
      warn "${name} 注册失败(可能已存在),继续"
    fi
  done
fi
```

---

## 常见问题 (FAQ)

### Q: 为什么不直接调 `mavis agent new`?

**A**: 用户明确决定本项目不依赖 mavis CLI。理由:

- wrapper 文件是全局手写配置,不在仓库里,脚本复制会引入「仓库 / 全局」两份真相。
- 用户当前环境下 `mavis` CLI 不稳定 / 不可用。
- 校验脚本可以独立于 mavis 跑,便于调试。

如果未来 mavis CLI 稳定了,可以参考上面的「可选增量」一节加入自动注册逻辑。

### Q: wrapper 文件是手写的吗?

**A**: 是的。两个 wrapper (`codex-storyboard/agent.md`、`ai-video-pipeline/agent.md`) 都是用户直接在 `~/.mavis/agents/<skill>/agent.md` 手写的全局配置,不在本仓库 `agents/` 目录里。

### Q: 如果想替换 wrapper 内容怎么办?

**A**: 直接编辑全局文件:

```bash
# PowerShell
notepad "$HOME\.mavis\agents\codex-storyboard\agent.md"

# Bash
$EDITOR "$HOME/.mavis/agents/codex-storyboard/agent.md"
```

然后重跑本脚本确认文件还在、字节数符合预期。

### Q: 怎么验证部署成功?

**A**: 三步:

1. 跑本脚本,确认两个 wrapper 都显示 `✓`。
2. 手动跑 `mavis agent list`,确认列表里有 7 个 agent(5 个 `skill-evolution-*` + 2 个业务 skill)。
3. 在 mavis 里实际调度一次 `codex-storyboard` 或 `ai-video-pipeline`,看是否能正常分发任务。

### Q: 脚本能反向同步 wrapper 到仓库吗?

**A**: 不能,而且设计上**不希望**。理由是「单一真相源 = 全局手写」。如果你确实想留一份历史快照,可以手动:

```bash
cp ~/.mavis/agents/codex-storyboard/agent.md ./agents/codex-storyboard/agent.md.snapshot
```

但这不应该是常态。

---

## 变更日志

### v1.0.0 (2026-06-30)

- 首次发布
- 仅校验 `~/.mavis/agents/codex-storyboard/agent.md` 与 `~/.mavis/agents/ai-video-pipeline/agent.md` 两个 wrapper 是否就位
- 不复制、不调用 mavis CLI
- 提供 PowerShell 与 Bash 两个等价实现
- 退出码: `0` 全部就位 / `1` 部分缺失 / `2` 全部缺失