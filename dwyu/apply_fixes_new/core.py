from __future__ import annotations

import json
import logging
import os
import re
import shlex
import shutil
import subprocess
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from platform import system
from typing import Any
from urllib.parse import urlsplit
from urllib.request import url2pathname

from python.runfiles import Runfiles

from dwyu.apply_fixes_new.summary import CommandOutcome, Summary

ASPECT = "//dwyu/cc/plan_fixes:aspect.bzl%dwyu_cc_plan_fixes"
OUTPUT_GROUP = "dwyu_fixes"
BUNDLED_BUILDOZER = "buildozer_binary/buildozer.exe"
ATTRIBUTES = ("deps", "implementation_deps")
OPERATIONS = (
    ("add", "deps"),
    ("add", "implementation_deps"),
    ("remove", "deps"),
    ("remove", "implementation_deps"),
)
LABEL = re.compile(r"//([A-Za-z0-9_./+~=-]*):([A-Za-z0-9_./+=@-]+)\Z")
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class FixInstruction:
    target: str
    operation: str
    attribute: str
    dependencies: tuple[str, ...]


def workspace_from_environment() -> Path:
    workspace_value = os.environ.get("BUILD_WORKSPACE_DIRECTORY")
    if not workspace_value:
        raise ValueError("BUILD_WORKSPACE_DIRECTORY is not set; run this tool with 'bazel run'")
    workspace = Path(workspace_value).resolve(strict=True)
    if not workspace.is_dir():
        raise ValueError(f"Workspace is not a directory: {workspace}")
    return workspace


def resolve_bep_path(bep: Path, working_directory: Path | None = None) -> Path:
    """Resolve relative BEP paths from the directory where `bazel run` was invoked."""
    if not bep.is_absolute():
        if working_directory is None:
            working_directory = Path(os.environ.get("BUILD_WORKING_DIRECTORY", Path.cwd()))
        bep = working_directory / bep
    return bep.resolve(strict=True)


def get_buildozer_binary(custom_binary: str | None) -> str:
    if custom_binary:
        binary = shutil.which(custom_binary)
        if binary is None:
            raise ValueError(f"Cannot find buildozer: {custom_binary}")
        return str(Path(binary).resolve(strict=True))

    runfiles = Runfiles.Create()
    binary = runfiles.Rlocation(BUNDLED_BUILDOZER)
    if not binary or not Path(binary).is_file():
        raise ValueError(f"Failed to discover the bundled buildozer binary: {binary}")
    return str(Path(binary).resolve(strict=True))


def _validate_build(events: list[dict[str, Any]], workspace: Path) -> None:
    if not events or not events[-1].get("lastMessage"):
        raise ValueError("Incomplete BEP: missing last message")
    started = [event["started"] for event in events if "started" in event]
    if len(started) != 1 or Path(started[0]["workspaceDirectory"]).resolve() != workspace:
        raise ValueError("BEP workspace does not match BUILD_WORKSPACE_DIRECTORY")
    finished = [event["finished"] for event in events if "finished" in event]
    if len(finished) != 1 or finished[0].get("exitCode", {}).get("name") != "SUCCESS":
        raise ValueError("BEP build did not complete successfully")


def _fix_file_set_ids(events: list[dict[str, Any]]) -> list[str]:
    pending: list[str] = []
    matched_aspect = False
    matched_group = False
    for event in events:
        completed = event.get("completed")
        target = event.get("id", {}).get("targetCompleted", {})
        if completed is None or ASPECT not in target.get("aspect", ""):
            continue
        matched_aspect = True
        if not completed.get("success"):
            raise ValueError(f"Fix aspect failed: {target}")
        for group in completed.get("outputGroup", []):
            if group.get("name") != OUTPUT_GROUP:
                continue
            matched_group = True
            if group.get("incomplete"):
                raise ValueError("Incomplete fix output group")
            pending.extend(file_set["id"] for file_set in group.get("fileSets", []))
    if not matched_aspect:
        raise ValueError("BEP does not contain the unused-fixes aspect")
    if not matched_group:
        raise ValueError(f"BEP does not contain the {OUTPUT_GROUP} output group")
    return pending


def discover_fix_files(bep: Path, workspace: Path) -> set[Path]:
    events = [json.loads(line) for line in bep.read_text(encoding="utf-8").splitlines()]
    _validate_build(events, workspace)
    file_sets = {
        event["id"]["namedSet"]["id"]: event["namedSetOfFiles"] for event in events if "namedSetOfFiles" in event
    }
    pending = _fix_file_set_ids(events)
    visited: set[str] = set()
    paths: set[Path] = set()
    while pending:
        file_set_id = pending.pop()
        if file_set_id in visited:
            continue
        visited.add(file_set_id)
        if file_set_id not in file_sets:
            raise ValueError(f"BEP is missing named file set {file_set_id}")
        file_set = file_sets[file_set_id]
        pending.extend(item["id"] for item in file_set.get("fileSets", []))
        for item in file_set.get("files", []):
            uri = urlsplit(item["uri"])
            if uri.scheme != "file" or uri.netloc not in ("", "localhost") or uri.query or uri.fragment:
                raise ValueError(f"Unsupported artifact URI: {item['uri']}")
            path = Path(url2pathname(uri.path))
            if not path.is_absolute():
                raise ValueError(f"Artifact URI is not absolute: {item['uri']}")
            paths.add(path.resolve(strict=True))
    return paths


def local_label(value: object) -> tuple[str, str]:
    if not isinstance(value, str):
        raise TypeError(f"Invalid label: {value!r}")
    if value.startswith("@@//"):
        value = value[2:]
    elif value.startswith("@//"):
        value = value[1:]
    match = LABEL.fullmatch(value)
    if not match or any(part in (".", "..", "") for group in match.groups() if group for part in group.split("/")):
        raise ValueError(f"Unsupported non-local or invalid label: {value!r}")
    return value, match.group(1)


def is_external_label(value: object) -> bool:
    """Recognize external-repository label syntax without validating the label."""
    return isinstance(value, str) and value.startswith("@") and "//" in value and not value.startswith(("@//", "@@//"))


def _adapt_label_to_platform(label: str) -> str:
    if system() == "Windows":
        return label.replace("//", "::ROOT::").replace("/", "\\").replace("::ROOT::", "//")
    return label


def _validate_instruction(item: object, path: Path) -> dict[str, Any]:
    if not isinstance(item, dict) or not isinstance(item.get("remove"), dict) or not isinstance(item.get("add"), dict):
        raise TypeError(f"Invalid fix instruction in {path}")
    for operation in ("remove", "add"):
        details = item[operation]
        if set(details) != set(ATTRIBUTES) or any(not isinstance(details[attr], list) for attr in ATTRIBUTES):
            raise ValueError(f"Invalid {operation} lists in {path}")
    return item


def _read_instructions(paths: set[Path]) -> dict[str, tuple[tuple[str, ...], ...]]:
    targets: dict[str, tuple[tuple[str, ...], ...]] = {}
    for path in sorted(paths):
        item = _validate_instruction(json.loads(path.read_text(encoding="utf-8")), path)
        removals = item["remove"]
        additions = item["add"]

        # Empty external reports require no edits, but nonempty ones are not editable here.
        target_value = item.get("target")
        if is_external_label(target_value) and not any(removals.values()) and not any(additions.values()):
            continue

        target, _ = local_label(target_value)
        values = tuple(
            tuple(sorted({local_label(dependency)[0] for dependency in item[operation][attribute]}))
            for operation, attribute in OPERATIONS
        )
        if target in targets and targets[target] != values:
            raise ValueError(f"Conflicting fixes for {target} across reports")
        targets[target] = values
    return targets


def _select_operations(
    values: tuple[tuple[str, ...], ...],
    *,
    fix_unused_deps: bool,
    fix_deps_which_should_be_private: bool,
    fix_missing_deps: bool,
    fix_all: bool,
) -> tuple[tuple[str, ...], ...]:
    if fix_all:
        return values

    add_deps, add_impl_deps, remove_deps, remove_impl_deps = values
    selected_add_deps = add_deps if fix_missing_deps else ()
    selected_add_impl_deps = add_impl_deps if fix_missing_deps else ()
    selected_remove_deps: set[str] = set()
    selected_remove_impl_deps: tuple[str, ...] = ()

    if fix_deps_which_should_be_private:
        # A move-to-private fix is represented by adding an implementation_dep and removing that same dep.
        moved_to_private = set(add_impl_deps).intersection(remove_deps)
        selected_add_impl_deps = tuple(sorted(set(selected_add_impl_deps).union(moved_to_private)))
        selected_remove_deps.update(moved_to_private)
    if fix_unused_deps:
        selected_remove_deps.update(set(remove_deps).difference(add_impl_deps))
        selected_remove_impl_deps = remove_impl_deps

    return (
        selected_add_deps,
        selected_add_impl_deps,
        tuple(sorted(selected_remove_deps)),
        selected_remove_impl_deps,
    )


def load_fixes(
    paths: set[Path],
    workspace: Path,
    *,
    fix_unused_deps: bool,
    fix_deps_which_should_be_private: bool,
    fix_missing_deps: bool,
    fix_all: bool,
) -> dict[Path, list[FixInstruction]]:
    """
    Validate plans and group edits by BUILD file to keep workers from racing.
    """
    grouped: dict[Path, list[FixInstruction]] = {}
    for target, raw_values in sorted(_read_instructions(paths).items()):
        values = _select_operations(
            raw_values,
            fix_unused_deps=fix_unused_deps,
            fix_deps_which_should_be_private=fix_deps_which_should_be_private,
            fix_missing_deps=fix_missing_deps,
            fix_all=fix_all,
        )
        if not any(values):
            continue
        _, package = local_label(target)
        directory = (workspace / package).resolve(strict=True)
        if not directory.is_relative_to(workspace):
            raise ValueError(f"Package is outside the workspace: {target}")
        build_file = directory / "BUILD.bazel"
        if not build_file.is_file():
            build_file = directory / "BUILD"
        build_file = build_file.resolve(strict=True)
        if not build_file.is_relative_to(workspace) or not build_file.is_file():
            raise ValueError(f"BUILD file is outside the workspace or invalid: {target}")

        for (operation, attribute), dependencies in zip(OPERATIONS, values, strict=True):
            if dependencies:
                grouped.setdefault(build_file, []).append(FixInstruction(target, operation, attribute, dependencies))
    return grouped


def apply_build_file(
    workspace: Path,
    binary: str,
    instructions: list[FixInstruction],
    *,
    dry_run: bool,
    verbose: bool,
) -> list[CommandOutcome]:
    """Execute one BUILD file's instructions sequentially."""
    outcomes = []
    for instruction in instructions:
        target = _adapt_label_to_platform(instruction.target)
        dependencies = instruction.dependencies
        if instruction.operation == "remove":
            dependencies = tuple(_adapt_label_to_platform(dependency) for dependency in dependencies)
        command = [binary]
        if dry_run:
            command.append("-stdout")
        command.extend(
            [
                f"{instruction.operation} {instruction.attribute} {' '.join(dependencies)}",
                target,
            ]
        )
        if verbose:
            log.debug(f"Executing buildozer command: {shlex.join(command)}")
        result = subprocess.run(command, cwd=workspace, capture_output=True, text=True, check=False)
        outcomes.append(
            CommandOutcome(
                command=command,
                returncode=result.returncode,
                operation=instruction.operation,
                attribute=instruction.attribute,
                stdout=result.stdout,
                stderr=result.stderr,
            )
        )
    return outcomes


def run(args: Namespace) -> int:
    workspace = workspace_from_environment()
    bep = resolve_bep_path(args.bep)
    binary = get_buildozer_binary(args.buildozer)
    log.debug(f"Workspace: {workspace}")
    log.debug(f"BEP: {bep}")
    grouped = load_fixes(
        discover_fix_files(bep, workspace),
        workspace,
        fix_unused_deps=args.fix_unused_deps,
        fix_deps_which_should_be_private=args.fix_deps_which_should_be_private,
        fix_missing_deps=args.fix_missing_deps,
        fix_all=args.fix_all,
    )
    worker_count = args.jobs or (os.cpu_count() or 1)
    log.debug(f"Applying fixes in {len(grouped)} BUILD files with {worker_count} worker(s)")

    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        results = executor.map(
            lambda instructions: apply_build_file(
                workspace,
                binary,
                instructions,
                dry_run=args.dry_run,
                verbose=args.verbose,
            ),
            grouped.values(),
        )
        summary = Summary([outcome for file_outcomes in results for outcome in file_outcomes])
    if args.dry_run:
        for outcome in summary.outcomes:
            if outcome.stdout:
                contents = outcome.stdout.removesuffix("\n")
                log.info(f"{contents}")
    summary.print_summary()
    unexpected = [outcome for outcome in summary.outcomes if outcome.returncode not in (0, 2, 3)]
    if unexpected:
        raise ValueError(
            "Unexpected buildozer return code(s): "
            + "; ".join(
                f"{outcome.returncode} for {shlex.join(outcome.command)}: "
                f"{outcome.stdout.strip()} {outcome.stderr.strip()}".rstrip()
                for outcome in unexpected
            )
        )
    return 0
