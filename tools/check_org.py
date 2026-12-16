#!/usr/bin/env python3
"""通用组织手册项目检查器（纯 Python 标准库，跨项目复用）。"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import subprocess
import sys
from pathlib import Path

VALID_STATUSES = {
    "Ready",
    "Running",
    "Blocked",
    "Produced",
    "Verifying",
    "Rework",
    "Accepted",
    "Cancelled",
    "Superseded",
}
DONE_STATUSES = {"Accepted", "Cancelled", "Superseded"}
REQUIRED_TASK_FIELDS = [
    "状态",
    "状态说明",
    "类型",
    "任务拥有者",
    "主责角色",
    "当前执行者",
    "业务验收",
    "风险标记",
]
FORBIDDEN_ACTOR_TOKENS = ("本会话", "Claude", "GPT", "Gemini", "Codex", "Kimi", "AGY", "Cursor")
SOURCE_EXTS = {
    ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".vue", ".svelte",
    ".css", ".scss", ".html", ".md", ".json", ".yaml", ".yml", ".toml", ".sh",
    ".sql", ".go", ".rs", ".java", ".kt", ".swift",
}
TEXT_CHECK_EXTS = {
    ".md", ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".vue",
    ".css", ".json", ".yaml", ".yml", ".sh",
}
RESIDUE_PATTERNS = [
    re.compile(r"~~.+?~~"),
    re.compile(r"已撤回"),
    re.compile(r"附：原记录"),
    re.compile(r"已于.{0,12}删除"),
]
CONFLICT_RE = re.compile(r"^(<{7} |={7}$|>{7} )", re.M)
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
TASK_TITLE_RE = re.compile(r"^#\s+([A-Za-z]+-\d+)\s*[｜|]")


class Checker:
    def __init__(self, root: Path, strict: bool = False) -> None:
        self.root = root.resolve()
        self.strict = strict
        self.errors: list[str] = []
        self.warns: list[str] = []

    def err(self, rel: str, msg: str) -> None:
        self.errors.append(f"ERROR {rel}: {msg}")

    def warn(self, rel: str, msg: str) -> None:
        self.warns.append(f"WARN  {rel}: {msg}")

    def rel(self, p: Path) -> str:
        return p.resolve().relative_to(self.root).as_posix()

    def run(self) -> int:
        self.check_required_structure()
        active_cards = self.check_tasks_and_wip()
        self.check_state_and_docs(has_active=bool(active_cards))
        self.check_repo_hygiene()

        for line in self.errors:
            print(line)
        for line in self.warns:
            print(line)
        print(f"汇总：{len(self.errors)} ERROR，{len(self.warns)} WARN")
        return 1 if self.errors else 0

    def is_light_profile(self) -> bool:
        proj = self.root / "PROJECT.md"
        if not proj.is_file():
            return False
        txt = proj.read_text(encoding="utf-8", errors="replace")
        return bool(re.search(r"组织档位[：:]\s*`?轻量档`?", txt))

    def check_required_structure(self) -> None:
        required_files = [
            ".org/CHARTER.md",
            ".org/COMMUNICATION.md",
            ".org/OPERATING.md",
            "AGENTS.md",
            "PROJECT.md",
            "STATE.md",
            "DECISIONS.md",
        ]
        if not self.is_light_profile():
            required_files.append("ROADMAP.md")
        for rf in required_files:
            if not (self.root / rf).is_file():
                self.err(rf, "缺少必需治理文件（可运行 install.sh 补齐）")
        for td in ("tasks/active", "tasks/backlog", "tasks/done"):
            if not (self.root / td).is_dir():
                self.err(td, "缺少任务目录")

        agents = self.root / "AGENTS.md"
        if agents.is_file():
            txt = agents.read_text(encoding="utf-8", errors="replace")
            if ".org/CHARTER.md" not in txt:
                self.warn("AGENTS.md", "未引用 .org/CHARTER.md 入口，智能体可能跳过组织层规则")

    def parse_wip_limit(self) -> int:
        proj = self.root / "PROJECT.md"
        if not proj.is_file():
            return 8
        txt = proj.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"在制品上限[^\n]*?`?(\d+)`?", txt)
        return int(m.group(1)) if m else 8

    @staticmethod
    def extract_section(text: str, heading_prefix: str) -> str | None:
        lines = text.splitlines()
        start = None
        for i, line in enumerate(lines):
            if line.startswith("## ") and heading_prefix in line:
                start = i + 1
                break
        if start is None:
            return None
        out: list[str] = []
        for line in lines[start:]:
            if line.startswith("## "):
                break
            out.append(line)
        return "\n".join(out)

    def check_markdown_links(self, md_path: Path, text: str) -> None:
        rel = self.rel(md_path)
        clean = re.sub(r"```.*?```", "", text, flags=re.S)
        for raw_target in LINK_RE.findall(clean):
            target = raw_target.strip().split()[0]
            if target.startswith(("http://", "https://", "mailto:", "#", "file://", "conversation://")):
                continue
            path_part = target.split("#", 1)[0]
            if not path_part or "<" in path_part or ">" in path_part:
                continue
            resolved = (md_path.parent / path_part).resolve()
            if not resolved.exists():
                self.err(rel, f"失效相对链接 -> {raw_target}")

    def check_tasks_and_wip(self) -> list[Path]:
        seen_ids: dict[str, str] = {}
        active_cards: list[Path] = []
        wip_count = 0

        for bucket in ("active", "backlog", "done"):
            bdir = self.root / "tasks" / bucket
            if not bdir.is_dir():
                continue
            for card in sorted(bdir.glob("*.md")):
                if card.name in ("TEMPLATE.md", "README.md"):
                    continue
                rel = self.rel(card)
                text = card.read_text(encoding="utf-8", errors="replace")
                self.check_markdown_links(card, text)

                first_line = text.splitlines()[0] if text.splitlines() else ""
                m = TASK_TITLE_RE.match(first_line)
                if not m:
                    self.err(rel, "首行标题须为 `# <卡号>｜<标题>`（如 `# TASK-001｜...`）")
                else:
                    tid = m.group(1).upper()
                    if tid in seen_ids:
                        self.err(rel, f"任务编号重复：{tid} 已存在于 {seen_ids[tid]}")
                    else:
                        seen_ids[tid] = rel

                fields: dict[str, str] = {}
                for line in text.splitlines()[1:20]:
                    if line.startswith("## "):
                        break
                    fm = re.match(r"^([^：:\s]+)[：:]\s*(.*)$", line.strip())
                    if fm:
                        fields[fm.group(1)] = fm.group(2).strip()

                for rf in REQUIRED_TASK_FIELDS:
                    if not fields.get(rf):
                        self.err(rel, f"缺少必填头字段：{rf}")

                status = fields.get("状态", "")
                if status and status not in VALID_STATUSES:
                    self.err(rel, f"非法状态枚举 `{status}`")

                actor = fields.get("当前执行者", "")
                for tok in FORBIDDEN_ACTOR_TOKENS:
                    if tok.lower() in actor.lower():
                        self.err(rel, f"`当前执行者` 只写角色名，不得写会话或模型名（命中 `{tok}`）")

                card_type = fields.get("类型", "")
                risk = fields.get("风险标记", "")
                is_low_risk = "档位：低" in risk or "档位:低" in risk

                if bucket == "active":
                    active_cards.append(card)
                    if status in DONE_STATUSES:
                        self.err(rel, f"状态为 `{status}` 的已关闭卡须移入 `tasks/done/`")
                    if card_type == "交付" and status in {"Produced", "Verifying"}:
                        wip_count += 1
                elif bucket == "backlog":
                    if status not in {"Ready", "Blocked"}:
                        self.err(rel, f"`tasks/backlog/` 仅允许 Ready 或 Blocked，当前为 `{status}`")
                elif bucket == "done":
                    if status not in DONE_STATUSES:
                        self.err(rel, f"`tasks/done/` 仅允许已关闭状态，当前为 `{status}`")
                    if self.extract_section(text, "过程记录") is not None:
                        self.err(rel, "关闭的任务卡须删除“过程记录”节，压缩为结果摘要")
                    if len(text) > 6000:
                        self.err(rel, f"关闭的任务卡超过 6000 字符上限（当前 {len(text)}）")

                if card_type == "交付" and status in {"Running", "Produced", "Verifying", "Rework", "Accepted"}:
                    pkg = self.extract_section(text, "需求交付包")
                    if pkg is None and bucket != "done":
                        self.err(rel, "交付卡缺少 `## 需求交付包` 节")
                    elif pkg is not None and "- [ ]" in pkg:
                        self.err(rel, "进入 Running 及之后，`## 需求交付包` 不得有未勾选的 `- [ ]`")

                if card_type == "交付" and status == "Accepted" and not is_low_risk:
                    acpt = self.extract_section(text, "交付验收卡")
                    if acpt is not None:
                        if "- [ ]" in acpt:
                            self.err(rel, "Accepted 中/高风险交付卡的 `## 交付验收卡` 不得有未勾选项")
                        if "通过" not in acpt:
                            self.err(rel, "Accepted 中/高风险交付卡的验收结论须包含“通过”")

        limit = self.parse_wip_limit()
        if wip_count > limit:
            self.err("tasks/active", f"待验收在制品（Produced+Verifying={wip_count}）超过上限 {limit}，须先清验收")
        elif wip_count == limit and limit > 0:
            self.warn("tasks/active", f"待验收在制品已达上限 {wip_count}/{limit}，按规则冻结新开发")

        return active_cards

    def check_state_and_docs(self, has_active: bool) -> None:
        state = self.root / "STATE.md"
        if state.is_file():
            txt = state.read_text(encoding="utf-8", errors="replace")
            if len(txt) > 6000:
                self.err("STATE.md", f"超过 6000 字符上限（当前 {len(txt)}），须整体重写不追加流水")
            m = re.search(r"更新日期[：:]\s*(\d{4}-\d{2}-\d{2})", txt)
            if has_active:
                if not m:
                    self.warn("STATE.md", "有在途任务但未填写有效 `更新日期：YYYY-MM-DD`")
                else:
                    try:
                        updated = dt.date.fromisoformat(m.group(1))
                        age = (dt.date.today() - updated).days
                        if age > 7:
                            self.warn("STATE.md", f"有在途任务但看板已 {age} 天未更新（> 7 天）")
                    except ValueError:
                        self.warn("STATE.md", "更新日期格式非法")

        for doc_name in ("PROJECT.md", "STATE.md", "ROADMAP.md", "DECISIONS.md"):
            p = self.root / doc_name
            if not p.is_file():
                continue
            txt = p.read_text(encoding="utf-8", errors="replace")
            self.check_markdown_links(p, txt)
            for pat in RESIDUE_PATTERNS:
                if pat.search(txt):
                    self.warn(doc_name, f"存在旧痕迹（命中 `{pat.pattern}`），长期文件只保留现行版")
                    break

    def list_repo_files(self) -> list[Path]:
        if (self.root / ".git").exists():
            try:
                res = subprocess.run(
                    ["git", "-C", str(self.root), "ls-files", "-z"],
                    check=True,
                    capture_output=True,
                )
                items = [x for x in res.stdout.decode("utf-8", errors="replace").split("\0") if x]
                return [self.root / x for x in items if (self.root / x).is_file()]
            except Exception:
                pass
        out: list[Path] = []
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in {".git", "node_modules", ".venv", "dist", "build"}]
            for fn in filenames:
                out.append(Path(dirpath) / fn)
        return out

    def check_repo_hygiene(self) -> None:
        for f in self.list_repo_files():
            rel = self.rel(f)
            ext = f.suffix.lower()
            try:
                size = f.stat().st_size
            except OSError:
                continue

            if size > 1_048_576 and ext not in SOURCE_EXTS:
                msg = f"非源码大文件 ({size / 1_048_576:.1f} MB > 1 MB)，建议移出代码库"
                if self.strict:
                    self.err(rel, msg)
                else:
                    self.warn(rel, msg)

            if ext in TEXT_CHECK_EXTS and size <= 2_000_000 and not rel.endswith("check_org.py"):
                txt = f.read_text(encoding="utf-8", errors="replace")
                if CONFLICT_RE.search(txt):
                    self.err(rel, "存在未解决的 Git 合并冲突标记")


def main() -> int:
    parser = argparse.ArgumentParser(description="检查项目是否符合 .org 通用组织手册规范")
    parser.add_argument("--root", default=".", help="项目根目录（默认当前目录）")
    parser.add_argument("--strict", action="store_true", help="将大文件等警告升级为 ERROR")
    args = parser.parse_args()
    return Checker(Path(args.root), strict=args.strict).run()


if __name__ == "__main__":
    sys.exit(main())
