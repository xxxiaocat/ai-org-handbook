#!/usr/bin/env bash
set -euo pipefail

if [ "${1:-}" = "" ] || [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
  echo "用法: ./tools/install.sh <目标项目路径>"
  echo "说明: 安装或升级 .org/ 通用组织层与 org-* 技能；项目层文件仅在缺失时创建，不覆盖已有文件。"
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HANDBOOK_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
TARGET_RAW="$1"

if [ ! -d "$TARGET_RAW" ]; then
  echo "错误: 目标目录不存在: $TARGET_RAW" >&2
  exit 1
fi

TARGET="$(cd "$TARGET_RAW" && pwd)"
if [ "$TARGET" = "$HANDBOOK_ROOT" ]; then
  echo "错误: 目标目录不能是手册仓库自身。" >&2
  exit 1
fi

TODAY="$(date +%Y-%m-%d)"

# 1. 覆盖安装组织层 (.org/)
rm -rf "$TARGET/.org"
mkdir -p "$TARGET/.org/tools"
cp -R "$HANDBOOK_ROOT/org/"* "$TARGET/.org/"
cp "$HANDBOOK_ROOT/tools/check_org.py" "$TARGET/.org/tools/check_org.py"
chmod +x "$TARGET/.org/tools/check_org.py"

# 2. 覆盖安装 org-* 技能（不动项目其他技能）
mkdir -p "$TARGET/.agents/skills"
for skill_dir in "$HANDBOOK_ROOT/skills"/org-*; do
  [ -d "$skill_dir" ] || continue
  skill_name="$(basename "$skill_dir")"
  rm -rf "$TARGET/.agents/skills/$skill_name"
  cp -R "$skill_dir" "$TARGET/.agents/skills/$skill_name"
done

# 3. 确保任务目录结构存在
mkdir -p "$TARGET/tasks/active" "$TARGET/tasks/backlog" "$TARGET/tasks/done"

# 4. 仅在缺失时创建项目层文件
CREATED=()
SKIPPED=()

copy_if_missing() {
  local rel="$1"
  local src="$HANDBOOK_ROOT/templates/project/$rel"
  local dst="$TARGET/$rel"
  if [ -e "$dst" ]; then
    SKIPPED+=("$rel")
  else
    mkdir -p "$(dirname "$dst")"
    sed "s/YYYY-MM-DD/$TODAY/g" "$src" > "$dst"
    CREATED+=("$rel")
  fi
}

for f in PROJECT.md STATE.md ROADMAP.md DECISIONS.md tasks/TEMPLATE.md; do
  copy_if_missing "$f"
done

# 5. 处理 AGENTS.md（已有则不覆盖，仅提示）
AGENTS_NOTE=""
if [ ! -e "$TARGET/AGENTS.md" ]; then
  cp "$HANDBOOK_ROOT/templates/project/AGENTS.md" "$TARGET/AGENTS.md"
  CREATED+=("AGENTS.md")
else
  SKIPPED+=("AGENTS.md")
  if ! grep -q "\.org/CHARTER\.md" "$TARGET/AGENTS.md" 2>/dev/null; then
    AGENTS_NOTE="提示: 目标项目已有 AGENTS.md（未覆盖）。请在其中补充一行入口指引：
  先按 [.org/CHARTER.md](.org/CHARTER.md) 第 3 节读取最小上下文与 [PROJECT.md](PROJECT.md)，退出前运行 python3 .org/tools/check_org.py。"
  fi
fi

VERSION="$(tr -d '[:space:]' < "$TARGET/.org/VERSION")"
echo "✅ 已安装 AI 组织手册 v${VERSION} -> $TARGET"
echo "   已更新组织层: .org/ 及 .agents/skills/org-{onboard,report,weekly}"
if [ "${#CREATED[@]}" -gt 0 ]; then
  echo "   新建项目层文件: ${CREATED[*]}"
fi
if [ "${#SKIPPED[@]}" -gt 0 ]; then
  echo "   保留已有文件: ${SKIPPED[*]}"
fi
if [ -n "$AGENTS_NOTE" ]; then
  echo "$AGENTS_NOTE"
fi
echo ""
echo "下一步: 在该项目中对任意智能体说："
echo "  「认领外部顾问，按 org-onboard 接入本项目。」"
