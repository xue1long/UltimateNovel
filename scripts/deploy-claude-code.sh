#!/usr/bin/env bash
# deploy-claude-code.sh — Claude Code subagent 模式部署脚本（POSIX）
# 用法：bash scripts/deploy-claude-code.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "=== Skill Evolution Studio · Claude Code 部署 ==="

# 1. 检查前置：Python ≥ 3.8
if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERR] python3 未安装" >&2
  exit 2
fi

# 2. 创建目录
mkdir -p .claude/agents
mkdir -p .workspaces/skill-evolution/tasks/archive
mkdir -p .workspaces/skill-evolution/drafts
mkdir -p .workspaces/skill-evolution/knowledge/cases
mkdir -p .workspaces/skill-evolution/knowledge/graph-cache
mkdir -p .workspaces/skill-evolution/proactivity

# 3. 复制 rules.json（如不存在）
if [ ! -f .claude/rules.json ]; then
  if [ -f ~/.mavis/agents/skill-evolution-shared/rules.json ]; then
    cp ~/.mavis/agents/skill-evolution-shared/rules.json .claude/rules.json
    echo "[OK] rules.json 已从 Mavis 全局复制"
  else
    echo "[WARN] ~/.mavis/.../rules.json 不存在，跳过（请手动创建 .claude/rules.json）"
  fi
fi

# 4. 复制 5 个 subagent prompt（如不存在）
for role in monitor analyzer judge executor auditor; do
  src="agents/skill-evolution-$role/agent.md"
  dst=".claude/agents/skill-evolution-$role.md"
  if [ -f "$src" ] && [ ! -f "$dst" ]; then
    cp "$src" "$dst"
    echo "[OK] 已复制 $dst（无 frontmatter，请手动加）"
  fi
done

# 5. 跑自检
echo ""
echo "=== 跑 8 个 checker 自检 ==="
python3 scripts/check_all.py --root "$ROOT"
RC=$?

echo ""
if [ $RC -eq 0 ]; then
  echo "✅ 部署完成 + 全部 checker 通过"
  exit 0
else
  echo "⚠️ 部署完成但 checker 有失败，请查看上方输出"
  exit $RC
fi
