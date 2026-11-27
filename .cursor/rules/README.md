# Cursor 规则索引

`.cursor/rules/` 是项目规则的唯一人工维护位置。本文件是**逐文件索引**：新增或改名规则文件时必须同步这里，否则 `verify` 会以 `RULE_INDEX_ENTRY_MISSING` 失败——只读 `AGENTS.md` 入口的工具（如 Codex）靠本索引决定加载哪些规则。

## 每次对话加载（`alwaysApply: true`）

| 文件 | 职责 |
|---|---|
| `core-project-rules.mdc` | 入口索引，指向清单与其他规则 |
| `core-general-standards.mdc` | 通用工程规范：证据、验证、授权边界、旧实现处理 |
| `core-development-workflow.mdc` | 需求拆解、契约确认、横向搜索、方案选择顺序、证据记录 |
| `core-execution-visibility.mdc` | 接单确认、完成自检、重新评估触发条件 |
| `core-comment-standards.mdc` | 注释该写什么、不该写什么、待处理标记格式 |
| `core-ai-collaboration.mdc` | 独立判断、任务边界、不确定内容不沉默执行 |

## 按描述加载（`alwaysApply: false`）

| 文件 | 触发场景 |
|---|---|
| `ref-tech-stack.mdc` | 处理代码前按目标路径定位技术栈 |
| `ref-knowledge-base.mdc` | 仓库存在知识库或长期文档时 |

## `tech-*.mdc`

只有项目确实需要按文件匹配加载时才创建（例如某框架的条件编译、样式穿透写法）。它们依赖 `globs`，无法折叠进单文件聚合产物。

## 生成规则

`generate` 后：

- `.codebuddy/`（实体锚点）的单文件规则聚合 `core-*.mdc` 与 `ref-*.mdc`，按文件名字典序确定性生成；`.qoder/rules` 软链指向它。
- `.trae/rules/` 逐文件镜像全部 `.mdc` 为实体 `.md`（Trae 只识别 `.md`，且需保留 `globs` 语义）。
- `skills/`、`snippets/`、`context/`、`prompts/` 只在 `.codebuddy/` 落实体，`.qoder/`、`.trae/` 用目录软链指向锚点，不重复落副本。

旧项目标识、占位符与未登记索引的规则文件都会被 `verify` 拦下。
