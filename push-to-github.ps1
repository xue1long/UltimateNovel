<#
.SYNOPSIS
  一键推送 skill-evolution-studio 到 GitHub。

.DESCRIPTION
  本脚本自动化完成以下操作：
  1. 检查 git + gh CLI 是否已安装
  2. 配置 git 身份（如未设置）
  3. git init / add / commit
  4. gh auth login（使用 Personal Access Token 模式，无浏览器）
  5. gh repo create（私有仓库）
  6. git push -u origin main

.NOTES
  需先在 https://github.com/settings/tokens 生成一个 PAT（classic），勾选 repo 权限。
  运行策略（PowerShell 默认会拦未签名脚本）：
    powershell -ExecutionPolicy Bypass -File .\push-to-github.ps1
#>

#Requires -Version 5.1
[CmdletBinding()]
param(
  [string]$RepoName = "skill-evolution-studio",
  [string]$Visibility = "private",          # private | public | internal
  [string]$CommitMessage = "feat: initial release of skill-evolution-studio (5 agents + 7 shared contracts)",
  [string]$RemoteBranch = "main"
)

$ErrorActionPreference = "Stop"
$RepoRoot = $PSScriptRoot

# ─── 0. 颜色输出辅助 ────────────────────────────────────────────────
function Write-Step($msg) { Write-Host "`n▶ $msg" -ForegroundColor Cyan }
function Write-Ok($msg)   { Write-Host "  ✓ $msg" -ForegroundColor Green }
function Write-Warn($msg) { Write-Host "  ⚠ $msg" -ForegroundColor Yellow }
function Write-Err($msg)  { Write-Host "  ✗ $msg" -ForegroundColor Red }

# ─── 1. 检查工具 ──────────────────────────────────────────────────
Write-Step "检查依赖"

$git = Get-Command git -ErrorAction SilentlyContinue
$gh  = Get-Command gh  -ErrorAction SilentlyContinue
if (-not $git) { Write-Err "git 未安装。运行: winget install Git.Git"; exit 1 }
if (-not $gh)  { Write-Err "gh 未安装。运行: winget install GitHub.cli"; exit 1 }
Write-Ok "git $($git.Version)"
Write-Ok "gh  $($($gh.Version)  )"

# ─── 2. 检查 git 身份 ─────────────────────────────────────────────
Write-Step "检查 git 身份"
$userName  = git config --global user.name
$userEmail = git config --global user.email
if (-not $userName) {
  $userName = Read-Host "  请输入 GitHub 用户名（用于 git commit）"
  git config --global user.name $userName
}
if (-not $userEmail) {
  $default = "$userName@users.noreply.github.com"
  $userEmail = Read-Host "  请输入 git commit 邮箱（直接回车用 $default）"
  if ([string]::IsNullOrWhiteSpace($userEmail)) { $userEmail = $default }
  git config --global user.email $userEmail
}
Write-Ok "user.name  = $userName"
Write-Ok "user.email = $userEmail"

# ─── 3. 切到仓库根目录 ────────────────────────────────────────────
Write-Step "切到仓库根目录"
Set-Location $RepoRoot
Write-Ok "$RepoRoot"

# ─── 4. git init（如果还没有） ────────────────────────────────────
Write-Step "初始化 git 仓库"
if (-not (Test-Path ".git")) {
  git init -b $RemoteBranch | Out-Null
  Write-Ok "git init 完成（默认分支: $RemoteBranch）"
} else {
  Write-Warn ".git 已存在，跳过 init"
}

# ─── 5. git add + commit ─────────────────────────────────────────
Write-Step "添加并提交所有文件"
git add .
$status = git status --short
if ([string]::IsNullOrWhiteSpace($status)) {
  Write-Warn "无变更需要提交"
} else {
  git commit -m $CommitMessage | Out-Null
  Write-Ok "commit 完成: $CommitMessage"
}

# ─── 6. gh 认证 ──────────────────────────────────────────────────
Write-Step "GitHub 认证（使用 Personal Access Token）"
$authStatus = gh auth status 2>&1
if ($LASTEXITCODE -eq 0) {
  Write-Ok "已登录 GitHub"
  gh auth status
} else {
  Write-Host "  请到 https://github.com/settings/tokens 生成一个 PAT（classic），勾选 repo 权限。" -ForegroundColor Yellow
  Write-Host "  生成后把 token 粘贴到下面（输入会被隐藏）：" -ForegroundColor Yellow
  $secToken = Read-Host "  GitHub PAT" -AsSecureString
  $token = [Runtime.InteropServices.Marshal]::PtrToStringAuto(
    [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secToken)
  )
  $token | gh auth login --hostname github.com --with-token | Out-Null
  if ($LASTEXITCODE -ne 0) { Write-Err "gh auth login 失败"; exit 1 }
  Write-Ok "GitHub 认证成功"
  gh auth status
}

# ─── 7. 创建 GitHub 仓库 ─────────────────────────────────────────
Write-Step "创建 GitHub 仓库（$Visibility）"
$repoExists = gh repo view "$userName/$RepoName" 2>&1 | Out-String
if ($LASTEXITCODE -eq 0) {
  Write-Warn "仓库 $userName/$RepoName 已存在，将复用"
} else {
  $desc = "5 Agent + 7 共享契约:技能自进化工作室,MAPE-K 闭环 + 三权分立 + 规则唯一源。适用 Mavis 多 Agent 编排平台。"
  gh repo create "$RepoName" --$Visibility --description $desc --source . --remote origin --push
  if ($LASTEXITCODE -ne 0) { Write-Err "gh repo create 失败"; exit 1 }
  Write-Ok "仓库已创建并推送"
  Write-Host ""
  Write-Host "  🌐 https://github.com/$userName/$RepoName" -ForegroundColor Green
  exit 0
}

# ─── 8. 配置 remote + push（复用已存在仓库的场景）────────────────
Write-Step "配置 remote + push"
$remoteUrl = "https://github.com/$userName/$RepoName.git"
$existingRemote = git remote get-url origin 2>&1
if ($LASTEXITCODE -ne 0) {
  git remote add origin $remoteUrl
  Write-Ok "remote origin 已添加: $remoteUrl"
} elseif ($existingRemote -ne $remoteUrl) {
  git remote set-url origin $remoteUrl
  Write-Ok "remote origin 已更新: $remoteUrl"
} else {
  Write-Ok "remote origin 已存在: $existingRemote"
}

Write-Step "推送到 GitHub"
git push -u origin $RemoteBranch
if ($LASTEXITCODE -ne 0) { Write-Err "push 失败"; exit 1 }
Write-Ok "push 完成"

Write-Host ""
Write-Host "  🌐 仓库地址: https://github.com/$userName/$RepoName" -ForegroundColor Green
Write-Host ""
