from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_tooling.merge import END_MARKER, START_MARKER
from ai_tooling.render import load_manifest, render_generated_plan
from ai_tooling.verify import verify_project
from tests.helpers import materialize_plan, write_json, write_text


class MultiToolVerifyTests(unittest.TestCase):
    def _clean_project(self, root: Path, rule_index: str | None = None) -> None:
        write_json(
            root / ".cursor" / "ai-tooling.json",
            {
                "schemaVersion": 2,
                "projectName": "demo",
                "profile": "frontend",
                "enabledPolicies": [],
                "detected": {},
                "pendingQuestions": [],
            },
        )
        write_text(
            root / ".cursor" / "rules" / "core-base.mdc",
            "---\nalwaysApply: true\n---\n\n# {{PROJECT_NAME}} rules\n",
        )
        if rule_index is None:
            rule_index = "# 规则索引\n\n- `core-base.mdc`：基础规则\n"
        write_text(root / ".cursor" / "rules" / "README.md", rule_index)
        write_text(root / ".cursor" / "prompts" / "role-coder.md", "# Coder\n")
        managed = f"{START_MARKER}\nmanaged\n{END_MARKER}\n"
        write_text(root / "README.md", f"# Demo\n\n{managed}")
        write_text(root / "AGENTS.md", f"# Agents\n\n{managed}")
        manifest = load_manifest(root)
        materialize_plan(root, render_generated_plan(root, root, manifest))

    def test_finder_and_interpreter_noise_is_not_drift(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root)
            (root / ".codebuddy" / ".DS_Store").write_bytes(b"\x00")
            (root / ".trae" / "rules" / ".DS_Store").write_bytes(b"\x00")
            cache = root / ".qoder" / "skills" / "__pycache__"
            cache.mkdir(parents=True, exist_ok=True)
            (cache / "helper.cpython-314.pyc").write_bytes(b"\x00")

            result = verify_project(root)

            self.assertTrue(result.ok, result.issues)

    def test_reports_deprecated_prompts_root(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root)
            write_text(root / ".md" / "prompts" / "role-coder.md", "# Coder\n")

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertIn("DEPRECATED_GENERATED_ROOT", codes)

    def test_rule_missing_from_index_blocks_codex_entry(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root, rule_index="# 规则索引\n\n本目录规则的唯一索引。\n")

            issues = verify_project(root).issues

            self.assertIn("RULE_INDEX_ENTRY_MISSING", {issue.code for issue in issues})

    def test_rule_index_listing_every_rule_passes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root, rule_index="# 规则索引\n\n- `core-base.mdc`：基础规则\n")

            result = verify_project(root)

            self.assertTrue(result.ok, result.issues)

    def test_missing_rule_index_blocks_verification(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root)
            (root / ".cursor" / "rules" / "README.md").unlink()

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertIn("RULE_INDEX_MISSING", codes)

    def test_rule_index_listing_nonexistent_rule_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(
                root,
                rule_index="# 规则索引\n\n- `core-base.mdc`：基础规则\n- `ghost.mdc`：已删除\n",
            )

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertIn("RULE_INDEX_ENTRY_STALE", codes)

    def test_trae_mirror_drift_and_gap_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root)
            (root / ".trae" / "prompts" / "role-coder.md").write_text("changed\n", encoding="utf-8")
            (root / ".trae" / "rules" / "core-base.md").unlink()

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertIn("GENERATED_DRIFT", codes)
            self.assertIn("MISSING_GENERATED", codes)


if __name__ == "__main__":
    unittest.main()
