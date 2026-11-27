from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_tooling.render import GENERATED_MARKER, load_manifest, render_generated_plan
from tests.helpers import write_json, write_text


class RenderTests(unittest.TestCase):
    def _canonical_project(self, root: Path) -> None:
        write_json(
            root / ".cursor" / "ai-tooling.json",
            {
                "schemaVersion": 2,
                "projectName": "demo-web",
                "profile": "frontend",
                "enabledPolicies": [],
                "detected": {"shape": "single-package", "packages": []},
                "pendingQuestions": [],
            },
        )
        write_text(
            root / ".cursor" / "rules" / "core-a.mdc",
            "---\nalwaysApply: true\n---\n\n# {{PROJECT_NAME}} Core A\n\nRule A.\n",
        )
        write_text(
            root / ".cursor" / "rules" / "core-b.mdc",
            "---\nalwaysApply: true\n---\n\n# Core B\n\nRule B.\n",
        )
        write_text(
            root / ".cursor" / "rules" / "ref-entries.mdc",
            "---\ndescription: 入口索引\nalwaysApply: false\n---\n\n# Ref Entries\n\nRef body.\n",
        )
        write_text(
            root / ".cursor" / "rules" / "tech-vue.mdc",
            "---\ndescription: Vue 规范\nglobs:\n  - \"**/*.vue\"\n---\n\n# Tech Vue\n\nTech body.\n",
        )
        write_text(root / ".cursor" / "skills" / "review" / "SKILL.md", "# Review {{PROJECT_NAME}}\n")
        write_text(root / ".cursor" / "snippets" / "api.md", "# API\n")
        write_text(root / ".cursor" / "context" / "terms.md", "# Terms\n")
        write_text(root / ".cursor" / "prompts" / "role-coder.md", "# Coder {{PROJECT_NAME}}\n")

    def test_renders_deterministic_plan_with_symlink_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._canonical_project(root)

            manifest = load_manifest(root)
            first = render_generated_plan(root, root, manifest)
            second = render_generated_plan(root, root, manifest)

            self.assertEqual(first, second)
            codebuddy_rule = first.files[Path(".codebuddy/rules/demo-web-project-rules.md")]
            self.assertLess(codebuddy_rule.index(b"Rule A."), codebuddy_rule.index(b"Rule B."))
            self.assertIn(b"demo-web Core A", codebuddy_rule)
            self.assertEqual(first.links[Path(".qoder/rules")], "../.codebuddy/rules")
            for kind, name in (
                ("skills", "review/SKILL.md"),
                ("snippets", "api.md"),
                ("context", "terms.md"),
                ("prompts", "role-coder.md"),
            ):
                self.assertIn(Path(".codebuddy") / kind / Path(name), first.files)
                for tool in (".qoder", ".trae"):
                    self.assertEqual(first.links[Path(tool) / kind], f"../.codebuddy/{kind}")
                    self.assertNotIn(Path(tool) / kind / Path(name), first.files)
            self.assertFalse(any(item.as_posix().startswith(".md/") for item in first.files))
            self.assertFalse(any(item.as_posix().startswith(".md/") for item in first.links))

    def test_aggregate_rules_cover_core_and_ref_but_not_glob_scoped_tech(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._canonical_project(root)

            aggregate = render_generated_plan(root, root, load_manifest(root)).files[
                Path(".codebuddy/rules/demo-web-project-rules.md")
            ].decode()

            self.assertIn("Ref body.", aggregate)
            self.assertNotIn("Tech body.", aggregate)

    def test_trae_rules_mirror_every_modular_rule_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._canonical_project(root)

            plan = render_generated_plan(root, root, load_manifest(root))
            trae_rules = sorted(
                relative.as_posix()
                for relative in plan.files
                if relative.parts[:2] == (".trae", "rules")
            )

            self.assertEqual(
                trae_rules,
                [
                    ".trae/rules/core-a.md",
                    ".trae/rules/core-b.md",
                    ".trae/rules/ref-entries.md",
                    ".trae/rules/tech-vue.md",
                ],
            )
            tech = plan.files[Path(".trae/rules/tech-vue.md")].decode()
            self.assertIn("globs:", tech)
            self.assertIn(GENERATED_MARKER, tech)
            self.assertIn("Tech body.", tech)

    def test_rejects_invalid_manifest_schema(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_json(root / ".cursor" / "ai-tooling.json", {"schemaVersion": 1, "projectName": "demo"})

            with self.assertRaisesRegex(ValueError, "schemaVersion"):
                load_manifest(root)


if __name__ == "__main__":
    unittest.main()
