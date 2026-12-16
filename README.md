# AI 组织手册（ai-org-handbook）

一家“人 + 多个 AI 智能体”的工程型组织怎么运转：谁负责什么、怎么交接、对谁说什么话、做到什么程度算完、什么必须由人拍板。

- **适用**：有代码仓库的工程项目。总控（人）不一定懂技术，多个智能体在不同客户端协作。
- **跨工具**：只用纯 Markdown 和两个开放约定——项目根目录 `AGENTS.md`（入口）与 `.agents/skills/<名>/SKILL.md`（技能）。Antigravity、Cursor、Codex、Claude Code、Gemini CLI、Kimi CLI 等能读仓库文件的工具都可使用。
- **来源**：从真实多业务线项目的治理实践中提炼，去掉了所有具体项目内容。

## 两层结构

| 层 | 内容 | 在哪 | 谁改 |
|---|---|---|---|
| **组织层** | 宪章、沟通协议、运转规则、六张角色卡、技能 | 本仓库；安装后在项目的 `.org/` 与 `.agents/skills/org-*` | 外部顾问（总控确认） |
| **项目层** | 项目是什么、人员与角色实例、代码地图、环境、行业红线、参数 | 项目仓库内：`AGENTS.md`、`PROJECT.md`、`STATE.md`、`ROADMAP.md`、`DECISIONS.md`、`tasks/` | 项目产品经理 |

组织层原样复用，项目层只写本项目特有的事。两层冲突时，项目层只能**收紧**，不能放宽组织层红线。

## 目录

| 路径 | 回答的问题 |
|---|---|
| [org/CHARTER.md](org/CHARTER.md) | 组织原则、真相源、文件类型、手册怎么改 |
| [org/COMMUNICATION.md](org/COMMUNICATION.md) | 对谁说什么话、消息标记、汇报模板 |
| [org/OPERATING.md](org/OPERATING.md) | 需求到交付、风险档位、任务卡、节奏、生产操作、Git |
| [org/roles/](org/roles/) | 六张角色卡：总控、产品经理、开发负责人、执行子代理、专业会签、外部顾问 |
| [skills/](skills/) | `org-onboard`（接入 / 整顿项目）、`org-report`（写交回与汇报）、`org-weekly`（周会口令） |
| [templates/project/](templates/project/) | 项目层文件模板 |
| [tools/](tools/) | `install.sh`（装进项目）、`check_org.py`（项目体检） |

## 接入一个项目（新项目或旧项目）

```bash
./tools/install.sh /path/to/project
```

- 复制组织层到 `<项目>/.org/`，技能到 `<项目>/.agents/skills/`；
- 项目层文件只在不存在时从模板创建，**不覆盖**已有文件；
- 已有 `AGENTS.md` 时不修改，只提示需要补的一行。

然后在该项目里对任意智能体说：**“认领外部顾问，按 org-onboard 接入本项目。”** 它会先只读体检，给总控一屏诊断，再补项目层、装检查、出整顿分派单。

## 升级

重跑 `install.sh`：覆盖 `.org/` 与 `org-*` 技能，不动项目层文件。`.org/VERSION` 记录手册版本。

## 修改本手册

见 [org/CHARTER.md](org/CHARTER.md) 第 6 节。取舍理由记在 [DECISIONS.md](DECISIONS.md)。
