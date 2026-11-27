# {{PROJECT_NAME}} 技术栈索引

项目自动探测结果记录在 `.cursor/ai-tooling.json` 的 `detected` 字段。开始修改某个包前：

1. 根据目标文件路径找到最近的 `package.json`。
2. 核对依赖版本、scripts、构建配置和实际样式文件。
3. 接入时逐项目 / 逐包建立 stack 专属文档（复制 `stack-template.md` 为明确命名的 stack 文件）并在本索引登记；这是 `project-onboarding` 阶段 4 的必交产物，不是可选项。
4. 版本禁区、CDN、接口和业务工具只有在仓库或用户信息能够证明时才记录。

单仓库项目无需伪造“子项目”；monorepo 则按包路径分别记录，禁止跨包套用规范。

## stack 专属文档登记

<!-- 接入时按项目登记，例如：`<项目目录>` → `stack-<名>.md`。未登记视为阶段 4 未完成。 -->