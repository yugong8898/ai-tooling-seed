# AI Tooling Seed 开发指南

本仓库实现一个 Python 标准库 CLI。修改行为时先增加失败测试，再做最小实现；完成前运行完整测试与项目自校验。

## 关键边界

- `.cursor/` 是同步内容的唯一人工维护源。
- `.codebuddy/`、`.qoder/` 和 `.trae/` 是生成物，不直接编辑。
- 重复内容只在 `.codebuddy/` 落实体，`.qoder/` 与 `.trae/` 的 skills/snippets/context/prompts（及 `.qoder/rules`）是目录软链；改权威源后 `generate` 刷新锚点即全端生效。Windows 克隆需 `core.symlinks=true`，见 `docs/DESIGN-DECISIONS.md` D-2。
- 新增或改名 `.cursor/rules/*.mdc` 时，同步登记进 `.cursor/rules/README.md` 索引，否则只读 `AGENTS.md` 的工具（Codex 等）不会加载它，`verify` 会拦。
- 不覆盖目标项目无法识别的同名文件。
- 不把项目探测中的猜测写成事实。
- 不假设新增的配置目录会被工具自动加载；`context/`、`snippets/` 属自建约定。
- 保持 Python 3.9 兼容，不增加第三方运行时依赖。
- 与来源实践故意不一致的立场记录在 `docs/DESIGN-DECISIONS.md`，改默认行为前先更新对应条目与退出条件。

## 验证命令

```bash
python3 -m unittest discover -s tests -v
python3 scripts/ai_tooling.py generate .
python3 scripts/ai_tooling.py verify .
bash scripts/verify-rules-sync.sh .
git diff --check
```

`verify` 必须干净退出。`.DS_Store`、`__pycache__` 等平台自动落下的文件不算漂移，但也不会被当成生成物。

<!-- ai-tooling:start -->
## AI 工具协作入口

开始工作前读取 `.cursor/ai-tooling.json`，再按 `.cursor/rules/README.md` 索引加载适用规则。Codex 等只读 AGENTS.md 的入口同样走该索引。`.codebuddy/`、`.qoder/`、`.trae/` 为生成物，不得直接编辑。
<!-- ai-tooling:end -->
