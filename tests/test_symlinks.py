from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_tooling.cli import main
from ai_tooling.render import load_manifest, render_generated_plan
from ai_tooling.verify import verify_project
from tests.helpers import materialize_plan, write_json, write_text


def canonical(root: Path) -> None:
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
    write_text(root / ".cursor" / "rules" / "README.md", "# 索引\n\n- `core-base.mdc`：基础\n")
    write_text(root / ".cursor" / "skills" / "review" / "SKILL.md", "# Review {{PROJECT_NAME}}\n")
    write_text(root / ".cursor" / "snippets" / "api.md", "# API\n")
    write_text(root / ".cursor" / "context" / "terms.md", "# Terms\n")
    write_text(root / ".cursor" / "prompts" / "role-coder.md", "# Coder\n")
    managed = "<!-- ai-tooling:start -->\nmanaged\n<!-- ai-tooling:end -->\n"
    write_text(root / "README.md", f"# Demo\n\n{managed}")
    write_text(root / "AGENTS.md", f"# Agents\n\n{managed}")


class SymlinkPlanTests(unittest.TestCase):
    def test_duplicate_kinds_are_links_not_copies(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            canonical(root)

            plan = render_generated_plan(root, root, load_manifest(root))

            self.assertEqual(plan.links[Path(".qoder/skills")], "../.codebuddy/skills")
            self.assertEqual(plan.links[Path(".trae/prompts")], "../.codebuddy/prompts")
            self.assertEqual(plan.links[Path(".qoder/rules")], "../.codebuddy/rules")
            self.assertIn(Path(".codebuddy/skills/review/SKILL.md"), plan.files)
            self.assertIn(Path(".trae/rules/core-base.md"), plan.files)
            self.assertFalse(any(path.parts[:2] == (".qoder", "skills") for path in plan.files))
            self.assertFalse(any(path.parts[:2] == (".trae", "prompts") for path in plan.files))

    def test_generic_profile_omits_links_for_absent_kinds(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            canonical(root)
            manifest_path = root / ".cursor" / "ai-tooling.json"
            manifest = __import__("json").loads(manifest_path.read_text(encoding="utf-8"))
            manifest["profile"] = "generic"
            write_json(manifest_path, manifest)
            for kind in ("snippets", "prompts"):
                for path in (root / ".cursor" / kind).rglob("*"):
                    if path.is_file():
                        path.unlink()

            plan = render_generated_plan(root, root, load_manifest(root))

            self.assertNotIn(Path(".qoder/snippets"), plan.links)
            self.assertNotIn(Path(".trae/prompts"), plan.links)
            self.assertIn(Path(".qoder/skills"), plan.links)


class SymlinkGenerateTests(unittest.TestCase):
    def test_generate_creates_symlinks_and_verifies(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            canonical(root)

            status = main(["generate", str(root)])

            self.assertEqual(status, 0)
            link = root / ".qoder" / "skills"
            self.assertTrue(link.is_symlink())
            self.assertEqual(link.readlink().as_posix(), "../.codebuddy/skills")
            self.assertEqual(
                (link / "review" / "SKILL.md").read_bytes(),
                (root / ".codebuddy" / "skills" / "review" / "SKILL.md").read_bytes(),
            )
            self.assertTrue((root / ".trae" / "rules" / "core-base.md").is_file())
            self.assertFalse((root / ".trae" / "rules" / "core-base.md").is_symlink())
            self.assertEqual(main(["verify", str(root)]), 0)

    def test_generate_is_idempotent_with_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            canonical(root)
            main(["generate", str(root)])
            before = {
                path.relative_to(root).as_posix(): (path.readlink().as_posix() if path.is_symlink() else path.read_bytes())
                for path in root.rglob("*")
                if (path.is_file() or path.is_symlink())
                and ".ai-tooling/backups" not in path.relative_to(root).as_posix()
            }

            status = main(["generate", str(root)])

            after = {
                path.relative_to(root).as_posix(): (path.readlink().as_posix() if path.is_symlink() else path.read_bytes())
                for path in root.rglob("*")
                if (path.is_file() or path.is_symlink())
                and ".ai-tooling/backups" not in path.relative_to(root).as_posix()
            }
            self.assertEqual(status, 0)
            self.assertEqual(before, after)

    def test_generate_migrates_redundant_copies_to_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            canonical(root)
            plan = render_generated_plan(root, root, load_manifest(root))
            for relative, content in plan.files.items():
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            # 旧版本实体副本：.qoder/skills 与锚点逐字节一致
            anchor = root / ".codebuddy" / "skills"
            copy = root / ".qoder" / "skills"
            for path in anchor.rglob("*"):
                if path.is_file():
                    dest = copy / path.relative_to(anchor)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(path.read_bytes())

            status = main(["generate", str(root)])

            self.assertEqual(status, 0)
            self.assertTrue((root / ".qoder" / "skills").is_symlink())
            self.assertEqual(main(["verify", str(root)]), 0)
            backups = list((root / ".ai-tooling" / "backups").rglob("SKILL.md"))
            self.assertTrue(backups, "迁移前应备份旧副本")

    def test_generate_keeps_unmanaged_directory_as_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            canonical(root)
            plan = render_generated_plan(root, root, load_manifest(root))
            for relative, content in plan.files.items():
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            owned = root / ".qoder" / "skills" / "team" / "SKILL.md"
            owned.parent.mkdir(parents=True, exist_ok=True)
            owned.write_text("# Team-owned\n", encoding="utf-8")

            status = main(["generate", str(root)])

            self.assertEqual(status, 1)
            self.assertFalse((root / ".qoder" / "skills").is_symlink())
            self.assertEqual(owned.read_text(encoding="utf-8"), "# Team-owned\n")


class SymlinkVerifyTests(unittest.TestCase):
    def test_verify_passes_with_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            canonical(root)
            materialize_plan(root, render_generated_plan(root, root, load_manifest(root)))

            result = verify_project(root)

            self.assertTrue(result.ok, result.issues)

    def test_verify_reports_missing_and_drifted_link(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            canonical(root)
            materialize_plan(root, render_generated_plan(root, root, load_manifest(root)))
            (root / ".qoder" / "skills").unlink()
            (root / ".trae" / "prompts").unlink()
            (root / ".trae" / "prompts").symlink_to("../.codebuddy/skills", target_is_directory=True)

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertIn("MISSING_LINK", codes)
            self.assertIn("LINK_DRIFT", codes)

    def test_verify_reports_real_copy_where_link_expected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            canonical(root)
            materialize_plan(root, render_generated_plan(root, root, load_manifest(root)))
            (root / ".qoder" / "skills").unlink()
            (root / ".qoder" / "skills").mkdir()

            codes = {issue.code for issue in verify_project(root).issues}

            self.assertIn("LINK_DRIFT", codes)


if __name__ == "__main__":
    unittest.main()
