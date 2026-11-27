from __future__ import annotations

import copy
import os
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence


START_MARKER = "<!-- ai-tooling:start -->"
END_MARKER = "<!-- ai-tooling:end -->"


class MergeConflict(ValueError):
    """Raised when existing content cannot be merged without data loss."""


@dataclass(frozen=True)
class Operation:
    path: Path
    action: str
    content: bytes | None
    reason: str
    is_link: bool = False

    def __post_init__(self) -> None:
        if self.path.is_absolute() or ".." in self.path.parts:
            raise ValueError(f"操作路径必须位于目标目录内：{self.path}")
        if self.action not in {"CREATE", "UPDATE", "MERGE", "UNCHANGED", "CONFLICT"}:
            raise ValueError(f"未知操作类型：{self.action}")


@dataclass(frozen=True)
class ApplyResult:
    changed: int
    conflicts: int
    backup_root: Path | None
    operations: tuple[Operation, ...]


def merge_managed_markdown(existing: str, generated: str) -> str:
    starts = existing.count(START_MARKER)
    ends = existing.count(END_MARKER)
    if starts != ends or starts > 1:
        raise MergeConflict("Markdown 中的 ai-tooling 受控区块标记不平衡或重复")

    block = f"{START_MARKER}\n{generated.strip()}\n{END_MARKER}"
    if starts == 0:
        prefix = existing.rstrip()
        return f"{prefix}\n\n{block}\n" if prefix else f"{block}\n"

    start = existing.index(START_MARKER)
    end = existing.index(END_MARKER, start) + len(END_MARKER)
    return f"{existing[:start]}{block}{existing[end:]}".rstrip() + "\n"


def merge_json_defaults(existing: object, defaults: object) -> object:
    if not isinstance(existing, dict) or not isinstance(defaults, dict):
        return copy.deepcopy(existing)
    merged = copy.deepcopy(existing)
    for key, default_value in defaults.items():
        if key not in merged:
            merged[key] = copy.deepcopy(default_value)
        elif isinstance(merged[key], dict) and isinstance(default_value, dict):
            merged[key] = merge_json_defaults(merged[key], default_value)
    return merged


def _timestamp(now: datetime | None) -> str:
    value = now or datetime.now(timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _write_atomic(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _safe_destination(root: Path, relative: Path, *, allow_final_symlink: bool = False) -> Path:
    """Return a destination only when no nested symlink can escape ``root``.

    LINK 操作的终点本身就是要创建/替换的软链，允许末段是软链；其余各段仍不得借软链越界。
    """
    destination = root / relative
    current = root
    parts = relative.parts
    for index, part in enumerate(parts):
        current = current / part
        is_final = index == len(parts) - 1
        if current.is_symlink() and not (allow_final_symlink and is_final):
            raise MergeConflict(f"拒绝通过符号链接写入目标目录外：{relative}")
    try:
        destination.resolve(strict=False).relative_to(root)
    except ValueError as error:
        raise MergeConflict(f"操作路径越界：{relative}") from error
    return destination


def _link_target_within_root(root: Path, destination: Path, target: str) -> None:
    resolved = (destination.parent / target).resolve(strict=False)
    try:
        resolved.relative_to(root)
    except ValueError as error:
        raise MergeConflict(f"软链目标越界：{destination.relative_to(root)} -> {target}") from error


def _backup_existing(root: Path, source: Path, backup_destination: Path) -> None:
    backup_destination.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir() and not source.is_symlink():
        shutil.copytree(source, backup_destination)
    else:
        shutil.copy2(source, backup_destination)


def apply_operations(
    target: Path,
    operations: Sequence[Operation],
    *,
    dry_run: bool,
    now: datetime | None = None,
) -> ApplyResult:
    root = target.resolve()
    file_operations = [item for item in operations if not item.is_link]
    link_operations = [item for item in operations if item.is_link]
    changed_files = [item for item in file_operations if item.action in {"CREATE", "UPDATE", "MERGE"}]
    changed_links = [item for item in link_operations if item.action in {"CREATE", "UPDATE"}]
    changed_operations = changed_files + changed_links
    conflicts = sum(item.action == "CONFLICT" for item in operations)
    backup_root: Path | None = None

    destinations = {item.path: _safe_destination(root, item.path) for item in file_operations}
    link_destinations = {
        item.path: _safe_destination(root, item.path, allow_final_symlink=True) for item in link_operations
    }
    if changed_operations:
        _safe_destination(root, Path(".ai-tooling/backups"))

    if not dry_run and changed_operations:
        existing_files = [item for item in changed_files if destinations[item.path].is_file()]
        existing_links = [
            item
            for item in changed_links
            if link_destinations[item.path].is_symlink() or link_destinations[item.path].exists()
        ]
        if existing_files or existing_links:
            timestamp = _timestamp(now)
            backup_relative = Path(".ai-tooling") / "backups" / timestamp
            backup_root = root / backup_relative
            if backup_root.exists() or backup_root.is_symlink():
                raise MergeConflict(f"备份目录已存在，拒绝复用：{backup_relative}")
            for item in existing_files:
                destination = _safe_destination(root, backup_relative / item.path)
                _backup_existing(root, destinations[item.path], destination)
            for item in existing_links:
                destination = _safe_destination(root, backup_relative / item.path)
                _backup_existing(root, link_destinations[item.path], destination)

        for item in changed_files:
            if item.content is None:
                raise ValueError(f"{item.action} 操作缺少内容：{item.path}")
            _write_atomic(destinations[item.path], item.content)

        for item in changed_links:
            if item.content is None:
                raise ValueError(f"{item.action} 操作缺少软链目标：{item.path}")
            destination = link_destinations[item.path]
            link_target = item.content.decode("utf-8")
            _link_target_within_root(root, destination, link_target)
            if destination.is_symlink():
                if os.readlink(destination) == link_target:
                    continue
                destination.unlink()
            elif destination.exists():
                if destination.is_dir():
                    shutil.rmtree(destination)
                else:
                    destination.unlink()
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.symlink_to(link_target, target_is_directory=(destination.parent / link_target).is_dir())

    return ApplyResult(
        changed=len(changed_operations),
        conflicts=conflicts,
        backup_root=backup_root,
        operations=tuple(operations),
    )
