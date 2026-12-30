#!/usr/bin/env python3
"""通用组织手册项目检查器 v2.0.0（纯 Python 标准库，含防 AI 降智五大机器硬围栏）。"""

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
PROD_CODE_EXTS = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".vue", ".svelte", ".go", ".rs", ".java"}
NON_PROD_SEG_RE = re.compile(
    r"(?:^|/)(?:test|tests|__tests__|scripts|dist|build|node_modules|vendor|fixtures|\.org|\.agents)/|\.(?:test|spec)\.[^/]+$"
)
TEXT_CHECK_EXTS = {
    ".md", ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".vue",
    ".css", ".json", ".yaml", ".yml", ".sh", ".html",
}
BUSINESS_BINARY_EXTS = {
    ".docx", ".doc", ".pdf", ".xlsx", ".xls", ".pptx", ".ppt",
    ".zip", ".rar", ".7z", ".tar", ".gz", ".tgz", ".mp4", ".mov", ".avi",
}
BASE64_BLOB_RE = re.compile(r"[A-Za-z0-9+/]{20000,}={0,2}")
VUE_AFTER_STYLE_RE = re.compile(r"</style>\s*\n([\s\S]+)$", re.I)
VUE_VALID_BLOCK_RE = re.compile(r"^\s*(?:<!--[\s\S]*?-->\s*)*(?:<(?:template|script|style|custom|\w[\w-]*)[\s>]|$)", re.I)
SRC_POLLUTION_LOG_EXTS = {".log", ".tap"}
SRC_SCREENSHOT_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
RESIDUE_PATTERNS = [
    re.compile(r"~~.+?~~"),
    re.compile(r"已撤回"),
    re.compile(r"附：原记录"),
    re.compile(r"已于.{0,12}删除"),
]
CONFLICT_RE = re.compile(r"^(<{7}(?: |$)|={7}$|>{7} |\|{7} )", re.M)
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
TASK_TITLE_RE = re.compile(r"^#\s+([A-Za-z]+-\d+)\s*[｜|]")

ASSET_REMEDY_MSG = (
    "请将办公文档/压缩包/媒体资产移至同级仓外静态资产目录（仓内仅保留 SHA256 清单与同步脚本），严禁转 Base64 硬编码或申请豁免入仓（org-fence）"
)


class Checker:
    def __init__(
        self,
        root: Path,
        strict: bool = False,
        changed_since: str | None = None,
        max_source_lines: int | None = None,
    ) -> None:
        self.root = root.resolve()
        self.strict = strict
        self.changed_since = changed_since
        self.max_source_lines = max_source_lines or self.parse_max_source_lines()
        self.errors: list[str] = []
        self.warns: list[str] = []

    def err(self, rel: str, msg: str) -> None:
        self.errors.append(f"ERROR {rel}: {msg}")

    def warn(self, rel: str, msg: str) -> None:
        self.warns.append(f"WARN  {rel}: {msg}")

    def rel(self, p: Path) -> str:
        return p.resolve().relative_to(self.root).as_posix()

    def git_lines(self, *args: str) -> list[str] | None:
        if not (self.root / ".git").exists():
            return None
        try:
            out = subprocess.run(
                ["git", "-c", "core.quotepath=off", "-C", str(self.root), *args],
                check=True,
                capture_output=True,
                text=True,
            ).stdout
            return [line for line in out.splitlines() if line.strip()]
        except Exception:
            return None

    def parse_max_source_lines(self) -> int:
        proj = self.root / "PROJECT.md"
        if proj.is_file():
            txt = proj.read_text(encoding="utf-8", errors="replace")
            m = re.search(r"单文件源码上限[^\n]*?`?(\d{3,5})`?", txt)
            if m:
                return int(m.group(1))
        return 800

    def run(self) -> int:
        self.check_required_structure()
        active_cards = self.check_tasks_and_wip()
        self.check_state_and_docs(has_active=bool(active_cards))
        self.check_repo_hygiene()
        self.check_anti_degradation_fences()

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
        if "/tasks/done/" in f"/{rel}":
            return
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
                for line in text.splitlines()[1:22]:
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
                is_low_risk = "档位：低" in risk or "档位:低" in risk or "档位 低" in risk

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
                    ["git", "-C", str(self.root), "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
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

    def git_changed_sets(self) -> tuple[set[str], set[str], dict[str, str], set[str]]:
        if not (self.root / ".git").exists():
            return set(), set(), {}, set()
        if self.changed_since:
            st = self.git_lines("diff", "--name-status", "-M", f"{self.changed_since}...HEAD")
        else:
            st = self.git_lines("diff", "--name-status", "-M", "HEAD")
            un = self.git_lines("ls-files", "--others", "--exclude-standard") or []
            if st is not None:
                st += [f"A\t{u}" for u in un]
        if st is None:
            return set(), set(), {}, set()
        changed, added, renamed_from, new_files = set(), set(), {}, set()
        for line in st:
            parts = line.split("\t")
            code, path = parts[0], parts[-1]
            if code.startswith("D"):
                continue
            if code.startswith("R"):
                renamed_from[path] = parts[1]
                added.add(path)
                if code != "R100":
                    changed.add(path)
                continue
            changed.add(path)
            if code.startswith("A"):
                added.add(path)
                new_files.add(path)
        return changed, added, renamed_from, new_files

    def check_repo_hygiene(self) -> None:
        for f in self.list_repo_files():
            rel = self.rel(f)
            ext = f.suffix.lower()
            try:
                size = f.stat().st_size
            except OSError:
                continue

            if size > 3 * 1_048_576:
                self.err(rel, f"单文件超过 3MB 硬上限 ({size / 1_048_576:.2f} MB)：请拆分或迁入仓外资产目录（org-fence）")
            elif size > 1_048_576:
                if ext == ".html":
                    self.warn(rel, f"单文件离线 HTML 原型体积较大 ({size / 1_048_576:.2f} MB，1～3MB 放行提醒)")
                elif ext not in SOURCE_EXTS:
                    msg = f"非源码大文件 ({size / 1_048_576:.1f} MB > 1 MB)，建议移出代码库"
                    (self.err if self.strict else self.warn)(rel, msg)

            if ext in TEXT_CHECK_EXTS and size <= 3_000_000 and not rel.endswith("check_org.py"):
                txt = f.read_text(encoding="utf-8", errors="replace")
                if CONFLICT_RE.search(txt):
                    self.err(rel, "存在未解决的 Git 合并冲突标记（org-fence）")

    def check_anti_degradation_fences(self) -> None:
        changed, added, renamed_from, new_files = self.git_changed_sets()
        if not changed and not added:
            return
        base_ref = self.changed_since or "HEAD"

        # 1) 测试失败白名单（baseline-failures.txt）严禁新增豁免条目
        for rel in sorted(changed | added):
            if os.path.basename(rel) != "baseline-failures.txt":
                continue
            p = self.root / rel
            if not p.is_file():
                continue
            cur_items = {
                l.strip() for l in p.read_text(encoding="utf-8", errors="replace").splitlines()
                if l.strip() and not l.strip().startswith("#")
            }
            old_items: set[str] = set()
            if rel not in new_files:
                old_lines = self.git_lines("show", f"{base_ref}:{renamed_from.get(rel, rel)}") or []
                old_items = {l.strip() for l in old_lines if l.strip() and not l.strip().startswith("#")}
            added_exemptions = sorted(cur_items - old_items)
            if added_exemptions:
                self.err(rel, f"严禁向测试失败白名单新增豁免条目（新增 {len(added_exemptions)} 条，如 `{added_exemptions[0][:60]}`）：请真实修复回归失败（org-fence）")

        # 2) 工程与文档目录禁混入办公二进制资产 + 反 Base64 硬编码偷渡
        fixture_bins = 0
        for rel in sorted(new_files):
            ext = Path(rel).suffix.lower()
            p = self.root / rel
            if not p.is_file() or ext not in BUSINESS_BINARY_EXTS:
                continue
            in_test_dir = rel.startswith(("tests/fixtures/", "tests/evidence/"))
            if not in_test_dir:
                self.err(rel, f"工程/项目目录严禁新增办公文档或压缩媒体资产（{ext}）：{ASSET_REMEDY_MSG}")
            else:
                if p.stat().st_size > 500 * 1024:
                    self.err(rel, f"测试样本超过 500KB 上限：{ASSET_REMEDY_MSG}")
                if rel.startswith("tests/fixtures/"):
                    fixture_bins += 1
                    if fixture_bins > 5:
                        self.err(rel, f"单次新增 tests/fixtures 二进制样本超过 5 个上限：{ASSET_REMEDY_MSG}")

        for rel in sorted(changed | added):
            p = self.root / rel
            if not p.is_file() or p.name in ("package-lock.json", "pnpm-lock.yaml", "yarn.lock") or rel.endswith("check_org.py"):
                continue
            ext = p.suffix.lower()
            if ext in {".js", ".mjs", ".cjs", ".ts", ".tsx", ".py", ".json", ".vue"} and p.stat().st_size >= 20 * 1024:
                txt = p.read_text(encoding="utf-8", errors="replace")
                if BASE64_BLOB_RE.search(txt):
                    self.err(rel, f"检测到疑似将二进制转为大段 Base64 硬编码塞入源码：{ASSET_REMEDY_MSG}")

        # 3) Vue </style> 标签外游离样式拦截 & src/ 目录日志截图污染拦截
        for rel in sorted(changed | added):
            p = self.root / rel
            if not p.is_file():
                continue
            if rel.endswith(".vue"):
                txt = p.read_text(encoding="utf-8", errors="replace")
                last_close = txt.rfind("</style>")
                if last_close != -1:
                    tail = txt[last_close + len("</style>"):].strip()
                    if tail and not VUE_VALID_BLOCK_RE.match(tail):
                        self.err(rel, "Vue 组件 </style> 标签外存在游离样式或文本，会导致构建失败（org-fence）")
            if rel in added and (rel.startswith("src/") or "/src/" in rel):
                ext = p.suffix.lower()
                if ext in SRC_POLLUTION_LOG_EXTS or "/evidence/" in f"/{rel}":
                    self.err(rel, "禁止在 src/ 源码目录新增构建测试日志或 evidence 目录（请移至 tests/evidence/，org-fence）")
                elif ext in SRC_SCREENSHOT_EXTS and not ({"assets", "icons", "static"} & set(rel.split("/")[:-1])):
                    self.err(rel, "禁止在 src/ 业务组件目录散落非静态资源截图（请移至 tests/evidence/，org-fence）")

        # 4) 业务源码单文件 > max_source_lines 禁止净增长硬围栏
        for rel in sorted(changed | added):
            p = self.root / rel
            if not p.is_file() or p.suffix.lower() not in PROD_CODE_EXTS or NON_PROD_SEG_RE.search(rel):
                continue
            cur_cnt = len(p.read_text(encoding="utf-8", errors="replace").splitlines())
            if cur_cnt <= self.max_source_lines:
                continue
            if rel in new_files:
                self.err(rel, f"新建业务源码文件达 {cur_cnt} 行（超过 {self.max_source_lines} 行硬上限）：请按职责拆分子模块（org-fence）")
            else:
                old_lines = self.git_lines("show", f"{base_ref}:{renamed_from.get(rel, rel)}")
                if old_lines is not None:
                    # git_lines strips blank lines; read exact line count via git show raw
                    raw_old = subprocess.run(
                        ["git", "-c", "core.quotepath=off", "-C", str(self.root), "show", f"{base_ref}:{renamed_from.get(rel, rel)}"],
                        capture_output=True,
                        text=True,
                    )
                    if raw_old.returncode == 0:
                        old_cnt = len(raw_old.stdout.splitlines())
                        if cur_cnt > old_cnt:
                            self.err(
                                rel,
                                f"超 {self.max_source_lines} 行源码文件禁止净增长（{old_cnt} → {cur_cnt} 行，净增 +{cur_cnt - old_cnt} 行）：请拆出独立子模块（org-fence）",
                            )


def main() -> int:
    parser = argparse.ArgumentParser(description="检查项目是否符合 .org 通用组织手册规范 (v2.0.0)")
    parser.add_argument("--root", default=".", help="项目根目录（默认当前目录）")
    parser.add_argument("--strict", action="store_true", help="将非源码大文件警告升级为 ERROR")
    parser.add_argument("--changed-since", default=os.environ.get("CHECK_BASE"), help="Git 对比基线（如 origin/main）")
    parser.add_argument("--max-source-lines", type=int, default=None, help="单文件业务源码行数上限（默认读 PROJECT.md 或 800）")
    args = parser.parse_args()
    return Checker(
        Path(args.root),
        strict=args.strict,
        changed_since=args.changed_since,
        max_source_lines=args.max_source_lines,
    ).run()


if __name__ == "__main__":
    sys.exit(main())
