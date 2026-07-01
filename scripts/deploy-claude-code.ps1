# deploy-claude-code.ps1 — Claude Code subagent 模式部署脚本（Windows PowerShell）
# 用法：powershell -ExecutionPolicy Bypass -File scripts\deploy-claude-code.ps1
$ErrorActionPreference = "Stop"

$root = (Resolve-Path "$PSScriptRoot\..").Path
Set-Location $root

Write-Host "=== Skill Evolution Studio · Claude Code 部署 ===" -ForegroundColor Cyan

# 1. 检查前置
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
  Write-Host "[ERR] python 未安装" -ForegroundColor Red
  exit 2
}

# 2. 创建目录
$dirs = @(
  ".claude/agents",
  ".workspaces/skill-evolution/tasks/archive",
  ".workspaces/skill-evolution/drafts",
  ".workspaces/skill-evolution/knowledge/cases",
  ".workspaces/skill-evolution/knowledge/graph-cache",
  ".workspaces/skill-evolution/proactivity"
)
foreach ($d in $dirs) {
  if (-not (Test-Path $d)) {
    New-Item -ItemType Directory -Force -Path $d | Out-Null
  }
}

# 3. 复制 rules.json
if (-not (Test-Path ".claude/rules.json")) {
  $mavisRules = "$HOME\.mavis\agents\skill-evolution-shared\rules.json"
  if (Test-Path $mavisRules) {
    Copy-Item $mavisRules ".claude/rules.json" -Force
    Write-Host "[OK] rules.json 已从 Mavis 全局复制" -ForegroundColor Green
  } else {
    Write-Host "[WARN] $mavisRules 不存在，跳过（请手动创建 .claude/rules.json）" -ForegroundColor Yellow
  }
}

# 4. 复制 5 个 subagent prompt
foreach ($role in @("monitor","analyzer","judge","executor","auditor")) {
  $src = "agents/skill-evolution-$role\agent.md"
  $dst = ".claude\agents\skill-evolution-$role.md"
  if ((Test-Path $src) -and (-not (Test-Path $dst))) {
    Copy-Item $src $dst -Force
    Write-Host "[OK] 已复制 $dst" -ForegroundColor Green
  }
}

# 5. 跑自检（设置 PYTHONIOENCODING=utf-8 规避 Windows GBK 编码问题）
Write-Host ""
Write-Host "=== 跑 8 个 checker 自检 ===" -ForegroundColor Cyan
$env:PYTHONIOENCODING = "utf-8"
python scripts\check_all.py --root $root
$rc = $LASTEXITCODE

if ($rc -eq 0) {
  Write-Host "✅ 部署完成 + 全部 checker 通过" -ForegroundColor Green
} else {
  Write-Host "⚠️ 部署完成但 checker 有失败" -ForegroundColor Yellow
}
exit $rc
