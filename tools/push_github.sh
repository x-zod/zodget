#!/usr/bin/env bash
# 初始化 git 仓库并提交到 GitHub。
# 用法：
#   bash tools/push_github.sh                 # 初始化 + 提交（不推送）
#   bash tools/push_github.sh <repo-url>      # 初始化 + 提交 + 推送到指定仓库

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

REPO_URL="${1:-}"
COMMIT_MSG="${2:-chore: 更新站点数据快照}"

if [ ! -d .git ]; then
  echo "→ 初始化 git 仓库"
  git init -b main
fi

if [ -n "$REPO_URL" ]; then
  if git remote get-url origin >/dev/null 2>&1; then
    echo "→ 更新 origin → $REPO_URL"
    git remote set-url origin "$REPO_URL"
  else
    echo "→ 添加 origin → $REPO_URL"
    git remote add origin "$REPO_URL"
  fi
fi

echo "→ 添加文件"
git add -A

if git diff --cached --quiet; then
  echo "→ 无变更，无需提交"
else
  echo "→ 提交: $COMMIT_MSG"
  git commit -m "$COMMIT_MSG"
fi

echo
echo "→ 当前状态"
git status -sb
git log --oneline -3

if [ -n "$REPO_URL" ]; then
  echo
  echo "→ 推送到 origin main"
  git push -u origin main
  echo "✓ 推送完成"
  echo
  echo "接下来到 GitHub 仓库 Settings → Pages → Source 选 main 分支 / 根目录"
fi
