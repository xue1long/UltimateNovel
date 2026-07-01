<#
.SYNOPSIS
  校验业务 Skill (codex-storyboard / ai-video-pipeline) 的 wrapper 已就位。

.DESCRIPTION
  本脚本不调用 mavis agent new,只做一件事:
  1. 检查用户全局目录 ~/.mavis/agents/<skill>/agent.md 是否存在
  2. 如果存在,打印文件大小作为健康检查
  3. 告诉用户下一步该手动做什么

  为什么不做复制?
    - wrapper 文件是用户手写的全局配置,不在本仓库里
    - 复制会引入「仓库 / 全局」两份真相,容易漂移
    - 用户决策:不调 mavis CLI

  运行策略(PowerShell 默认会拦未签名脚本):
    powershell -ExecutionPolicy Bypass -File .\scripts\deploy-business-skills.ps1
#>

#Requires -Version 5.1
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

# ─── 0. 颜色输出辅助 ────────────────────────────────────────────────
function Write-Step($msg) { Write-Host "`n▶ $msg" -ForegroundColor Cyan }
function Write-Ok($msg)   { Write-Host "  ✓ $msg" -ForegroundColor Green }
function Write-Warn($msg) { Write-Host "  ⚠ $msg" -ForegroundColor Yellow }
function Write-Err($msg)  { Write-Host "  ✗ $msg" -ForegroundColor Red }

# ─── 1. 定位 ~/.mavis/agents/ 目录 ───────────────────────────────
Write-Step "定位 ~/.mavis/agents/ 目录"

# Windows 下 $HOME 通常是 C:\Users\<user>
# 用 [Environment]::CurrentDirectory 之外的更稳:Join-Path HOME ".mavis/agents"
$agentsRoot = Join-Path $HOME ".mavis/agents"
Write-Ok "agents 根目录 = $agentsRoot"

if (-not (Test-Path -LiteralPath $agentsRoot)) {
  Write-Err "目录不存在: $agentsRoot"
  Write-Err "请先安装并初始化 mavis,然后至少手动创建一个 skill 让该目录被创建。"
  Write-Err "或者手动运行: mkdir -p ~/.mavis/agents"
  exit 1
}
Write-Ok "目录存在"

# ─── 2. 定义要校验的两个 wrapper ────────────────────────────────
$wrappers = @(
  @{ Name = "codex-storyboard"; DisplayName = "Codex 分镜台"     },
  @{ Name = "ai-video-pipeline"; DisplayName = "AI 视频流水线"   }
)

# ─── 3. 逐个校验 ───────────────────────────────────────────────
Write-Step "校验 wrapper 文件"

$missing = @()
$ready   = @()

foreach ($w in $wrappers) {
  $name  = $w.Name
  $path  = Join-Path $agentsRoot (Join-Path $name "agent.md")
  # 幂等:即使文件已存在也走同一条路径,只读不写
  if (Test-Path -LiteralPath $path) {
    $bytes = (Get-Item -LiteralPath $path).Length
    Write-Ok "$name  →  $path  ($bytes bytes)"
    $ready += [pscustomobject]@{ Name = $name; Path = $path; Bytes = $bytes }
  } else {
    Write-Warn "$name  →  缺失: $path"
    $missing += $name
  }
}

# ─── 4. 汇总 ───────────────────────────────────────────────────
Write-Step "汇总"

if ($ready.Count -gt 0) {
  Write-Ok "以下 wrapper 已就位($($ready.Count)/$($wrappers.Count)):"
  foreach ($r in $ready) {
    Write-Host "      - $($r.Path) ($($r.Bytes) bytes)" -ForegroundColor Green
  }
} else {
  Write-Err "没有任何 wrapper 就位"
}

if ($missing.Count -gt 0) {
  Write-Host ""
  Write-Warn "缺失 $($missing.Count) 个 wrapper:"
  foreach ($m in $missing) { Write-Host "      - $m" -ForegroundColor Yellow }
  Write-Host ""
  Write-Host "  修复方式:在 ~/.mavis/agents/$missing[0]/agent.md 写入对应 wrapper 内容。" -ForegroundColor Yellow
  Write-Host "  参考 templates/ 或 README 里的示例。" -ForegroundColor Yellow
}

# ─── 5. 下一步建议(永远打印,即使全失败) ────────────────────────
Write-Step "下一步建议"

Write-Host ""
Write-Host "  ⚠️  注意: 本脚本不调用 mavis agent new" -ForegroundColor Yellow
Write-Host ""
Write-Host "  如需启用这些 skill 在 mavis 中可调度, 请手动运行:" -ForegroundColor Cyan
foreach ($w in $wrappers) {
  $name = $w.Name
  $disp = $w.DisplayName
  Write-Host "    mavis agent new $name --engine opencode --display-name `"$disp`" --description `"<wrapper 里的 description>`"" -ForegroundColor Cyan
}
Write-Host ""
Write-Host "  或运行 mavis agent list 验证 5 个 skill-evolution-* agent 仍在" -ForegroundColor Cyan
Write-Host ""

# 全缺失 → 退出码 2(让 CI / 调度器能区分「全成功」与「部分缺失」)
# 全就位 → 退出码 0
# 部分缺失 → 退出码 1
if ($missing.Count -eq $wrappers.Count) { exit 2 }
if ($missing.Count -gt 0)               { exit 1 }

Write-Ok "全部就位,无需任何操作"
exit 0