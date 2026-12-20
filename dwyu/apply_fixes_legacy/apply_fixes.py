import json
import logging
from argparse import Namespace
from os import environ
from pathlib import Path
from shutil import which

from python.runfiles import Runfiles

from dwyu.apply_fixes_legacy.bazel_query import BazelQuery
from dwyu.apply_fixes_legacy.buildozer_executor import BuildozerExecutor
from dwyu.apply_fixes_legacy.get_dwyu_reports import gather_reports, get_reports_search_dir
from dwyu.apply_fixes_legacy.search_missing_deps import search_missing_deps
from dwyu.apply_fixes_legacy.utils import args_string_to_list

log = logging.getLogger()

# Bazel sets this environment for 'bazel run' to document the workspace root
WORKSPACE_ENV_VAR = "BUILD_WORKSPACE_DIRECTORY"

# From https://registry.bazel.build/modules/buildozer
BUNDLED_BUILDOZER = "buildozer_binary/buildozer.exe"


class RequestedFixes:
    def __init__(self, main_args: Namespace) -> None:
        self.remove_unused_deps = main_args.fix_unused_deps or main_args.fix_all
        self.move_private_deps_to_impl_deps = main_args.fix_deps_which_should_be_private or main_args.fix_all
        self.add_missing_deps = main_args.fix_missing_deps or main_args.fix_all


def check_bazel_available(bazel: str) -> bool:
    if not which(bazel):
        log.fatal(f"ERROR: '{bazel}' was not found or is not executable.")
        return False
    return True


def get_buildozer_binary(custom_binary: Path | None) -> str | None:
    if custom_binary:
        if not custom_binary.is_file():
            log.fatal(f"ERROR: The provided buildozer binary '{custom_binary}' does not exist.")
            return None
        return str(custom_binary)

    runfiles = Runfiles.Create()
    binary = runfiles.Rlocation(BUNDLED_BUILDOZER)
    if not binary or not Path(binary).is_file():
        log.fatal(f"ERROR: Failed to discover the bundled buildozer binary. '{binary}' does not exist.")
        return None
    return binary


def get_workspace(main_args: Namespace) -> Path | None:
    if main_args.workspace:
        return main_args.workspace

    workspace_root = environ.get(WORKSPACE_ENV_VAR)
    if not workspace_root:
        return None
    return Path(workspace_root)


def add_discovered_deps(
    extra_public_deps: list[str],
    extra_private_deps: list[str],
    target: str,
    buildozer: BuildozerExecutor,
    use_impl_deps: bool,
) -> None:
    add_to_deps = extra_public_deps
    add_to_impl_deps = []
    if use_impl_deps:
        add_to_impl_deps = [dep for dep in extra_private_deps if dep not in add_to_deps]
    else:
        add_to_deps.extend(extra_private_deps)

    if add_to_deps:
        buildozer.execute(task=f"add deps {' '.join(list(set(add_to_deps)))}", target=target)
    if add_to_impl_deps:
        buildozer.execute(task=f"add implementation_deps {' '.join(list(set(add_to_impl_deps)))}", target=target)


def perform_fixes(
    bazel_query: BazelQuery, buildozer: BuildozerExecutor, report: Path, requested_fixes: RequestedFixes
) -> None:
    with report.open(encoding="utf-8") as report_in:
        content = json.load(report_in)
        target = content["analyzed_target"]
        buildozer_target = buildozer.adapt_target_to_platform(target)

        if requested_fixes.move_private_deps_to_impl_deps:
            deps_which_should_be_private = buildozer.adapt_targets_to_platform(content["deps_which_should_be_private"])
            if deps_which_should_be_private:
                buildozer.execute(
                    task=f"move deps implementation_deps {' '.join(deps_which_should_be_private)}",
                    target=buildozer_target,
                )

        if requested_fixes.add_missing_deps:
            # Do not adapt the added targets to the platform. In BUILD files one should universally use the UNIX style.
            # Buildozer adds the dependencies purely via string replacement without handling them like a path.
            discovered_missing_public_deps = search_missing_deps(
                bazel_query=bazel_query,
                target=target,
                headers_without_direct_dep=content["public_includes_without_dep"],
            )
            discovered_missing_private_deps = search_missing_deps(
                bazel_query=bazel_query,
                target=target,
                headers_without_direct_dep=content["private_includes_without_dep"],
            )
            add_discovered_deps(
                extra_public_deps=discovered_missing_public_deps,
                extra_private_deps=discovered_missing_private_deps,
                target=buildozer_target,
                buildozer=buildozer,
                use_impl_deps=content["use_implementation_deps"],
            )

        if requested_fixes.remove_unused_deps:
            if unused_deps := buildozer.adapt_targets_to_platform(content["unused_deps"]):
                buildozer.execute(task=f"remove deps {' '.join(unused_deps)}", target=buildozer_target)
            if unused_impl_deps := buildozer.adapt_targets_to_platform(content["unused_implementation_deps"]):
                buildozer.execute(
                    task=f"remove implementation_deps {' '.join(unused_impl_deps)}", target=buildozer_target
                )


def main(args: Namespace) -> int:
    if args.verbose:
        log.setLevel(logging.DEBUG)

    if not check_bazel_available(args.bazel):
        return 1

    buildozer_binary = get_buildozer_binary(args.buildozer)
    if not buildozer_binary:
        return 1

    workspace = get_workspace(args)
    if not workspace:
        log.fatal(
            "ERROR: "
            f"No workspace was explicitly provided and environment variable '{WORKSPACE_ENV_VAR}' is not available."
        )
        return 1
    log.debug(f"Workspace: '{workspace}'")

    reports_search_dir = get_reports_search_dir(main_args=args, workspace_root=workspace)
    log.debug(f"Reports search directory: '{reports_search_dir}'")

    reports = gather_reports(main_args=args, search_path=reports_search_dir)
    if not reports:
        log.fatal(
            """
ERROR: Did not find any DWYU report files.
Did you forget to run DWYU beforehand?
Maybe the tool used the wrong output directory, have a look at the apply_fixes CLI options via '--help'.
        """.strip()
        )
        return 1

    bazel_query = BazelQuery(
        workspace=workspace,
        bazel=args.bazel,
        use_cquery=args.use_cquery,
        query_args=args_string_to_list(args.bazel_args),
        startup_args=args_string_to_list(args.bazel_startup_args),
    )
    buildozer_executor = BuildozerExecutor(
        binary=buildozer_binary,
        buildozer_args=args_string_to_list(args.buildozer_args),
        workspace=workspace,
        dry=args.dry_run,
    )
    for report in reports:
        log.debug(f"Processing report file '{report}'")
        perform_fixes(
            report=report, bazel_query=bazel_query, buildozer=buildozer_executor, requested_fixes=RequestedFixes(args)
        )
    buildozer_executor.summary.print_summary()

    return 0
