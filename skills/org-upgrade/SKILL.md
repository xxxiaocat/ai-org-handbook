---
name: org-upgrade
description: 检查并无痛升级当前项目的 .org 通用组织手册与 org-* 技能，绝不覆盖项目自定义的 PROJECT.md、DECISIONS.md、专属规范与任务卡。当总控说“升级组织手册”“同步最新组织规范”或检查到上游有新版本时使用。
---

# 技能：无痛升级组织手册（org-upgrade）

你以**外部顾问**（`.org/roles/consultant.md`）身份执行本技能。目标是把上游 `ai-org-handbook` 的最新组织层平滑同步到当前项目，同时 **100% 保护项目自己的规则、决策和在途工作**。

## 铁律

1. **三区隔离不可破坏**：
   - 只更新**托管区**：`.org/` 与 `.agents/skills/org-*`；
   - **严禁覆盖**项目补丁与自建规范区（`PROJECT.md`、`DECISIONS.md`、项目专属规范文档）和运行态区（`STATE.md`、`ROADMAP.md`、`tasks/`）。
2. **先出一屏升级摘要，总控确认后再动手**：不得未经确认直接拉新版本覆盖。
3. **升级后必须过门禁**：执行 `python3 .org/tools/check_org.py`，确认 `0 ERROR` 后才算升级完成。

## 三步剧本

### 第一步：检查版本与差异（只读）

1. 读取本地 `.org/VERSION` 与 `.org/UPSTREAM`（若无 `.org/UPSTREAM`，默认上游为 `https://github.com/xxxiaocat/ai-org-handbook` 或总控指定的本地/远端地址）。
2. 读取上游最新的 `org/VERSION` 与 `CHANGELOG.md` 中介于“本地版本 → 目标版本”之间的变更记录。
3. 检查本地 `PROJECT.md`、`AGENTS.md` 及在途任务卡，判断新版本是否需要给 `PROJECT.md` 补充新可选字段或适配点。
4. 用**一屏（≤ 15 行）纯人话**向总控汇报：
   - **当前版本 → 目标版本**；
   - **核心变化**（2–4 条业务与协作影响，不贴 diff 原文）；
   - **对本项目的影响**（不动任何项目自建规范与在途任务；如有需补填的 `PROJECT.md` 字段，列明建议补法）；
   - **请总控确认**：回复“确认升级”后执行。

停下等待总控确认。

### 第二步：安全升级托管区（总控确认后）

1. 通过上游 `tools/install.sh` 执行升级（本地路径或远程拉取对应 Tag/分支）：
   - 例如远端升级：`curl -fsSL https://raw.githubusercontent.com/<owner>/<repo>/<ref>/tools/install.sh | bash -s -- . --ref <ref>`
   - 或本地母版库升级：`<path-to-handbook>/tools/install.sh .`
2. 核对 `git diff`：确认只改动了 `.org/` 与 `.agents/skills/org-*`，没有意外改写 `PROJECT.md`、`STATE.md`、`DECISIONS.md`、`tasks/` 或项目自建规范。
3. 若第一步中总控一并确认了 `PROJECT.md` 的新增字段或项目规范对齐，做最小化增量补充，并在 `DECISIONS.md` 记一条本次升级记录。

### 第三步：门禁验收与交回

1. 运行 `python3 .org/tools/check_org.py`，确认 `0 ERROR`（若新版本新增规则对历史旧卡触发告警，先保留 `WARN` 或列出清理建议，不强改在途业务卡）。
2. 按 `PROJECT.md` 推送授权提交（或交由开发负责人合并）。
3. 向总控交回 3–5 行完成结论（版本号、门禁结果、是否有后续建议项）。
