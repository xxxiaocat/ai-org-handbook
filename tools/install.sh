#!/usr/bin/env bash
set -euo pipefail

DEFAULT_REPO="xxxiaocat/ai-org-handbook"
REPO="$DEFAULT_REPO"
REF=""
TARGET_RAW=""
FORCE_REMOTE=0

usage() {
  cat <<'EOF'
用法:
  本地安装/升级:
    ./tools/install.sh <目标项目路径>
  远程一键安装/升级（从 GitHub 拉取）:
    curl -fsSL https://raw.githubusercontent.com/xxxiaocat/ai-org-handbook/main/tools/install.sh | bash -s -- <目标项目路径> [--ref <tag|branch>] [--repo <owner/repo>]

说明:
  - 覆盖更新托管区: .org/ 及 .agents/skills/org-*
  - 绝不覆盖项目区: PROJECT.md、STATE.md、ROADMAP.md、DECISIONS.md、tasks/ 及项目自建规范（仅缺失时创建）
  - 已有 AGENTS.md 不覆盖，仅在缺少入口指引时给出提示
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    -h|--help)
      usage
      exit 0
      ;;
    --ref)
      REF="${2:-}"
      FORCE_REMOTE=1
      shift 2
      ;;
    --repo)
      REPO="${2:-}"
      FORCE_REMOTE=1
      shift 2
      ;;
    *)
      if [ -z "$TARGET_RAW" ]; then
        TARGET_RAW="$1"
      else
        echo "错误: 未识别的参数: $1" >&2
        usage >&2
        exit 1
      fi
      shift
      ;;
  esac
done

if [ -z "$TARGET_RAW" ]; then
  usage
  exit 1
fi

if [ ! -d "$TARGET_RAW" ]; then
  echo "错误: 目标目录不存在: $TARGET_RAW" >&2
  exit 1
fi

TARGET="$(cd "$TARGET_RAW" && pwd)"
TMP_DOWNLOAD=""
cleanup() {
  if [ -n "$TMP_DOWNLOAD" ] && [ -d "$TMP_DOWNLOAD" ]; then
    rm -rf "$TMP_DOWNLOAD"
  fi
}
trap cleanup EXIT

LOCAL_ROOT=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  CANDIDATE_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
  if [ -f "$CANDIDATE_ROOT/org/VERSION" ] && [ -d "$CANDIDATE_ROOT/skills" ]; then
    LOCAL_ROOT="$CANDIDATE_ROOT"
  fi
fi

if [ "$FORCE_REMOTE" -eq 0 ] && [ -n "$LOCAL_ROOT" ]; then
  HANDBOOK_ROOT="$LOCAL_ROOT"
  INSTALLED_REF="${REF:-local}"
else
  FETCH_REF="${REF:-main}"
  TMP_DOWNLOAD="$(mktemp -d)"
  TARBALL_URL="https://codeload.github.com/${REPO}/tar.gz/${FETCH_REF}"
  echo "正在从 GitHub 拉取 ${REPO}@${FETCH_REF} ..."
  curl -fsSL "$TARBALL_URL" | tar -xz -C "$TMP_DOWNLOAD"
  HANDBOOK_ROOT="$(find "$TMP_DOWNLOAD" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
  if [ -z "$HANDBOOK_ROOT" ] || [ ! -f "$HANDBOOK_ROOT/org/VERSION" ]; then
    echo "错误: 无法解析远端手册压缩包 (${TARBALL_URL})" >&2
    exit 1
  fi
  INSTALLED_REF="$FETCH_REF"
fi

if [ "$TARGET" = "$HANDBOOK_ROOT" ]; then
  echo "错误: 目标目录不能是手册仓库自身。" >&2
  exit 1
fi

TODAY="$(date +%Y-%m-%d)"

# 1. 覆盖安装托管组织层 (.org/)
rm -rf "$TARGET/.org"
mkdir -p "$TARGET/.org/tools"
cp -R "$HANDBOOK_ROOT/org/"* "$TARGET/.org/"
cp "$HANDBOOK_ROOT/tools/check_org.py" "$TARGET/.org/tools/check_org.py"
chmod +x "$TARGET/.org/tools/check_org.py"

VERSION="$(tr -d '[:space:]' < "$TARGET/.org/VERSION")"
cat > "$TARGET/.org/UPSTREAM" <<EOF
repo=https://github.com/${REPO}
ref=${INSTALLED_REF}
version=${VERSION}
installed_at=${TODAY}
EOF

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

# 4. 仅在缺失时创建项目层文件（升级绝不覆盖已有项目文件）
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

IS_LIGHT=0
if [ -f "$TARGET/PROJECT.md" ] && grep -qE "组织档位[：:]\s*\`?轻量档\`?" "$TARGET/PROJECT.md" 2>/dev/null; then
  IS_LIGHT=1
fi

for f in PROJECT.md STATE.md ROADMAP.md DECISIONS.md tasks/TEMPLATE.md; do
  if [ "$f" = "ROADMAP.md" ] && [ "$IS_LIGHT" -eq 1 ]; then
    continue
  fi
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

echo "✅ 已安装/升级 AI 组织手册 v${VERSION} -> $TARGET"
echo "   已更新托管区: .org/ 及 .agents/skills/org-{onboard,report,upgrade,weekly,fence,release,archive,cockpit}"
if [ "${#CREATED[@]}" -gt 0 ]; then
  echo "   新建项目层文件: ${CREATED[*]}"
fi
if [ "${#SKIPPED[@]}" -gt 0 ]; then
  echo "   保留已有项目文件: ${SKIPPED[*]}"
fi
if [ -n "$AGENTS_NOTE" ]; then
  echo "$AGENTS_NOTE"
fi
echo ""
echo "下一步: 在该项目中对任意智能体说："
echo "  新接入 -> 「认领外部顾问，按 org-onboard 接入本项目。」"
echo "  日常升级 -> 「认领外部顾问，按 org-upgrade 检查并升级组织手册。」"
