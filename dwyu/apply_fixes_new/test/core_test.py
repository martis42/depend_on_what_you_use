import argparse
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

from dwyu.apply_fixes_new.core import (
    FixInstruction,
    apply_build_file,
    discover_fix_files,
    is_external_label,
    load_fixes,
    local_label,
    resolve_bep_path,
    run,
)
from dwyu.apply_fixes_new.summary import CommandOutcome, Summary


class ExternalLabelTest(unittest.TestCase):
    def test_external_repository_labels(self) -> None:
        for label in ("@external//pkg:lib", "@@external+//pkg:lib", "@repo//:target"):
            with self.subTest(label=label):
                self.assertTrue(is_external_label(label))

    def test_other_values_are_not_external_labels(self) -> None:
        for value in ("//pkg:lib", "@//pkg:lib", "@@//pkg:lib", "@repo", "repo//pkg:lib", None, 42):
            with self.subTest(value=value):
                self.assertFalse(is_external_label(value))

    def test_does_not_validate_label_syntax(self) -> None:
        self.assertTrue(is_external_label("@repo//"))


class LocalLabelTest(unittest.TestCase):
    def test_normalizes_canonical_local_labels(self) -> None:
        self.assertEqual(local_label("@@//pkg:lib"), ("//pkg:lib", "pkg"))
        self.assertEqual(local_label("@//pkg:lib"), ("//pkg:lib", "pkg"))

    def test_rejects_external_labels(self) -> None:
        with self.assertRaises(ValueError):
            local_label("@external//pkg:lib")


class FixLoadingTest(unittest.TestCase):
    def test_skips_only_empty_external_reports(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir).resolve()
            fix_file = workspace / "plan.json"
            for operation, attribute in (
                ("add", None),
                ("add", "deps"),
                ("add", "implementation_deps"),
                ("remove", "deps"),
                ("remove", "implementation_deps"),
            ):
                with self.subTest(operation=operation, attribute=attribute):
                    operations: dict[str, dict[str, list[str]]] = {
                        "add": {"deps": [], "implementation_deps": []},
                        "remove": {"deps": [], "implementation_deps": []},
                    }
                    if attribute is not None:
                        operations[operation][attribute] = ["//dep:one"]
                    plan = {
                        "target": "@external//pkg:consumer",
                        **operations,
                    }
                    fix_file.write_text(json.dumps(plan), encoding="utf-8")
                    options = {
                        "fix_unused_deps": False,
                        "fix_deps_which_should_be_private": False,
                        "fix_missing_deps": False,
                        "fix_all": True,
                    }
                    if attribute is not None:
                        with self.assertRaisesRegex(ValueError, "Unsupported non-local"):
                            load_fixes({fix_file}, workspace, **options)
                    else:
                        self.assertEqual(load_fixes({fix_file}, workspace, **options), {})

    def test_groups_instructions_by_build_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir).resolve()
            package = workspace / "pkg"
            package.mkdir()
            (package / "BUILD").touch()
            fix_file = workspace / "plan.json"
            fix_file.write_text(
                json.dumps(
                    {
                        "target": "//pkg:consumer",
                        "add": {"deps": ["//dep:one"], "implementation_deps": []},
                        "remove": {"deps": [], "implementation_deps": ["//dep:old"]},
                    }
                ),
                encoding="utf-8",
            )

            grouped = load_fixes(
                {fix_file},
                workspace,
                fix_unused_deps=False,
                fix_deps_which_should_be_private=False,
                fix_missing_deps=False,
                fix_all=True,
            )

            self.assertEqual(
                grouped[package / "BUILD"],
                [
                    FixInstruction("//pkg:consumer", "add", "deps", ("//dep:one",)),
                    FixInstruction("//pkg:consumer", "remove", "implementation_deps", ("//dep:old",)),
                ],
            )

    def test_selects_private_dependency_moves_without_unused_removals(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir).resolve()
            package = workspace / "pkg"
            package.mkdir()
            (package / "BUILD").touch()
            fix_file = workspace / "plan.json"
            fix_file.write_text(
                json.dumps(
                    {
                        "target": "//pkg:consumer",
                        "add": {"deps": ["//dep:missing"], "implementation_deps": ["//dep:private"]},
                        "remove": {"deps": ["//dep:private", "//dep:unused"], "implementation_deps": ["//dep:old"]},
                    }
                ),
                encoding="utf-8",
            )

            grouped = load_fixes(
                {fix_file},
                workspace,
                fix_unused_deps=False,
                fix_deps_which_should_be_private=True,
                fix_missing_deps=False,
                fix_all=False,
            )

            self.assertEqual(
                grouped[package / "BUILD"],
                [
                    FixInstruction("//pkg:consumer", "add", "implementation_deps", ("//dep:private",)),
                    FixInstruction("//pkg:consumer", "remove", "deps", ("//dep:private",)),
                ],
            )

    def test_detects_conflicting_reports(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir).resolve()
            first = workspace / "first.json"
            second = workspace / "second.json"
            for path, dep in ((first, "//dep:one"), (second, "//dep:two")):
                path.write_text(
                    json.dumps(
                        {
                            "target": "//pkg:consumer",
                            "add": {"deps": [dep], "implementation_deps": []},
                            "remove": {"deps": [], "implementation_deps": []},
                        }
                    ),
                    encoding="utf-8",
                )

            with self.assertRaisesRegex(ValueError, "Conflicting fixes"):
                load_fixes(
                    {first, second},
                    workspace,
                    fix_unused_deps=False,
                    fix_deps_which_should_be_private=False,
                    fix_missing_deps=True,
                    fix_all=False,
                )


class BepDiscoveryTest(unittest.TestCase):
    def test_discovers_fix_artifact_from_named_file_set(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir).resolve()
            artifact = workspace / "fix.json"
            artifact.touch()
            bep = workspace / "bep.json"
            events = [
                {"started": {"workspaceDirectory": str(workspace)}},
                {
                    "id": {"targetCompleted": {"aspect": "//dwyu/cc/plan_fixes:aspect.bzl%dwyu_cc_plan_fixes"}},
                    "completed": {
                        "success": True,
                        "outputGroup": [{"name": "dwyu_fixes", "fileSets": [{"id": "fixes"}]}],
                    },
                },
                {"id": {"namedSet": {"id": "fixes"}}, "namedSetOfFiles": {"files": [{"uri": artifact.as_uri()}]}},
                {"finished": {"exitCode": {"name": "SUCCESS"}}},
                {"lastMessage": {"id": "last"}},
            ]
            bep.write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")

            self.assertEqual(discover_fix_files(bep, workspace), {artifact})

    def test_relative_bep_uses_build_working_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            working_directory = Path(temp_dir)
            bep = working_directory / "events.json"
            bep.touch()

            self.assertEqual(resolve_bep_path(Path("events.json"), working_directory), bep)


class BuildozerTest(unittest.TestCase):
    @patch("dwyu.apply_fixes_new.core.subprocess.run")
    def test_runs_instructions_sequentially_and_collects_failures(self, run: Mock) -> None:
        run.return_value.returncode = 2
        run.return_value.stdout = ""
        run.return_value.stderr = "target not editable"
        instructions = [
            FixInstruction("//pkg:target", "add", "deps", ("//dep:one",)),
            FixInstruction("//pkg:target", "remove", "deps", ("//dep:old",)),
        ]

        outcomes = apply_build_file(
            Path("/workspace"),
            "/bin/buildozer",
            instructions,
            dry_run=False,
            verbose=False,
        )

        self.assertEqual(run.call_count, 2)
        self.assertEqual([outcome.returncode for outcome in outcomes], [2, 2])
        self.assertTrue(outcomes[0].is_missing_dependency_add)
        self.assertFalse(outcomes[1].is_missing_dependency_add)
        self.assertEqual(outcomes[0].stderr, "target not editable")

    @patch("dwyu.apply_fixes_new.core.system", return_value="Windows")
    @patch("dwyu.apply_fixes_new.core.subprocess.run")
    def test_adapts_removal_labels_for_windows_buildozer(self, run: Mock, _: Mock) -> None:
        run.return_value.returncode = 0
        run.return_value.stdout = ""
        run.return_value.stderr = ""

        apply_build_file(
            Path("/workspace"),
            "/bin/buildozer",
            [FixInstruction("//pkg/nested:target", "remove", "deps", ("//dep/nested:old",))],
            dry_run=False,
            verbose=False,
        )

        self.assertIn("//dep\\nested:old", run.call_args.args[0][1])
        self.assertEqual(run.call_args.args[0][2], "//pkg\\nested:target")

    def test_summary_classifies_failed_and_no_effect_add_commands(self) -> None:
        failed_add = CommandOutcome(["buildozer", "add deps //missing:dep", "//pkg:target"], 2, "add", "deps")
        no_effect_remove = CommandOutcome(["buildozer", "remove deps //dep:old", "//pkg:target"], 3, "remove", "deps")

        self.assertTrue(failed_add.is_missing_dependency_add)
        self.assertFalse(no_effect_remove.is_missing_dependency_add)
        self.assertFalse(failed_add.succeeded)

    def test_summary_logs_copyable_commands(self) -> None:
        command = ["/bin/buildozer", "remove deps //dep:old", "//pkg:target"]
        summary = Summary([CommandOutcome(command, 2, "remove", "deps")])

        with self.assertLogs("dwyu.apply_fixes_new.summary", level="WARNING") as logs:
            summary.print_summary()

        self.assertIn("/bin/buildozer 'remove deps //dep:old' //pkg:target", "\n".join(logs.output))
        self.assertNotIn(str(command), "\n".join(logs.output))

    def test_failed_dependency_add_is_reported_without_failure(self) -> None:
        workspace = Path("/workspace")
        grouped = {workspace / "BUILD": [FixInstruction("//:target", "add", "deps", ("//missing:dep",))]}
        args = argparse.Namespace(
            jobs=1,
            bep=Path("events.json"),
            buildozer=None,
            fix_unused_deps=False,
            fix_deps_which_should_be_private=False,
            fix_missing_deps=True,
            fix_all=False,
            dry_run=False,
            verbose=False,
        )
        result = MagicMock(returncode=2, stdout="", stderr="unknown target")

        with (
            patch("dwyu.apply_fixes_new.core.workspace_from_environment", return_value=workspace),
            patch("dwyu.apply_fixes_new.core.resolve_bep_path", return_value=Path("/workspace/events.json")),
            patch("dwyu.apply_fixes_new.core.get_buildozer_binary", return_value="/bin/buildozer"),
            patch("dwyu.apply_fixes_new.core.discover_fix_files", return_value=set()),
            patch("dwyu.apply_fixes_new.core.load_fixes", return_value=grouped),
            patch("dwyu.apply_fixes_new.core.subprocess.run", return_value=result),
            self.assertLogs("dwyu.apply_fixes_new.summary", level="WARNING") as logs,
        ):
            self.assertEqual(run(args), 0)

        self.assertIn("verify that the selected dependency candidates", "\n".join(logs.output))

    @patch("dwyu.apply_fixes_new.core.subprocess.run")
    def test_dry_run_uses_buildozer_stdout_mode(self, run: Mock) -> None:
        instructions = [FixInstruction("//pkg:target", "add", "deps", ("//dep:one",))]
        run.return_value.returncode = 0
        run.return_value.stdout = "updated BUILD contents\n"
        run.return_value.stderr = ""

        outcomes = apply_build_file(
            Path("/workspace"),
            "/bin/buildozer",
            instructions,
            dry_run=True,
            verbose=False,
        )

        self.assertEqual(run.call_args.args[0][:2], ["/bin/buildozer", "-stdout"])
        self.assertEqual(outcomes[0].stdout, "updated BUILD contents\n")


if __name__ == "__main__":
    unittest.main()
