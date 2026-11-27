---
name: project-onboarding
description: 接入外部新项目并自动完成脚手架与知识沉淀；用户说「接入了新项目 X」「接入这个项目」「帮我把 X 接进来」时使用
---

# Project Onboarding

用户通知接入一个新项目后，按本流程把该项目从「裸仓库」推进到「四端规范生效 + AI 能读懂业务」。触发词：「接入了新项目」「接入这个项目」「帮我把 X 接进来」「onboard」。

## 边界

- 目标是**外部独立 git 仓库**：先 `git -C <path> rev-parse --show-toplevel` 确认仓库根，所有 git 与生成命令在该仓库内执行，不在 seed 仓库或父工作区代跑。
- seed 只提供通用脚手架与流程；**项目业务知识必须读真实代码沉淀**，不复制其他项目的业务结论，不跨独立仓库默认抽共享包。
- 全程遵守 `core-development-workflow`、`core-execution-visibility`、`core-ai-collaboration`：不确定项先确认、负结论附搜索式、旧逻辑注释保留、最小改动。

## 阶段

| 阶段 | 动作 | 出口条件 |
|---|---|---|
| 0 确认 | 与用户确认项目路径、名称、技术栈线索 | 路径与仓库根已核实，不确定项已列出 |
| 1 识别 | `python3 <seed>/scripts/ai_tooling.py detect <path>` | 类型/框架已识别，或待确认项已抛给用户 |
| 2 铺设 | `python3 <seed>/scripts/ai_tooling.py init <path> --project-name <名>` | `pendingQuestions` 已清空（框架/类型经用户确认），无 CONFLICT |
| 3 校验 | `python3 <seed>/scripts/ai_tooling.py verify <path>` | exit=0，四端软链与实体一致 |
| 4 沉淀 | 技术栈取证 → 按必交产物清单写 stack 文档、context、`.repoWiki`、项目 skill | 必交产物逐项达标（见下），知识基于真实引用，不留空壳、不脑补 |
| 5 复验 | `generate` 刷新四端后再 `verify`，逐项核对必交清单，出交付报告 | exit=0，字节一致，清单无缺项，未验证项如实说明 |

`<seed>` 指向 ai-tooling-seed 仓库根；阶段 1~3 是脚手架（CLI 自动），阶段 4 是知识沉淀（AI 读代码）。**脚手架绿 ≠ 接入完成**：阶段 4 必交清单未达标时，不得向用户报告「接入完成」。

## 阶段 2 的待确认门禁

`init` 对未识别类型/框架的项目会写 `pendingQuestions` 并使 `verify` 失败。**不得替用户猜测框架**：把待确认项抛给用户，确认后重跑 `init`（或按用户答复补 `package.json` 等标记）直到 `pendingQuestions` 为空。

## 技术栈取证（阶段 4 写任何知识前必做）

`detect` 只认依赖名，结论不够写知识。每个项目必须人工取证：

1. 读 `package.json` **全量**：UI 库、服务端依赖、运行时、全部 scripts；不得只看框架字段。
2. 读入口文件与路由配置（main / app / router / routes），确认路由模式、渲染组织、权限机制。
3. 看根目录结构，判定是否**全栈仓库**（根目录存在服务端入口 / controller / model 等）；前端仓库结论不得默认覆盖服务端。
4. 间接依赖须显式确认（如 react 由构建框架间接提供、运行时非 React 的类 React 体系），写入 stack 文档时附证据。
5. 负结论（「无 UI 库」「无服务端」）必须附搜索式或目录清单证据，不得凭 detect 结果或印象下结论。

## 阶段 4 必交产物清单（完成门禁）

逐项目交付，缺一不得报完成；内容深度可增量（先入口与核心模块），但**每项必须达到最低实证标准，骨架 / 空壳不算完成**：

| 产物 | 落点 | 最低标准 |
|---|---|---|
| stack 专属文档 | `.cursor/prompts/stack-<名>.md`（复制 `stack-template.md`） | 技术栈逐项附证据；命令抄自 scripts；坑点与版本禁区有来源；在 `stack-index.md` 登记 |
| kb 精读卡 | `.repoWiki/kb/<project>/README.md` | 定位 / 技术栈（实证）/ 业务模块地图 / 接口与桥接 / 构建 / 已知坑点 / 待增量精读，七段齐 |
| context 三件套 | `.cursor/context/{business-terms,api-patterns,known-pitfalls}.md` | 真实项目知识，条目带归属与证据；多项目工作区按项目分节；不重复 stack 事实 |
| 项目专属 skill | `.cursor/skills/<项目-场景>/SKILL.md` | 仅当存在代码/文档可证实的真实 SOP（发布流程、页面接入、多端构建等）时建立；无 SOP 不建空壳 |
| 导航登记 | `AGENTS.md` 按需入口、`.repoWiki/README.md`、`stack-index.md` | 上述产物全部可从入口索引到达；多项目工作区补维护 SOP 入口 |

沉淀是**增量**的：先覆盖入口与核心模块，其余模块在后续任务中逐步补全，不一次性脑补全量。每写一条都须能指向真实代码引用。一次性分析产物不进长期库；规则与坑点走 `memory-update`。

## 受控文件措辞约定（防 STALE 误报）

`verify` 会对受管生成物与 README/AGENTS 受控区块扫描来源项目标识（STALE_PROJECT_RESIDUE）。写入真实业务知识时：

- 受控文件（prompts / skills / context / rules 及其镜像、AGENTS 受控区块）用**泛称**指代来源产品（如「宿主 APP」「内容审核后台」），不写来源产品专名、域名。
- 产品专名、域名、完整业务上下文落 `.repoWiki`（不在扫描范围），受控文件以链接指向 kb 卡。
- 目标项目自身名称与子项目目录名已被守卫排除，可正常书写。

## 阶段 5 交付

- `generate <path>` 刷新锚点后 `verify <path>` 须 exit=0。
- 抽查四端字节一致（如 `wc -c` 比对 `.cursor/.codebuddy/.qoder/.trae` 同名 skill）。
- **逐项核对必交产物清单**，缺项如实列为未完成并给出补齐计划；不得以 verify 绿代替清单核对。
- 交付报告列明：已完成阶段、必交清单逐项状态、实际验证证据、未验证项及原因（如工具实际加载未冒烟）、剩余风险。不把「已生成脚手架」等同于「AI 已读懂业务」。

## 禁止

- 不在未确认框架/类型时硬塞默认值绕过 `pendingQuestions`。
- 不把其他项目的业务术语、坑点、模块结论复制到新项目。
- 不在 seed 仓库内替外部项目跑 git/生成命令。
- 不擅自 commit/push 或回写远端。
- 不以骨架文件、空目录、无证据的「无 UI / 无服务端」结论充当沉淀完成。

## 修订记录

- v1.1（2026-11）：阶段 4 升级为必交产物清单 + 完成门禁；新增技术栈取证、受控文件措辞约定两节；阶段 5 增加清单逐项核对。来源：多项目工作区接入实测复盘（知识层深度依赖用户反复催促才达标）。
- v1.0：初版（detect→init→verify + context/repoWiki 增量沉淀）。