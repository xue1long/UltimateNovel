#!/usr/bin/env bash
# deploy-business-skills.sh
#
# 用途: 校验业务 Skill (codex-storyboard / ai-video-pipeline) 的 wrapper 已就位
#
# 本脚本不调用 mavis agent new,只做一件事:
#   1. 检查用户全局目录 ~/.mavis/agents/<skill>/agent.md 是否存在
#   2. 如果存在,打印文件大小作为健康检查
#   3. 告诉用户下一步该手动做什么
#
# 为什么不做复制?
#   - wrapper 文件是用户手写的全局配置,不在本仓库里
#   - 复制会引入「仓库 / 全局」两份真相,容易漂移
#   - 用户决策:不调 mavis CLI
#
# 兼容: Linux / macOS / WSL(Git Bash)
# 运行: bash ./scripts/deploy-business-skills.sh

set -euo pipefail

# ─── 0. 颜色输出辅助(无颜色时不打印 ANSI) ────────────────────────
if [[ -t 1 ]]; then
  C_CYAN='\033[36m'; C_GREEN='\033[32m'; C_YELLOW='\033[33m'; C_RED='\033[31m'; C_RST='\033[0m'
else
  C_CYAN=''; C_GREEN=''; C_YELLOW=''; C_RED=''; C_RST=''
fi

step() { printf "\n${C_CYAN}▶ %s${C_RST}\n" "$*"; }
ok()   { printf "  ${C_GREEN}✓ %s${C_RST}\n" "$*"; }
warn() { printf "  ${C_YELLOW}⚠ %s${C_RST}\n" "$*"; }
err()  { printf "  ${C_RED}✗ %s${C_RST}\n" "$*" >&2; }

# ─── 1. 定位 ~/.mavis/agents/ 目录 ───────────────────────────────
step "定位 ~/.mavis/agents/ 目录"

# $HOME 在所有 Unix / WSL / Git Bash 下都指向用户主目录
AGENTS_ROOT="${HOME}/.mavis/agents"
ok "agents 根目录 = ${AGENTS_ROOT}"

if [[ ! -d "${AGENTS_ROOT}" ]]; then
  err "目录不存在: ${AGENTS_ROOT}"
  err "请先安装并初始化 mavis,然后至少手动创建一个 skill 让该目录被创建。"
  err "或者手动运行: mkdir -p \"\${HOME}/.mavis/agents\""
  exit 1
fi
ok "目录存在"

# ─── 2. 定义要校验的两个 wrapper ────────────────────────────────
# 格式: "目录名|显示名"
WRAPPERS=(
  "codex-storyboard|Codex 分镜台"
  "ai-video-pipeline|AI 视频流水线"
)

# ─── 3. 逐个校验 ───────────────────────────────────────────────
step "校验 wrapper 文件"

MISSING=()
READY_NAMES=()
READY_PATHS=()
READY_BYTES=()

for entry in "${WRAPPERS[@]}"; do
  name="${entry%%|*}"
  disp="${entry##*|}"
  path="${AGENTS_ROOT}/${name}/agent.md"

  # 幂等:即使文件已存在也走同一条路径,只读不写
  if [[ -f "${path}" ]]; then
    bytes=$(wc -c < "${path}" | tr -d '[:space:]')
    ok "${name}  →  ${path}  (${bytes} bytes)"
    READY_NAMES+=("${name}")
    READY_PATHS+=("${path}")
    READY_BYTES+=("${bytes}")
  else
    warn "${name}  →  缺失: ${path}"
    MISSING+=("${name}")
  fi
done

# ─── 4. 汇总 ───────────────────────────────────────────────────
step "汇总"

READY_COUNT="${#READY_NAMES[@]}"
TOTAL="${#WRAPPERS[@]}"

if [[ "${READY_COUNT}" -gt 0 ]]; then
  ok "以下 wrapper 已就位(${READY_COUNT}/${TOTAL}):"
  for i in "${!READY_NAMES[@]}"; do
    printf "      - %s (%s bytes)\n" "${READY_PATHS[$i]}" "${READY_BYTES[$i]}"
  done
else
  err "没有任何 wrapper 就位"
fi

if [[ "${#MISSING[@]}" -gt 0 ]]; then
  printf "\n"
  warn "缺失 ${#MISSING[@]} 个 wrapper:"
  for m in "${MISSING[@]}"; do
    printf "      - %s\n" "${m}"
  done
  printf "\n"
  printf "  %s\n" "修复方式:在 \${HOME}/.mavis/agents/<name>/agent.md 写入对应 wrapper 内容。" >&2
  printf "  %s\n" "参考 templates/ 或 README 里的示例。" >&2
fi

# ─── 5. 下一步建议(永远打印,即使全失败) ────────────────────────
step "下一步建议"

printf "\n"
printf "  %s\n" "${C_YELLOW}⚠️  注意: 本脚本不调用 mavis agent new${C_RST}"
printf "\n"
printf "  %s\n" "${C_CYAN}如需启用这些 skill 在 mavis 中可调度, 请手动运行:${C_RST}"
for entry in "${WRAPPERS[@]}"; do
  name="${entry%%|*}"
  disp="${entry##*|}"
  printf "    %s\n" "${C_CYAN}mavis agent new ${name} --engine opencode --display-name \"${disp}\" --description \"<wrapper 里的 description>\"${C_RST}"
done
printf "\n"
printf "  %s\n" "${C_CYAN}或运行 mavis agent list 验证 5 个 skill-evolution-* agent 仍在${C_RST}"
printf "\n"

# ─── 6. 退出码 ─────────────────────────────────────────────────
# 全缺失 → 2
# 部分缺失 → 1
# 全就位 → 0
if [[ "${READY_COUNT}" -eq 0 ]]; then
  exit 2
elif [[ "${#MISSING[@]}" -gt 0 ]]; then
  exit 1
fi

ok "全部就位,无需任何操作"
exit 0