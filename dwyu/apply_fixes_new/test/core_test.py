import argparse
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

from dwyu.apply_fixes_new.core import (
    FixInstruction,
    apply_build_file,
    check_visibility,
    discover_fix_files,
    load_fixes,
    load_repo_mapping,
    normalize_label,
    recheck_visibility,
    resolve_input_path,
    run,
)
from dwyu.apply_fixes_new.summary import CommandOutcome, Summary, UnresolvedHeader


class LabelNormalizationTest(unittest.TestCase):
    def test_normalizes_local_labels(self) -> None:
        # Unchanged apparent label
        self.assertEqual(normalize_label(label="//pkg:lib", repo_mapping={}), "//pkg:lib")
        # Normalize canonical label
        self.assertEqual(normalize_label(label="@@//pkg:lib", repo_mapping={}), "//pkg:lib")

    def test_normalizes_external_labels(self) -> None:
        # Unchanged apparent label
        self.assertEqual(normalize_label(label="@external//pkg:lib", repo_mapping={}), "@external//pkg:lib")

        # Canonical external label
        mapping = {"some++canonical+thing+": ["real_thing"], "repo+": ["first", "second"]}
        with self.assertLogs("dwyu.apply_fixes_new.core", level="WARNING") as logs:
            self.assertEqual(
                normalize_label(label="@@some++canonical+thing+//pkg:lib", repo_mapping=mapping), "@real_thing//pkg:lib"
            )
            self.assertEqual(normalize_label(label="@@repo+//pkg:lib", repo_mapping=mapping), "@first//pkg:lib")
            self.assertEqual(normalize_label(label="@@unknown+//:lib", repo_mapping=mapping), "@@unknown+//:lib")
        self.assertIn("Multiple apparent names", logs.output[0])
        self.assertIn("No apparent repository name", logs.output[1])


class RepoMappingTest(unittest.TestCase):
    @patch("dwyu.apply_fixes_new.core.subprocess.run")
    def test_loads_stdout_ignoring_stderr(self, run: Mock) -> None:
        run.return_value.stdout = '{"z":"repo+","a":"repo+","":""}'
        run.return_value.stderr = "INFO: loading repository mapping"
        self.assertEqual(load_repo_mapping(Path("/workspace"), None), {"repo+": ["a", "z"]})
        run.assert_called_once_with(
            ["bazel", "mod", "dump_repo_mapping", ""],
            cwd=Path("/workspace"),
            capture_output=True,
            text=True,
            check=True,
        )

    @patch("dwyu.apply_fixes_new.core.subprocess.run")
    def test_failed_or_invalid_command_suggests_mapping_file(self, run: Mock) -> None:
        for result in (
            subprocess.CalledProcessError(1, ["bazel"], stderr="failed"),
            FileNotFoundError("missing bazel"),
            UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid"),
        ):
            with self.subTest(result=result), self.assertRaisesRegex(ValueError, "--repo-mapping"):
                run.side_effect = result
                load_repo_mapping(Path("/workspace"), None)
        run.side_effect = None
        for output in ("not json", "[]", '{"repo": 42}'):
            with self.subTest(output=output), self.assertRaisesRegex(ValueError, "--repo-mapping"):
                run.return_value.stdout = output
                load_repo_mapping(Path("/workspace"), None)

    @patch("dwyu.apply_fixes_new.core.subprocess.run")
    def test_mapping_file_bypasses_bazel_and_is_validated(self, run: Mock) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            mapping_file = Path(temp_dir) / "mapping.json"
            mapping_file.write_text('{"visible": "canonical+"}', encoding="utf-8")
            self.assertEqual(load_repo_mapping(Path("/workspace"), mapping_file), {"canonical+": ["visible"]})
            with patch.dict("os.environ", {"BUILD_WORKING_DIRECTORY": temp_dir}):
                self.assertEqual(
                    load_repo_mapping(Path("/workspace"), Path("mapping.json")), {"canonical+": ["visible"]}
                )
            run.assert_not_called()
            mapping_file.write_text('{"visible": null}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Invalid repository mapping"):
                load_repo_mapping(Path("/workspace"), mapping_file)

    @patch("dwyu.apply_fixes_new.core.subprocess.run")
    def test_custom_bazel_and_startup_args_for_mapping(self, run: Mock) -> None:
        run.return_value.stdout = "{}"
        load_repo_mapping(Path("/workspace"), None, "/custom/bazel", ("--batch",))
        self.assertEqual(run.call_args.args[0], ["/custom/bazel", "--batch", "mod", "dump_repo_mapping", ""])


class VisibilityTest(unittest.TestCase):
    def test_visibility_progress_counts_headers_not_candidates(self) -> None:
        for count in (0, 24, 26, 50):
            headers = [
                UnresolvedHeader(f"//pkg:target_{n}", f"{n}.h", ("//dep:first", "//dep:second"), "deps")
                for n in range(count)
            ]
            query = Mock(return_value=False)
            with self.subTest(count=count), self.assertLogs("dwyu.apply_fixes_new.core", level="INFO") as logs:
                grouped, unresolved = recheck_visibility(
                    Path("/workspace"), headers, {}, query, planned_fixes_applied=True
                )
            self.assertEqual(grouped, {})
            self.assertEqual(unresolved, headers)
            self.assertEqual(query.call_count, count * 2)
            self.assertEqual(
                [message.removeprefix("INFO:dwyu.apply_fixes_new.core:") for message in logs.output],
                [f"Rechecking visibility for {count} unresolved header(s)."]
                + [f"Visibility rechecks: {n}/{count} headers." for n in range(25, count + 1, 25)],
            )

    def test_query_failure_leaves_planned_fixes_applied(self) -> None:
        workspace = Path("/workspace")
        planned = {
            workspace / name / "BUILD": [
                FixInstruction(target=f"//{name}:consumer", operation="add", attribute="deps", dependencies=("//:dep",))
            ]
            for name in ("first", "second")
        }
        headers = [UnresolvedHeader("//first:consumer", "missing.h", ("//:candidate",), "deps")]
        args = argparse.Namespace(
            jobs=1,
            bazel="bazel",
            bazel_args="",
            bazel_startup_args="",
            check_visibility=True,
            bep=Path("events.json"),
            repo_mapping=None,
            buildozer=None,
            fix_unused_deps=False,
            fix_deps_which_should_be_private=False,
            fix_missing_deps=True,
            fix_all=False,
            dry_run=False,
            verbose=False,
        )
        with (
            patch("dwyu.apply_fixes_new.core.workspace_from_environment", return_value=workspace),
            patch("dwyu.apply_fixes_new.core.resolve_input_path", return_value=workspace / "events.json"),
            patch("dwyu.apply_fixes_new.core.load_repo_mapping", return_value={}),
            patch("dwyu.apply_fixes_new.core.get_buildozer_binary", return_value="/bin/buildozer"),
            patch("dwyu.apply_fixes_new.core.discover_fix_files", return_value=set()),
            patch("dwyu.apply_fixes_new.core.load_fixes", return_value=(planned, headers)),
            patch("dwyu.apply_fixes_new.core.apply_build_file", return_value=[]) as apply,
            patch("dwyu.apply_fixes_new.core.check_visibility", side_effect=ValueError("query failed")),
            self.assertRaisesRegex(ValueError, "query failed"),
        ):
            run(args)
        self.assertEqual(
            {call.args[2][0].target for call in apply.call_args_list},
            {"//first:consumer", "//second:consumer"},
        )

    @patch("dwyu.apply_fixes_new.core.subprocess.run")
    def test_query_arguments_and_failures(self, run: Mock) -> None:
        run.return_value.stdout = "//dep:visible\n"
        self.assertTrue(
            check_visibility(
                Path("/workspace"),
                "/custom/bazel",
                ("--batch",),
                ("--keep_going", "--some=two words"),
                "//pkg:target",
                "//dep:visible",
            )
        )
        run.assert_called_once_with(
            [
                "/custom/bazel",
                "--batch",
                "query",
                "--keep_going",
                "--some=two words",
                'visible("//pkg:target", "//dep:visible")',
            ],
            cwd=Path("/workspace"),
            capture_output=True,
            text=True,
            check=True,
        )
        run.return_value.stdout = ""
        self.assertFalse(check_visibility(Path("/workspace"), "bazel", (), (), "//pkg:target", "//dep:hidden"))
        run.side_effect = subprocess.CalledProcessError(1, ["bazel"], stderr="query error")
        with self.assertRaisesRegex(ValueError, "query error"):
            check_visibility(Path("/workspace"), "bazel", (), (), "//pkg:target", "//dep:hidden")

    def test_rechecks_only_unresolved_candidates_and_stops_at_first_visible(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir).resolve()
            package = workspace / "pkg"
            package.mkdir()
            (package / "BUILD").touch()
            plan = workspace / "plan.json"
            plan.write_text(
                json.dumps(
                    {
                        "target": "//pkg:consumer",
                        "add": {},
                        "move": [],
                        "remove": {},
                        "unresolved_headers": [
                            {
                                "header": "a.h",
                                "attribute": "deps",
                                "candidates_with_failed_visibility_check": [
                                    "//dep:first",
                                    "//dep:second",
                                    "//dep:third",
                                ],
                            },
                            {
                                "header": "b.h",
                                "attribute": "deps",
                                "candidates_with_failed_visibility_check": ["//dep:hidden"],
                            },
                            {
                                "header": "c.h",
                                "attribute": "deps",
                                "candidates_with_failed_visibility_check": [],
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            visible = Mock(side_effect=lambda _target, dep: dep == "//dep:second")
            options = {
                "fix_unused_deps": False,
                "fix_deps_which_should_be_private": False,
                "fix_missing_deps": True,
                "fix_all": False,
            }
            planned, headers = load_fixes({plan}, workspace, {}, **options)
            candidates = [header for header in headers if header.candidates]
            grouped, unresolved = recheck_visibility(
                workspace, candidates, planned, visible, planned_fixes_applied=True
            )
            self.assertEqual(
                grouped[package / "BUILD"],
                [
                    FixInstruction(
                        target="//pkg:consumer", operation="add", attribute="deps", dependencies=("//dep:second",)
                    )
                ],
            )
            self.assertEqual([entry.header for entry in unresolved], ["b.h"])
            self.assertEqual([entry.header for entry in headers if not entry.candidates], ["c.h"])
            self.assertEqual(
                [call.args[1] for call in visible.call_args_list], ["//dep:first", "//dep:second", "//dep:hidden"]
            )

    def test_shared_provider_is_added_as_public_dependency(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir).resolve()
            (workspace / "BUILD").touch()
            headers = [
                UnresolvedHeader("//:consumer", "a.h", ("//dep:shared",), "deps"),
                UnresolvedHeader("//:consumer", "b.h", ("//dep:shared",), "implementation_deps"),
                UnresolvedHeader("//:consumer", "c.h", ("//dep:private",), "implementation_deps"),
            ]
            grouped, unresolved = recheck_visibility(
                workspace, headers, {}, lambda _target, _dep: True, planned_fixes_applied=True
            )
            self.assertEqual(unresolved, [])
            self.assertEqual(
                grouped[workspace / "BUILD"],
                [
                    FixInstruction(
                        target="//:consumer",
                        operation="add",
                        attribute="deps",
                        dependencies=("//dep:shared",),
                    ),
                    FixInstruction(
                        target="//:consumer",
                        operation="add",
                        attribute="implementation_deps",
                        dependencies=("//dep:private",),
                    ),
                ],
            )


class FixLoadingTest(unittest.TestCase):
    def test_external_dependencies_are_mapped_in_fix_instructions(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir).resolve()
            package = workspace / "pkg"
            package.mkdir()
            (package / "BUILD").touch()
            fix_file = workspace / "plan.json"
            fix_file.write_text(
                json.dumps(
                    {
                        "target": "@@//pkg:consumer",
                        "add": {
                            "deps": ["@@repo++extension+repo//include:lib~test", "@@//dep:lib~test"],
                            "implementation_deps": ["@@repo+//:private"],
                        },
                        "move": [],
                        "remove": {"deps": ["@repo//:unused"], "implementation_deps": ["@@repo+//:old"]},
                    }
                ),
                encoding="utf-8",
            )

            grouped, _ = load_fixes(
                {fix_file},
                workspace,
                {"repo++extension+repo": ["extension"], "repo+": ["repo"]},
                fix_unused_deps=False,
                fix_deps_which_should_be_private=False,
                fix_missing_deps=False,
                fix_all=True,
            )

            self.assertEqual(
                grouped[package / "BUILD"],
                [
                    FixInstruction(
                        target="//pkg:consumer",
                        operation="add",
                        attribute="deps",
                        dependencies=("//dep:lib~test", "@extension//include:lib~test"),
                    ),
                    FixInstruction(
                        target="//pkg:consumer",
                        operation="add",
                        attribute="implementation_deps",
                        dependencies=("@repo//:private",),
                    ),
                    FixInstruction(
                        target="//pkg:consumer",
                        operation="remove",
                        attribute="deps",
                        dependencies=("@repo//:unused",),
                    ),
                    FixInstruction(
                        target="//pkg:consumer",
                        operation="remove",
                        attribute="implementation_deps",
                        dependencies=("@repo//:old",),
                    ),
                ],
            )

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
                        "move": [],
                        "remove": {"deps": [], "implementation_deps": ["//dep:old"]},
                    }
                ),
                encoding="utf-8",
            )

            grouped, _ = load_fixes(
                {fix_file},
                workspace,
                {},
                fix_unused_deps=False,
                fix_deps_which_should_be_private=False,
                fix_missing_deps=False,
                fix_all=True,
            )

            self.assertEqual(
                grouped[package / "BUILD"],
                [
                    FixInstruction(
                        target="//pkg:consumer",
                        operation="add",
                        attribute="deps",
                        dependencies=("//dep:one",),
                    ),
                    FixInstruction(
                        target="//pkg:consumer",
                        operation="remove",
                        attribute="implementation_deps",
                        dependencies=("//dep:old",),
                    ),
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
                        "add": {
                            "deps": ["//dep:missing"],
                            "implementation_deps": ["//dep:other"],
                        },
                        "move": [
                            {
                                "from": "deps",
                                "to": "implementation_deps",
                                "values": ["//dep:private", "@@repo+//:private"],
                            }
                        ],
                        "remove": {
                            "deps": ["//dep:unused"],
                            "implementation_deps": ["//dep:old"],
                        },
                    }
                ),
                encoding="utf-8",
            )

            grouped, _ = load_fixes(
                {fix_file},
                workspace,
                {"repo+": ["repo"]},
                fix_unused_deps=False,
                fix_deps_which_should_be_private=True,
                fix_missing_deps=False,
                fix_all=False,
            )

            self.assertEqual(
                grouped[package / "BUILD"],
                [
                    FixInstruction(
                        target="//pkg:consumer",
                        operation="move",
                        attribute="deps",
                        destination_attribute="implementation_deps",
                        dependencies=("//dep:private", "@repo//:private"),
                    ),
                ],
            )

            for flag, expected in (
                ("fix_missing_deps", [("add", "deps"), ("add", "implementation_deps")]),
                ("fix_unused_deps", [("remove", "deps"), ("remove", "implementation_deps")]),
            ):
                with self.subTest(flag=flag):
                    options = {
                        "fix_unused_deps": False,
                        "fix_deps_which_should_be_private": False,
                        "fix_missing_deps": False,
                        "fix_all": False,
                    }
                    options[flag] = True
                    selected, _ = load_fixes({fix_file}, workspace, {"repo+": ["repo"]}, **options)
                    self.assertEqual([(i.operation, i.attribute) for i in selected[package / "BUILD"]], expected)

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
                            "move": [],
                            "remove": {"deps": [], "implementation_deps": []},
                        }
                    ),
                    encoding="utf-8",
                )

            with self.assertRaisesRegex(ValueError, "Conflicting fixes"):
                load_fixes(
                    {first, second},
                    workspace,
                    {},
                    fix_unused_deps=False,
                    fix_deps_which_should_be_private=False,
                    fix_missing_deps=True,
                    fix_all=False,
                )

    def test_unresolved_headers_are_validated_and_part_of_conflict_detection(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir).resolve()
            first = workspace / "first.json"
            second = workspace / "second.json"
            plan = {
                "target": "//pkg:consumer",
                "add": {},
                "move": [],
                "remove": {},
                "unresolved_headers": [
                    {
                        "header": "missing.h",
                        "attribute": "deps",
                        "candidates_with_failed_visibility_check": ["@@repo+//:one"],
                    }
                ],
            }
            first.write_text(json.dumps(plan), encoding="utf-8")
            plan["unresolved_headers"][0]["candidates_with_failed_visibility_check"] = ["@@repo+//:two"]
            second.write_text(json.dumps(plan), encoding="utf-8")
            options = {
                "fix_unused_deps": False,
                "fix_deps_which_should_be_private": False,
                "fix_missing_deps": True,
                "fix_all": False,
            }
            with self.assertRaisesRegex(ValueError, "Conflicting fixes"):
                load_fixes({first, second}, workspace, {"repo+": ["repo"]}, **options)

            for invalid in (
                None,
                {},
                [{"header": "missing.h"}],
                [
                    {
                        "header": "missing.h",
                        "attribute": "deps",
                        "candidates_with_failed_visibility_check": [42],
                    }
                ],
                [
                    {
                        "header": "missing.h",
                        "attribute": "other",
                        "candidates_with_failed_visibility_check": [],
                    }
                ],
                [{"header": "missing.h", "candidates_with_failed_visibility_check": []}],
            ):
                with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "Invalid unresolved headers"):
                    plan["unresolved_headers"] = invalid
                    second.write_text(json.dumps(plan), encoding="utf-8")
                    load_fixes({second}, workspace, {}, **options)

    def test_move_supports_other_attributes_and_rejects_malformed_plans(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir).resolve()
            package = workspace / "pkg"
            package.mkdir()
            (package / "BUILD").touch()
            fix_file = workspace / "plan.json"
            plan = {
                "target": "//pkg:consumer",
                "add": {},
                "move": [
                    {"from": "runtime_deps", "to": "exports", "values": ["@@//dep:one"]},
                    {"from": "exports", "to": "api_deps", "values": ["//dep:one"]},
                ],
                "remove": {},
            }
            options = {
                "fix_unused_deps": False,
                "fix_deps_which_should_be_private": True,
                "fix_missing_deps": False,
                "fix_all": False,
            }
            fix_file.write_text(json.dumps(plan), encoding="utf-8")
            grouped, _ = load_fixes({fix_file}, workspace, {}, **options)
            self.assertEqual(
                grouped[package / "BUILD"],
                [
                    FixInstruction(
                        target="//pkg:consumer",
                        operation="move",
                        attribute="runtime_deps",
                        destination_attribute="exports",
                        dependencies=("//dep:one",),
                    ),
                    FixInstruction(
                        target="//pkg:consumer",
                        operation="move",
                        attribute="exports",
                        destination_attribute="api_deps",
                        dependencies=("//dep:one",),
                    ),
                ],
            )
            for invalid_move in (
                {"from": "runtime_deps", "values": ["//dep:one"]},
                {"from": "runtime_deps", "to": "exports", "values": [42]},
                {"from": "runtime_deps", "to": "runtime_deps", "values": ["//dep:one"]},
            ):
                with self.subTest(move=invalid_move):
                    plan["move"] = [invalid_move]
                    fix_file.write_text(json.dumps(plan), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "Invalid move"):
                        load_fixes({fix_file}, workspace, {}, **options)


class BepDiscoveryTest(unittest.TestCase):
    def test_missing_output_group_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir).resolve()
            bep = workspace / "bep.json"
            events = [
                {"started": {"workspaceDirectory": str(workspace)}},
                {"optionsParsed": {"cmdLine": ["--output_groups=dwyu_fixes"]}},
                {
                    "id": {
                        "targetCompleted": {
                            "label": "@@//pkg:lib",
                            "aspect": "//dwyu/cc/plan_fixes:aspect.bzl%dwyu_cc_plan_fixes",
                        }
                    },
                    "completed": {"success": True},
                },
                {"finished": {"exitCode": {"name": "SUCCESS"}}},
                {"lastMessage": {"id": "last"}},
            ]

            bep.write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "does not contain the dwyu_fixes output group"):
                discover_fix_files(bep, workspace)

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

            self.assertEqual(resolve_input_path(Path("events.json"), working_directory), bep)


class BuildozerTest(unittest.TestCase):
    @patch("dwyu.apply_fixes_new.core.subprocess.run")
    def test_preserves_canonical_external_labels_in_buildozer_commands(self, run: Mock) -> None:
        run.return_value.returncode = 0
        run.return_value.stdout = ""
        run.return_value.stderr = ""
        label = "@@repo+//pkg:lib"

        apply_build_file(
            Path("/workspace"),
            "/bin/buildozer",
            [
                FixInstruction(target="//pkg:target", operation="add", attribute="deps", dependencies=(label,)),
                FixInstruction(target="//pkg:target", operation="remove", attribute="deps", dependencies=(label,)),
            ],
            dry_run=False,
            verbose=False,
        )

        for call in run.call_args_list:
            self.assertIn("-shorten_labels=false", call.args[0])
            self.assertTrue(any(label in argument for argument in call.args[0]))

    @patch("dwyu.apply_fixes_new.core.subprocess.run")
    def test_runs_instructions_sequentially_and_collects_failures(self, run: Mock) -> None:
        run.return_value.returncode = 2
        run.return_value.stdout = ""
        run.return_value.stderr = "target not editable"
        instructions = [
            FixInstruction(target="//pkg:target", operation="add", attribute="deps", dependencies=("//dep:one",)),
            FixInstruction(target="//pkg:target", operation="remove", attribute="deps", dependencies=("//dep:old",)),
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
        self.assertEqual(outcomes[0].stderr, "target not editable")

    @patch("dwyu.apply_fixes_new.core.subprocess.run")
    def test_preserves_labels_for_removal_and_move(self, run: Mock) -> None:
        run.return_value.returncode = 0
        run.return_value.stdout = ""
        run.return_value.stderr = ""

        apply_build_file(
            Path("/workspace"),
            "/bin/buildozer",
            [
                FixInstruction(
                    target="//pkg/nested:target",
                    operation="remove",
                    attribute="deps",
                    dependencies=("//pkg/nested:same", "//dep/nested:old", "@repo//dep/nested:external"),
                ),
                FixInstruction(
                    target="//pkg/nested:target",
                    operation="move",
                    attribute="runtime_deps",
                    destination_attribute="exports",
                    dependencies=("//pkg/nested:same", "//dep/nested:old", "@@repo+//dep/nested:external"),
                ),
            ],
            dry_run=False,
            verbose=False,
        )

        for call in run.call_args_list:
            self.assertIn("//pkg/nested:same //dep/nested:old", call.args[0][2])
            self.assertEqual(call.args[0][3], "//pkg/nested:target")
        self.assertIn("@repo//dep/nested:external", run.call_args_list[0].args[0][2])
        self.assertEqual(
            run.call_args.args[0][2],
            "move runtime_deps exports //pkg/nested:same //dep/nested:old @@repo+//dep/nested:external",
        )

    def test_summary_logs_copyable_commands(self) -> None:
        command = ["/bin/buildozer", "remove deps //dep:old", "//pkg:target"]
        summary = Summary([CommandOutcome(command, 2, "remove", "deps")])

        with self.assertLogs("dwyu.apply_fixes_new.summary", level="WARNING") as logs:
            summary.print_summary()

        self.assertIn("/bin/buildozer 'remove deps //dep:old' //pkg:target", "\n".join(logs.output))
        self.assertNotIn(str(command), "\n".join(logs.output))

    def test_failed_add_commands_are_reported_once_by_exit_code(self) -> None:
        for returncode in (2, 3):
            with self.subTest(returncode=returncode):
                command = ["buildozer", "add deps //missing:dep", "//pkg:target"]
                summary = Summary([CommandOutcome(command, returncode, "add", "deps")])
                with self.assertLogs("dwyu.apply_fixes_new.summary", level="WARNING") as logs:
                    summary.print_summary()
                output = "\n".join(logs.output)
                self.assertIn(f"exit code {returncode}", output)
                self.assertEqual(output.count("buildozer 'add deps //missing:dep' //pkg:target"), 1)

    def test_unresolved_headers_are_grouped_by_candidate_availability(self) -> None:
        missing = UnresolvedHeader("//pkg:target", "missing.h", (), "deps")
        invisible = UnresolvedHeader("//pkg:target", "invisible.h", ("//dep:first", "//dep:second"), "deps")
        for entries in ([missing], [invisible], [missing, invisible]):
            for checked in (False, True):
                with (
                    self.subTest(entries=entries, checked=checked),
                    self.assertLogs("dwyu.apply_fixes_new.summary", level="WARNING") as logs,
                ):
                    Summary(unresolved_headers=entries, visibility_checked=checked).print_summary()
                output = "\n".join(logs.output)
                self.assertEqual("No dependency candidates found" in output, missing in entries)
                self.assertEqual(
                    "failed the fixes planning aspect's simplified visibility check" in output,
                    invisible in entries and not checked,
                )
                self.assertEqual(
                    "they are not visible to the target under inspection" in output, invisible in entries and checked
                )
                self.assertEqual("--check-visibility" in output, invisible in entries and not checked)
                if missing in entries:
                    self.assertIn("//pkg:target: missing.h", output)
                if invisible in entries:
                    self.assertIn("//pkg:target: invisible.h", output)
                    self.assertIn("//dep:first", output)
                    self.assertIn("//dep:second", output)

    def test_summary_combines_failures_from_both_phases(self) -> None:
        workspace = Path("/workspace")
        planned = {
            workspace / "BUILD": [
                FixInstruction(target="//:target", operation="remove", attribute="deps", dependencies=("//dep:old",))
            ]
        }
        recovered = {
            workspace / "BUILD": [
                FixInstruction(target="//:target", operation="add", attribute="deps", dependencies=("//dep:new",))
            ]
        }
        missing = UnresolvedHeader("//:target", "missing.h", (), "deps")
        candidate = UnresolvedHeader("//:target", "visible.h", ("//dep:new",), "deps")
        args = argparse.Namespace(
            jobs=1,
            bazel="bazel",
            bazel_args="",
            bazel_startup_args="",
            check_visibility=True,
            bep=Path("events.json"),
            repo_mapping=None,
            buildozer=None,
            fix_unused_deps=False,
            fix_deps_which_should_be_private=False,
            fix_missing_deps=True,
            fix_all=False,
            dry_run=False,
            verbose=False,
        )
        with (
            patch("dwyu.apply_fixes_new.core.workspace_from_environment", return_value=workspace),
            patch("dwyu.apply_fixes_new.core.resolve_input_path", return_value=workspace / "events.json"),
            patch("dwyu.apply_fixes_new.core.load_repo_mapping", return_value={}),
            patch("dwyu.apply_fixes_new.core.get_buildozer_binary", return_value="/bin/buildozer"),
            patch("dwyu.apply_fixes_new.core.discover_fix_files", return_value=set()),
            patch("dwyu.apply_fixes_new.core.load_fixes", return_value=(planned, [missing, candidate])),
            patch("dwyu.apply_fixes_new.core.recheck_visibility", return_value=(recovered, [])) as recheck,
            patch(
                "dwyu.apply_fixes_new.core.apply_build_file",
                side_effect=[
                    [CommandOutcome(["planned-failure"], 2, "remove", "deps")],
                    [CommandOutcome(["recovered-failure"], 3, "add", "deps")],
                ],
            ),
            self.assertLogs("dwyu.apply_fixes_new.summary", level="WARNING") as logs,
        ):
            self.assertEqual(run(args), 0)
        self.assertEqual(recheck.call_args.args[1], [candidate])
        output = "\n".join(logs.output)
        self.assertIn("planned-failure", output)
        self.assertIn("recovered-failure", output)
        self.assertIn("missing.h", output)

    def test_failed_dependency_add_is_reported_without_failure(self) -> None:
        workspace = Path("/workspace")
        grouped = {
            workspace / "BUILD": [
                FixInstruction(target="//:target", operation="add", attribute="deps", dependencies=("//missing:dep",))
            ]
        }
        args = argparse.Namespace(
            jobs=1,
            bazel="bazel",
            bazel_args="",
            bazel_startup_args="",
            check_visibility=False,
            bep=Path("events.json"),
            repo_mapping=None,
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
            patch("dwyu.apply_fixes_new.core.resolve_input_path", return_value=Path("/workspace/events.json")),
            patch("dwyu.apply_fixes_new.core.load_repo_mapping", return_value={}),
            patch("dwyu.apply_fixes_new.core.get_buildozer_binary", return_value="/bin/buildozer"),
            patch("dwyu.apply_fixes_new.core.discover_fix_files", return_value=set()),
            patch("dwyu.apply_fixes_new.core.load_fixes", return_value=(grouped, [])),
            patch("dwyu.apply_fixes_new.core.subprocess.run", return_value=result),
            self.assertLogs("dwyu.apply_fixes_new.summary", level="WARNING") as logs,
        ):
            self.assertEqual(run(args), 0)

        self.assertIn("exit code 2", "\n".join(logs.output))
        self.assertIn("unknown target", "\n".join(logs.output))

    def test_unresolved_headers_are_reported_only_when_fixing_missing_deps(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir).resolve()
            plan = workspace / "plan.json"
            plan.write_text(
                json.dumps(
                    {
                        "target": "@@//pkg:consumer",
                        "add": {},
                        "move": [],
                        "remove": {},
                        "unresolved_headers": [
                            {
                                "header": "z.h",
                                "attribute": "deps",
                                "candidates_with_failed_visibility_check": [],
                            },
                            {
                                "header": "a.h",
                                "attribute": "deps",
                                "candidates_with_failed_visibility_check": ["@@repo+//:second", "@@//dep:first"],
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            args = argparse.Namespace(
                jobs=1,
                bazel="bazel",
                bazel_args="",
                bazel_startup_args="",
                check_visibility=False,
                bep=Path("events.json"),
                repo_mapping=None,
                buildozer=None,
                fix_unused_deps=True,
                fix_deps_which_should_be_private=False,
                fix_missing_deps=False,
                fix_all=False,
                dry_run=True,
                verbose=False,
            )
            with (
                patch("dwyu.apply_fixes_new.core.workspace_from_environment", return_value=workspace),
                patch("dwyu.apply_fixes_new.core.resolve_input_path", return_value=workspace / "events.json"),
                patch("dwyu.apply_fixes_new.core.load_repo_mapping", return_value={"repo+": ["repo"]}),
                patch("dwyu.apply_fixes_new.core.get_buildozer_binary", return_value="/bin/buildozer"),
                patch("dwyu.apply_fixes_new.core.discover_fix_files", return_value={plan}),
                patch("dwyu.apply_fixes_new.core.subprocess.run") as buildozer,
            ):
                for fix_kind, check_visibility, expect_headers in (
                    ("fix_unused_deps", False, False),
                    ("fix_unused_deps", True, False),
                    ("fix_deps_which_should_be_private", False, False),
                    ("fix_missing_deps", False, True),
                    ("fix_all", False, True),
                ):
                    args.fix_unused_deps = False
                    args.fix_deps_which_should_be_private = False
                    args.fix_missing_deps = False
                    args.fix_all = False
                    setattr(args, fix_kind, True)
                    args.check_visibility = check_visibility
                    with (
                        self.subTest(fix_kind=fix_kind, check_visibility=check_visibility),
                        self.assertLogs("dwyu.apply_fixes_new.summary", level="INFO") as logs,
                    ):
                        self.assertEqual(run(args), 0)
                    output = "\n".join(logs.output)
                    for text in (
                        "//pkg:consumer: a.h",
                        "//dep:first",
                        "@repo//:second",
                        "//pkg:consumer: z.h",
                        "No dependency candidates found",
                        "failed the fixes planning aspect's simplified visibility check",
                        "--check-visibility",
                    ):
                        self.assertEqual(text in output, expect_headers, text)
                buildozer.assert_not_called()

    @patch("dwyu.apply_fixes_new.core.subprocess.run")
    def test_dry_run_uses_buildozer_stdout_mode(self, run: Mock) -> None:
        instructions = [
            FixInstruction(target="//pkg:target", operation="add", attribute="deps", dependencies=("//dep:one",))
        ]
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

        self.assertEqual(run.call_args.args[0][:3], ["/bin/buildozer", "-shorten_labels=false", "-stdout"])
        self.assertEqual(outcomes[0].stdout, "updated BUILD contents\n")


if __name__ == "__main__":
    unittest.main()
