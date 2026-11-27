from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ai_tooling.merge import END_MARKER, START_MARKER
from ai_tooling.render import Manifest, is_generated_noise, load_manifest, render_generated_plan


WINDOWS_ILLEGAL = re.compile(r"[<>:\"\\|?*]")
GENERATOR_TOKEN = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")
PLACEHOLDER = re.compile(r"<项目名>|<proj>|<sub[^>]*>|<YYYY[^>]*>|\[占位符\]", re.I)
ALLOWED_SOURCE_TOKENS = {"PROJECT_NAME", "PROJECT_SLUG"}
STALE_PROJECT_TOKENS = ("wlyd", "bondee", "yd", "siren", "spatio")
CREDENTIAL_URL = re.compile(r"https?://[^/\s:@]+:[^@\s/]+@", re.I)
MARKDOWN_LINK = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
MANAGED_ROOTS = (
    Path(".cursor/rules"),
    Path(".cursor/prompts"),
    Path(".cursor/skills"),
    Path(".cursor/snippets"),
    Path(".cursor/context"),
    Path(".codebuddy"),
    Path(".qoder"),
    Path(".trae"),
)
GENERATED_ROOTS = (Path(".codebuddy"), Path(".qoder"), Path(".trae"))
# 旧生成根：位于项目 git 之外，clone 后成死链，只报不写。
DEPRECATED_GENERATED_ROOTS = (Path(".md/prompts"),)
RULE_INDEX = Path(".cursor/rules/README.md")
SCAN_SKIP_DIRECTORIES = {".git", ".worktrees", ".ai-tooling", "node_modules", "dist", "build", "vendor"}


@dataclass(frozen=True)
class VerificationIssue:
    code: str
    path: Path
    message: str


@dataclass(frozen=True)
class VerificationResult:
    issues: tuple[VerificationIssue, ...]

    @property
    def ok(self) -> bool:
        return not self.issues


def _stale_project_pattern(manifest: Manifest, root: Path) -> re.Pattern[str] | None:
    """旧项目标识扫描须排除目标项目自身名字的分词，否则名字含 spatio/siren 等会被误报为残留。"""
    name_tokens = set(re.split(r"[^a-z0-9]+", manifest.project_name.lower()))
    name_tokens |= set(re.split(r"[^a-z0-9]+", manifest.project_slug.lower()))
    # 工作区子项目目录名同样是合法标识，其分词也须排除，否则 spatio-*/siren-* 等真实子项目会被误报为残留。
    for child in root.iterdir():
        if child.is_dir() and (child / "package.json").is_file():
            name_tokens |= set(re.split(r"[^a-z0-9]+", child.name.lower()))
    tokens = sorted(token for token in STALE_PROJECT_TOKENS if token not in name_tokens)
    if not tokens:
        return None
    return re.compile(r"\b(?:" + "|".join(tokens) + r")\b", re.I)


def _managed_block_text(text: str) -> str:
    """取 ai-tooling 受控区块正文；README/AGENTS 区块之外是项目自有内容，不参与旧项目残留扫描。"""
    start = text.find(START_MARKER)
    end = text.find(END_MARKER)
    if start == -1 or end == -1 or end < start:
        return ""
    return text[start + len(START_MARKER) : end]


def _managed_files(root: Path) -> list[Path]:
    files: set[Path] = set()
    for relative in MANAGED_ROOTS:
        directory = root / relative
        if directory.is_dir():
            files.update(path for path in directory.rglob("*") if path.is_file() and path.name != ".DS_Store")
    for name in ("README.md", "AGENTS.md"):
        path = root / name
        if path.is_file():
            files.add(path)
    return sorted(files, key=lambda path: path.relative_to(root).as_posix())


def _text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None


def _credential_files(root: Path) -> list[Path]:
    completed = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z"],
        capture_output=True,
        check=False,
    )
    if completed.returncode == 0:
        relative_paths = [Path(value.decode("utf-8")) for value in completed.stdout.split(b"\0") if value]
        return [root / relative for relative in relative_paths if (root / relative).is_file()]
    return sorted(
        (
            path
            for path in root.rglob("*")
            if path.is_file()
            and not path.is_symlink()
            and not any(part in SCAN_SKIP_DIRECTORIES for part in path.relative_to(root).parts)
        ),
        key=lambda path: path.relative_to(root).as_posix(),
    )


def _check_links(root: Path, path: Path, text: str) -> list[VerificationIssue]:
    issues: list[VerificationIssue] = []
    for raw_target in MARKDOWN_LINK.findall(text):
        target = raw_target.strip().split("#", 1)[0]
        if not target or target.startswith(("#", "http://", "https://", "mailto:", "data:")):
            continue
        target = target.strip("<>")
        if not (path.parent / target).resolve().exists():
            issues.append(VerificationIssue("BROKEN_LINK", path.relative_to(root), f"相对链接不存在：{raw_target}"))
    return issues


def verify_project(target: Path) -> VerificationResult:
    root = target.expanduser().resolve()
    issues: list[VerificationIssue] = []
    try:
        manifest = load_manifest(root)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        return VerificationResult((VerificationIssue("MANIFEST", Path(".cursor/ai-tooling.json"), str(error)),))

    stale_pattern = _stale_project_pattern(manifest, root)

    try:
        plan = render_generated_plan(root, root, manifest)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        return VerificationResult((VerificationIssue("RENDER", Path(".cursor"), str(error)),))

    if manifest.pending_questions:
        questions = "；".join(str(item) for item in manifest.pending_questions)
        issues.append(
            VerificationIssue("PENDING_QUESTIONS", Path(".cursor/ai-tooling.json"), f"尚有待确认项：{questions}")
        )

    for relative, content in plan.files.items():
        path = root / relative
        if not path.is_file():
            issues.append(VerificationIssue("MISSING_GENERATED", relative, "缺少从 .cursor 生成的文件"))
        elif path.read_bytes() != content:
            issues.append(VerificationIssue("GENERATED_DRIFT", relative, "生成物与 .cursor 权威源不一致"))

    for relative, link_target in plan.links.items():
        path = root / relative
        if not path.is_symlink():
            if path.exists():
                issues.append(VerificationIssue("LINK_DRIFT", relative, "应为软链但存在实体副本，需 generate 迁移"))
            else:
                issues.append(VerificationIssue("MISSING_LINK", relative, "缺少从 .cursor 生成的软链"))
        elif os.readlink(path) != link_target:
            issues.append(VerificationIssue("LINK_DRIFT", relative, "软链指向与权威源不一致"))

    expected_paths = set(plan.files)
    link_prefixes = [relative.parts for relative in plan.links]
    for relative_root in GENERATED_ROOTS:
        generated_root = root / relative_root
        if not generated_root.is_dir():
            continue
        for path in generated_root.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(root)
            if relative in expected_paths or is_generated_noise(relative):
                continue
            if any(relative.parts[: len(prefix)] == prefix for prefix in link_prefixes):
                continue
            issues.append(VerificationIssue("EXTRA_GENERATED", relative, "发现不再由 .cursor 生成的旧文件"))

    for deprecated in DEPRECATED_GENERATED_ROOTS:
        if (root / deprecated).is_dir():
            issues.append(
                VerificationIssue(
                    "DEPRECATED_GENERATED_ROOT",
                    deprecated,
                    "旧生成根仍存在，prompts 已改由 .codebuddy/.qoder/.trae 的 prompts 目录承载",
                )
            )

    for json_path in (root / ".cursor").rglob("*.json"):
        try:
            json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            issues.append(VerificationIssue("INVALID_JSON", json_path.relative_to(root), str(error)))

    for path in _managed_files(root):
        relative = path.relative_to(root)
        if any(WINDOWS_ILLEGAL.search(part) for part in relative.parts):
            issues.append(VerificationIssue("ILLEGAL_FILENAME", relative, "文件名包含 Windows 不支持的字符"))
        text = _text(path)
        if text is None:
            continue
        tokens = {match.group(1) for match in GENERATOR_TOKEN.finditer(text)}
        is_cursor_source = bool(relative.parts and relative.parts[0] == ".cursor")
        has_bad_token = bool(tokens - ALLOWED_SOURCE_TOKENS) if is_cursor_source else bool(tokens)
        if PLACEHOLDER.search(text) or has_bad_token:
            issues.append(VerificationIssue("UNRESOLVED_PLACEHOLDER", relative, "存在未解析模板占位符"))
        if stale_pattern is not None:
            # README/AGENTS 只扫受控区块，区块外是项目真实文档（含公司域名），不是 seed 残留。
            residue_text = _managed_block_text(text) if relative.parts in (("README.md",), ("AGENTS.md",)) else text
            if residue_text and stale_pattern.search(residue_text):
                issues.append(VerificationIssue("STALE_PROJECT_RESIDUE", relative, "默认产物包含旧项目标识"))
        if path.suffix.lower() in {".md", ".mdc"}:
            issues.extend(_check_links(root, path, text))

    for path in _credential_files(root):
        text = _text(path)
        if text is not None and CREDENTIAL_URL.search(text):
            issues.append(VerificationIssue("CREDENTIAL_URL", path.relative_to(root), "检测到 URL 内嵌凭据"))

    for name in ("README.md", "AGENTS.md"):
        path = root / name
        if not path.is_file():
            issues.append(VerificationIssue("MANAGED_BLOCK_COUNT", Path(name), "缺少文档或 ai-tooling 受控区块"))
            continue
        text = path.read_text(encoding="utf-8")
        if text.count(START_MARKER) != 1 or text.count(END_MARKER) != 1:
            issues.append(VerificationIssue("MANAGED_BLOCK_COUNT", Path(name), "受控区块必须且只能出现一次"))

    rules_directory = root / ".cursor" / "rules"
    if rules_directory.is_dir():
        index_path = root / RULE_INDEX
        if not index_path.is_file():
            # P1-1：规则目录存在却缺索引时不能静默放过，否则只读 AGENTS.md 入口的工具会漏加载全部规则。
            issues.append(
                VerificationIssue(
                    "RULE_INDEX_MISSING",
                    RULE_INDEX,
                    "规则目录存在但缺少索引 README.md，只读 AGENTS.md 入口的工具会漏加载全部规则",
                )
            )
        else:
            index_text = index_path.read_text(encoding="utf-8")
            actual_rules = {rule.name for rule in rules_directory.glob("*.mdc")}
            for rule in sorted(rules_directory.glob("*.mdc")):
                if rule.name not in index_text:
                    issues.append(
                        VerificationIssue(
                            "RULE_INDEX_ENTRY_MISSING",
                            RULE_INDEX,
                            f"规则 {rule.name} 未登记进索引，Codex 等只读 AGENTS.md 的入口会漏加载",
                        )
                    )
            # P1-2：反向校验索引登记的规则文件必须真实存在，防止索引指向已删除/改名规则而腐烂。
            referenced_rules = set(re.findall(r"([A-Za-z0-9_-]+\.mdc)", index_text))
            for name in sorted(referenced_rules - actual_rules):
                issues.append(
                    VerificationIssue(
                        "RULE_INDEX_ENTRY_STALE",
                        RULE_INDEX,
                        f"索引登记的规则 {name} 在 .cursor/rules/ 中不存在",
                    )
                )
        for path in rules_directory.glob("core-*.mdc"):
            if "alwaysApply: true" not in "\n".join(path.read_text(encoding="utf-8").splitlines()[:4]):
                issues.append(VerificationIssue("RULE_FRONTMATTER", path.relative_to(root), "core 规则缺少 alwaysApply: true"))

    unique = {(item.code, item.path.as_posix(), item.message): item for item in issues}
    ordered = tuple(unique[key] for key in sorted(unique))
    return VerificationResult(ordered)