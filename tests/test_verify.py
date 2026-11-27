from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_tooling.merge import END_MARKER, START_MARKER
from ai_tooling.render import load_manifest, render_generated_plan
from ai_tooling.verify import verify_project
from tests.helpers import materialize_plan, write_json, write_text


class VerifyTests(unittest.TestCase):
    def _clean_project(self, root: Path, project_name: str = "demo") -> None:
        write_json(
            root / ".cursor" / "ai-tooling.json",
            {
                "schemaVersion": 2,
                "projectName": project_name,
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
        write_text(
            root / ".cursor" / "rules" / "README.md",
            "# 规则索引\n\n- `core-base.mdc`：基础规则\n",
        )
        write_text(root / ".cursor" / "prompts" / "role-coder.md", "# Coder\n")
        managed = f"{START_MARKER}\nmanaged\n{END_MARKER}\n"
        write_text(root / "README.md", f"# Demo\n\n{managed}")
        write_text(root / "AGENTS.md", f"# Agents\n\n{managed}")
        manifest = load_manifest(root)
        materialize_plan(root, render_generated_plan(root, root, manifest))

    def test_clean_generated_project_passes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root)

            result = verify_project(root)

            self.assertTrue(result.ok, result.issues)
            self.assertEqual(result.issues, ())

    def test_reports_generated_drift_and_missing_mirror(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root)
            (root / ".codebuddy" / "rules" / "demo-project-rules.md").write_text("changed\n", encoding="utf-8")
            (root / ".qoder" / "rules").unlink()

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertIn("GENERATED_DRIFT", codes)
            self.assertIn("MISSING_LINK", codes)

    def test_reports_placeholder_illegal_filename_broken_link_and_residue(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root)
            write_text(root / ".cursor" / "prompts" / "bad<name>.md", "# <项目名>\n[missing](nope.md)\nwlyd\n")

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertIn("ILLEGAL_FILENAME", codes)
            self.assertIn("UNRESOLVED_PLACEHOLDER", codes)
            self.assertIn("BROKEN_LINK", codes)
            self.assertIn("STALE_PROJECT_RESIDUE", codes)

    def test_own_project_name_with_stale_token_is_not_residue(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root, "spatio-clotho-audit")

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertNotIn("STALE_PROJECT_RESIDUE", codes)

    def test_foreign_residue_still_reported_for_stale_named_project(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root, "spatio-clotho-audit")
            write_text(root / ".cursor" / "prompts" / "role-coder.md", "# Coder\n\n参考 wlyd 旧做法\n")

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertIn("STALE_PROJECT_RESIDUE", codes)

    def test_project_readme_real_content_outside_block_not_residue(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root, "spatio-clotho-audit")
            managed = f"{START_MARKER}\nmanaged\n{END_MARKER}\n"
            write_text(root / "README.md", f"# Audit\n\n[wiki](http://wiki.bondee-inc.world/x)\n\n{managed}")

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertNotIn("STALE_PROJECT_RESIDUE", codes)

    def test_residue_inside_managed_block_still_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root, "spatio-clotho-audit")
            managed = f"{START_MARKER}\n参考 wlyd 旧做法\n{END_MARKER}\n"
            write_text(root / "README.md", f"# Audit\n\n{managed}")

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertIn("STALE_PROJECT_RESIDUE", codes)

    def test_subproject_dir_name_with_stale_token_is_not_residue(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root, "test-project")
            write_json(root / "spatio-clotho-hybrid" / "package.json", {"name": "spatio-clotho-hybrid"})
            write_json(root / "siren-h5" / "package.json", {"name": "siren-h5"})
            write_text(
                root / ".cursor" / "prompts" / "role-coder.md",
                "# Coder\n\n子项目 spatio-clotho-hybrid 与 siren-h5\n",
            )

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertNotIn("STALE_PROJECT_RESIDUE", codes)

    def test_foreign_residue_still_reported_with_stale_named_subproject(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root, "test-project")
            write_json(root / "spatio-clotho-hybrid" / "package.json", {"name": "spatio-clotho-hybrid"})
            write_text(root / ".cursor" / "prompts" / "role-coder.md", "# Coder\n\n参考 wlyd 旧做法\n")

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertIn("STALE_PROJECT_RESIDUE", codes)

    def test_reports_duplicate_managed_block_and_credential_url(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root)
            block = f"{START_MARKER}\na\n{END_MARKER}\n"
            credential_url = "https://" + "user:secret@example.test/repo.git"
            write_text(root / "README.md", f"{block}{block}{credential_url}\n")

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertIn("MANAGED_BLOCK_COUNT", codes)
            self.assertIn("CREDENTIAL_URL", codes)

    def test_missing_manifest_is_clean_error_not_exception(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = verify_project(Path(directory))

            self.assertFalse(result.ok)
            self.assertEqual(result.issues[0].code, "MANIFEST")

    def test_reports_extra_generated_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root)
            write_text(
                root / ".codebuddy" / "skills" / "obsolete" / "SKILL.md",
                "<!-- Generated by ai-tooling v2 from .cursor/. Do not edit. -->\n# Obsolete\n",
            )

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertIn("EXTRA_GENERATED", codes)

    def test_reports_extra_binary_file_in_generated_root(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root)
            binary = root / ".codebuddy" / "skills" / "obsolete" / "asset.bin"
            binary.parent.mkdir(parents=True, exist_ok=True)
            binary.write_bytes(b"\x00\xff\x10")

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertIn("EXTRA_GENERATED", codes)

    def test_scans_credentials_outside_managed_roots(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root)
            credential_url = "https://" + "user:secret@example.test/repo.git"
            write_json(root / "package.json", {"repository": credential_url})

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertIn("CREDENTIAL_URL", codes)

    def test_pending_questions_fail_verification(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._clean_project(root)
            manifest_path = root / ".cursor" / "ai-tooling.json"
            manifest = __import__("json").loads(manifest_path.read_text(encoding="utf-8"))
            manifest["pendingQuestions"] = ["请确认未知框架"]
            write_json(manifest_path, manifest)

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertIn("PENDING_QUESTIONS", codes)


if __name__ == "__main__":
    unittest.main()
