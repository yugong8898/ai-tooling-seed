#!/usr/bin/env bash
# 与 `ai_tooling.py verify` 等价的提交前/CI 入口。
# 多端镜像（.codebuddy / .qoder / .trae）、规则索引完整性、生成根漂移等检查全部在 verify 内实现，
# 本脚本不再重复维护规则名清单，避免与 Python 侧分叉。

set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
TARGET="${1:-.}"

exec python3 "$SCRIPT_DIR/ai_tooling.py" verify "$TARGET"
