---
name: org-fence
description: 为工程项目装配、校准或运行防 AI 降智与作弊的机器硬围栏（check_org.py）。拦截偷加测试白名单豁免、超 800 行巨石代码净增长、办公文档/大二进制或 Base64 混入源码仓、合并冲突与游离样式残留。
---

# 技能：防 AI 降智与作弊硬门禁（org-fence）

当长会话上下文磨损、换模型或赶工冲刺时，AI 智能体极易出现四类降智与作弊行为：**往测试失败白名单塞豁免消音过关、往几千行巨石文件继续堆代码、把办公文档/压缩包或大段 Base64 直接塞进源码仓、遗留合并冲突标记或前端游离样式**。本技能通过 `python3 .org/tools/check_org.py` 将口头规范转化为零妥协机器门禁。

## 1. 五大通用机器硬围栏（`check_org.py` 默认生效）

| 围栏项 | 拦截规则（`ERROR` 阻断合并） | 正确工程处置路径 |
|---|---|---|
| **1. 防删改测试白名单作弊** | `**/baseline-failures.txt` 较对比基线新增任何非注释豁免条目即 `ERROR`（只降不升） | 真实修绿回归失败，严禁加白名单消音 |
| **2. 防超长巨石源码继续膨胀** | 业务源码单文件默认上限 `800` 行（可通过 `--max-source-lines` 或 `PROJECT.md` 配置）：新建 `> 800` 行或存量 `> 800` 行文件较基线净增行数即 `ERROR` | 只准拆分子模块或净减少行数，老文件仅做 1～3 行挂载 |
| **3. 工程源码与业务文档资产物理分离** | 除 `tests/fixtures/` 与 `tests/evidence/`（限 `≤ 5` 个、`≤ 500KB` 样本）外，新增任何 `.docx/.doc/.pdf/.xlsx/.pptx/.zip/.rar/.7z/.mp4/.mov` 业务资产即 `ERROR`；将二进制转大段 Base64 硬编码塞入源码同样 `ERROR` | 原件放同级仓外静态资产库 `<project>-assets/`（服务端静态挂载），仓内仅存轻量 `SHA256` 元数据清单与幂等同步脚本；**严禁向总控甩锅申请豁免** |
| **4. 单文件三级体积门禁** | 任意单文件 `> 3MB` 硬拦截 `ERROR`；单文件离线高保真 `.html` 原型 `1MB～3MB` 仅 `WARN` 放行 | 保持高保真原型单文件离线双击可看，定标后按“一端一稿”清理旧废稿 |
| **5. 低级破损与源码污染拦截** | Git 合并冲突标记（`<<<<<<<`）、`.vue` 组件 `</style>` 标签外游离样式块、`src/` 目录混入 `.log/.tap` 或非 `assets|icons` 验收截图一律 `ERROR` | 解决冲突后再提交，验收截图统一归口 `tests/evidence/` |

## 2. 标准执行与接入步骤

1. **本地提交与退出前自检**：
   ```bash
   PYTHONDONTWRITEBYTECODE=1 python3 .org/tools/check_org.py
   ```
2. **PR / CI 增量对比基线检查**：
   ```bash
   PYTHONDONTWRITEBYTECODE=1 python3 .org/tools/check_org.py --changed-since origin/main
   ```
3. **定制项目参数**：在 `PROJECT.md` 中声明 `单文件源码上限：800`（或项目特定阈值），外部顾问可在 `org-onboard` 阶段按技术栈补充项目专属静态检查钩子（如改动行 `eslint` / `ruff` 零新增 error）。
