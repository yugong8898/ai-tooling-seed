# AI Tooling Seed v2

一个前端优先、零第三方依赖的 AI 项目配置脚手架。它先读取目标仓库中的真实配置，再安全合并 `.cursor/` 权威源，并生成 CodeBuddy、Qoder、Trae 的兼容文件与项目入口文档。

## 环境要求

- Python 3.9 或更高版本
- Git（仅用于正常项目维护，CLI 不会自动提交或推送）

## 快速开始

```bash
# 1. 只读识别项目
python3 scripts/ai_tooling.py detect /path/to/project

# 2. 预览全部文件操作，不写入
python3 scripts/ai_tooling.py init /path/to/project --dry-run

# 3. 初始化并自动合并
python3 scripts/ai_tooling.py init /path/to/project

# 4. 修改 .cursor 后刷新兼容文件
python3 scripts/ai_tooling.py generate /path/to/project

# 5. 校验完整性
python3 scripts/ai_tooling.py verify /path/to/project
```

默认使用 `frontend` profile。非前端仓库可传入 `--profile generic`，只安装通用协作能力。

## 接入新项目（通知触发）

仓库内置 `project-onboarding` 技能：你通知「接入了新项目 X」后，AI 按该技能对外部独立仓库自动跑 `detect→init→verify` 铺好四端脚手架，再做**技术栈取证**并按**必交产物清单**沉淀知识——逐项目 stack 专属文档、`.repoWiki` kb 精读卡、`context/` 三件套、有真实 SOP 时的项目专属 skill，全部登记进入口索引。**脚手架绿 ≠ 接入完成**：必交清单逐项达标才算完成，骨架与空壳不算。业务知识须逐项目读码积累，不复制其他项目结论。流程、取证步骤与完成门禁见 `.cursor/skills/project-onboarding/SKILL.md`。

## 安全模型

- `detect` 和 `verify` 始终只读。
- `init --dry-run` 展示 `CREATE / MERGE / UPDATE / UNCHANGED / CONFLICT`，不写文件。
- 正式写入前，已有文件备份到 `.ai-tooling/backups/UTC时间/`。
- README 与 AGENTS 只更新受控区块，区块外内容保持不变。
- Cursor JSON 配置按键合并，目标项目已有值优先。
- 无法安全识别的同名文件不会被覆盖。
- 重复执行 `init` 是幂等的。
- 外部系统（缺陷平台、需求库、CI、制品仓库）默认只读；改写状态或上传产物需用户明确授权。

## 权威源与生成物

只编辑 `.cursor/`：

```text
.cursor/
├── ai-tooling.json     # 项目识别结果、profile、策略
├── rules/              # 模块化规则，README.md 为逐文件索引
├── prompts/            # 技术栈与角色 Prompt
├── skills/             # 可复用技能
├── snippets/           # 代码片段（自建约定，见下）
├── context/            # 项目知识（自建约定，见下）
├── settings.json
└── extensions.json
```

运行 `generate` 后生成：

- `.codebuddy/`（实体锚点）：单文件规则聚合 `core-*.mdc` 与 `ref-*.mdc`，加上 skills、snippets、context、prompts 的渲染实体。
- `.qoder/`：rules、skills、snippets、context、prompts 全部为目录软链，指向 `.codebuddy/` 同名目录，不重复落副本。
- `.trae/rules/`：逐文件镜像全部 `.mdc` 为实体 `.md`（Trae 只识别 `.md`，且需要保留 `globs` 触发条件）；skills、snippets、context、prompts 为软链指向 `.codebuddy/`。

重复内容物理上只有一份（锚点），改 `.cursor/` 后 `generate` 刷新锚点即全端生效。生成文件带有明确标记，直接修改会被 `verify` 报告为漂移；软链缺失或指向错误报 `MISSING_LINK`/`LINK_DRIFT`。访达与解释器自动落下的 `.DS_Store`、`__pycache__` 不算漂移。

软链在 Windows 克隆需 `core.symlinks=true`，立场与退出条件见 `docs/DESIGN-DECISIONS.md` D-2。

旧版本曾把 prompts 生成到 `.md/prompts/`。该路径通常落在项目 Git 之外，clone 后成为死链，现已废弃：`verify` 遇到它会报 `DEPRECATED_GENERATED_ROOT`，请删除该目录后改用各端 `prompts/`。

## 项目入口与多工具加载

`AGENTS.md` 只读入口型工具（如 Codex）的唯一指引来源，其受控区块指向 `.cursor/ai-tooling.json` 与 `.cursor/rules/README.md`。**规则索引是硬约束**：新增 `.mdc` 未登记进索引时 `verify` 报 `RULE_INDEX_ENTRY_MISSING`，索引文件缺失报 `RULE_INDEX_MISSING`，索引登记了不存在的规则报 `RULE_INDEX_ENTRY_STALE`，因为这类工具不会自己发现规则文件。

`context/` 与 `snippets/` 不是任何工具的官方自动加载目录，属自建约定，必须被规则或技能显式引用才会生效。

## 项目识别范围

当前重点识别 React、Vue、Vite、Next.js、Umi、uni-app、Taro、Webpack、TypeScript、常见 UI/状态库和 CSS/Less/Sass。Python、Go、Java、Rust 只记录轻量项目标记，不生成重型后端规则。

CLI 不推断 CDN、接口字段、业务约定、金额工具或依赖禁升规则；这些事实需要代码、正式文档或用户确认作为证据。

## 设计与验证记录

- 与来源实践故意不一致的立场及退出条件见 `docs/DESIGN-DECISIONS.md`。
- 来源项目的历史事故与旧做法见 `docs/legacy/`。
- 架构设计和实施计划位于 `docs/superpowers/`。

## 开发与测试

```bash
python3 -m unittest discover -s tests -v
python3 scripts/ai_tooling.py generate .
python3 scripts/ai_tooling.py verify .
bash scripts/verify-rules-sync.sh .
```

`verify-rules-sync.sh` 是 `verify` 的等价入口，供提交前钩子与 CI 调用。

<!-- ai-tooling:start -->
## 本仓库 AI 工具配置

本仓库以 `.cursor/` 为唯一人工维护源，其他工具目录由生成器维护。
<!-- ai-tooling:end -->
