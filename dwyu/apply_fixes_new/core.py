from __future__ import annotations

import json
import logging
import os
import shlex
import shutil
import subprocess
from argparse import Namespace
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from urllib.request import url2pathname

from python.runfiles import Runfiles

from dwyu.apply_fixes_new.summary import CommandOutcome, Summary, UnresolvedHeader

ASPECT = "//dwyu/cc/plan_fixes:aspect.bzl%dwyu_cc_plan_fixes"
OUTPUT_GROUP = "dwyu_fixes"
BUNDLED_BUILDOZER = "buildozer_binary/buildozer.exe"
log = logging.getLogger(__name__)


@dataclass(frozen=True, kw_only=True)
class FixInstruction:
    target: str
    operation: str
    attribute: str
    destination_attribute: str | None = None
    dependencies: tuple[str, ...]


@dataclass(frozen=True)
class FixPlan:
    instructions: tuple[FixInstruction, ...]
    unresolved_headers: tuple[UnresolvedHeader, ...]


def workspace_from_environment() -> Path:
    workspace_value = os.environ.get("BUILD_WORKSPACE_DIRECTORY")
    if not workspace_value:
        raise ValueError("BUILD_WORKSPACE_DIRECTORY is not set; run this tool with 'bazel run'")
    workspace = Path(workspace_value).resolve(strict=True)
    if not workspace.is_dir():
        raise ValueError(f"Workspace is not a directory: {workspace}")
    return workspace


def resolve_input_path(path: Path, working_directory: Path | None = None) -> Path:
    if not path.is_absolute():
        if working_directory is None:
            working_directory = Path(os.environ.get("BUILD_WORKING_DIRECTORY", Path.cwd()))
        path = working_directory / path
    return path.resolve(strict=True)


def load_repo_mapping(
    workspace: Path, mapping_file: Path | None, bazel: str = "bazel", startup_args: tuple[str, ...] = ()
) -> dict[str, list[str]]:
    """
    Provide a mapping of canonical repository names to the apparent name used in the workspace.

    We load a user given repository mapping or get the one from the current workspace dynamically.
    The standard mapping format is reverse to what we need, since it maps apparent names to canonical ones.
    Thus, we reverse the mapping here.

    One thing to look out for is, multiple canonical repo names can point to the same apparent name.
    """
    if mapping_file is not None:
        content = resolve_input_path(mapping_file).read_text(encoding="utf-8")
        source = str(mapping_file)
    else:
        try:
            result = subprocess.run(
                [bazel, *startup_args, "mod", "dump_repo_mapping", ""],
                cwd=workspace,
                capture_output=True,
                text=True,
                check=True,
            )
        except (OSError, UnicodeError, subprocess.CalledProcessError) as error:
            details = (
                error.stderr.strip()
                if isinstance(error, subprocess.CalledProcessError) and error.stderr
                else str(error)
            )
            raise ValueError(
                f"Failed to obtain repository mapping: {details}. Supply --repo-mapping <file>."
            ) from error
        content = result.stdout
        source = "bazel mod dump_repo_mapping"

    try:
        mapping = json.loads(content)
    except json.JSONDecodeError as error:
        hint = " Supply --repo-mapping <file>." if mapping_file is None else ""
        raise ValueError(f"Invalid repository mapping from {source}: {error}.{hint}") from error
    if not isinstance(mapping, dict) or any(
        not isinstance(apparent, str) or not isinstance(canonical, str) for apparent, canonical in mapping.items()
    ):
        hint = " Supply --repo-mapping <file>." if mapping_file is None else ""
        raise ValueError(f"Invalid repository mapping from {source}: expected an object of string names.{hint}")

    reverse: dict[str, list[str]] = {}
    for apparent, canonical in mapping.items():
        if apparent and canonical:
            reverse.setdefault(canonical, []).append(apparent)
    for apparent_names in reverse.values():
        apparent_names.sort()
    return reverse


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


def normalize_label(label: str, repo_mapping: dict[str, list[str]]) -> str:
    """
    Map canonical labels used in fixes to their apparent names according to the repository mapping.
    - '@@//foo:bar' -> '//foo:bar'
    - '@@some++canonical+name+//foo:bar' -> '@apparent_name//foo:bar'

    If apparent names are given, they are returned unchanged.
    """
    # Local canonical label
    if label.startswith("@@//"):
        return label[2:]

    # Local apparent label
    if label.startswith("//"):
        return label

    # External apparent label
    if label.startswith("@") and not label.startswith("@@"):
        return label

    # External canonical label
    repository, _, target = label[2:].partition("//")
    names = repo_mapping.get(repository, [])
    if not names or not target:
        log.warning(f"No apparent repository name for {label}; keeping canonical label")
        return label
    if len(names) > 1:
        log.warning(f"Multiple apparent names for {repository}: {', '.join(names)}; using @{names[0]}")
    return f"@{names[0]}//{target}"


def _validate_instruction(item: object, path: Path) -> dict[str, Any]:
    if (
        not isinstance(item, dict)
        or not isinstance(item.get("target"), str)
        or not isinstance(item.get("remove"), dict)
        or not isinstance(item.get("add"), dict)
        or not isinstance(item.get("move"), list)
    ):
        raise TypeError(f"Invalid fix instruction in {path}")
    for operation in ("remove", "add"):
        details = item[operation]
        if any(
            not isinstance(attr, str) or not attr or not isinstance(values, list) for attr, values in details.items()
        ):
            raise ValueError(f"Invalid {operation} lists in {path}")
        if any(not isinstance(dependency, str) for values in details.values() for dependency in values):
            raise TypeError(f"Invalid {operation} dependency in {path}")
    for move in item["move"]:
        if (
            not isinstance(move, dict)
            or set(move) != {"from", "to", "values"}
            or not isinstance(move["from"], str)
            or not move["from"]
            or not isinstance(move["to"], str)
            or not move["to"]
            or move["from"] == move["to"]
            or not isinstance(move["values"], list)
            or any(not isinstance(value, str) for value in move["values"])
        ):
            raise ValueError(f"Invalid move in {path}")
    unresolved = item.get("unresolved_headers", [])
    if not isinstance(unresolved, list) or any(
        not isinstance(entry, dict)
        or not isinstance(entry.get("header"), str)
        or not entry["header"]
        or entry.get("attribute") not in ("deps", "implementation_deps")
        or not isinstance(entry.get("candidates_with_failed_visibility_check"), list)
        or any(
            not isinstance(candidate, str) or not candidate
            for candidate in entry["candidates_with_failed_visibility_check"]
        )
        for entry in unresolved
    ):
        raise ValueError(f"Invalid unresolved headers in {path}")
    return item


def _read_instructions(paths: set[Path], repo_mapping: dict[str, list[str]]) -> dict[str, FixPlan]:
    targets: dict[str, FixPlan] = {}
    for path in sorted(paths):
        item = _validate_instruction(json.loads(path.read_text(encoding="utf-8")), path)
        target = normalize_label(item["target"], repo_mapping)
        instructions = []
        for operation in ("add", "move", "remove"):
            if operation == "move":
                entries = [(move["from"], move["to"], move["values"]) for move in item["move"]]
            else:
                entries = [(attribute, None, values) for attribute, values in sorted(item[operation].items())]
            for attribute, destination, values in entries:
                dependencies = tuple(sorted({normalize_label(value, repo_mapping) for value in values}))
                if dependencies:
                    instructions.append(
                        FixInstruction(
                            target=target,
                            operation=operation,
                            attribute=attribute,
                            destination_attribute=destination,
                            dependencies=dependencies,
                        )
                    )
        unresolved = tuple(
            sorted(
                (
                    UnresolvedHeader(
                        target=target,
                        header=entry["header"],
                        attribute=entry["attribute"],
                        candidates=tuple(
                            sorted(
                                {
                                    normalize_label(value, repo_mapping)
                                    for value in entry["candidates_with_failed_visibility_check"]
                                }
                            )
                        ),
                    )
                    for entry in item.get("unresolved_headers", [])
                ),
                key=lambda entry: (entry.header, entry.candidates),
            )
        )
        normalized = FixPlan(tuple(instructions), unresolved)
        if target in targets and targets[target] != normalized:
            raise ValueError(f"Conflicting fixes for {target} across reports")
        targets[target] = normalized
    return targets


def _select_operations(
    instructions: tuple[FixInstruction, ...],
    *,
    fix_unused_deps: bool,
    fix_deps_which_should_be_private: bool,
    fix_missing_deps: bool,
    fix_all: bool,
) -> tuple[FixInstruction, ...]:
    if fix_all:
        return instructions

    return tuple(
        instruction
        for instruction in instructions
        if (instruction.operation == "add" and fix_missing_deps)
        or (instruction.operation == "move" and fix_deps_which_should_be_private)
        or (instruction.operation == "remove" and fix_unused_deps)
    )


def _group_instructions(
    workspace: Path, grouped: dict[Path, list[FixInstruction]], instructions: tuple[FixInstruction, ...]
) -> None:
    if not instructions:
        return
    target = instructions[0].target
    package = target.removeprefix("//").partition(":")[0]
    directory = (workspace / package).resolve(strict=True)
    if not directory.is_relative_to(workspace):
        raise ValueError(f"Package is outside the workspace: {target}")
    build_file = directory / "BUILD.bazel"
    if not build_file.is_file():
        build_file = directory / "BUILD"
    build_file = build_file.resolve(strict=True)
    if not build_file.is_relative_to(workspace) or not build_file.is_file():
        raise ValueError(f"BUILD file is outside the workspace or invalid: {target}")
    grouped.setdefault(build_file, []).extend(instructions)


def load_fixes(
    paths: set[Path],
    workspace: Path,
    repo_mapping: dict[str, list[str]],
    *,
    fix_unused_deps: bool,
    fix_deps_which_should_be_private: bool,
    fix_missing_deps: bool,
    fix_all: bool,
) -> tuple[dict[Path, list[FixInstruction]], list[UnresolvedHeader]]:
    """
    Group edits by BUILD file to prevent race conditions.
    """
    grouped: dict[Path, list[FixInstruction]] = {}
    unresolved_headers: list[UnresolvedHeader] = []
    for _, plan in sorted(_read_instructions(paths, repo_mapping).items()):
        instructions = _select_operations(
            plan.instructions,
            fix_unused_deps=fix_unused_deps,
            fix_deps_which_should_be_private=fix_deps_which_should_be_private,
            fix_missing_deps=fix_missing_deps,
            fix_all=fix_all,
        )
        unresolved_headers.extend(plan.unresolved_headers)
        _group_instructions(workspace, grouped, instructions)
    return grouped, unresolved_headers


def recheck_visibility(
    workspace: Path,
    headers: list[UnresolvedHeader],
    planned_fixes: dict[Path, list[FixInstruction]],
    is_visible: Callable[[str, str], bool],
    *,
    planned_fixes_applied: bool,
) -> tuple[dict[Path, list[FixInstruction]], list[UnresolvedHeader]]:
    log.info(f"Rechecking visibility for {len(headers)} unresolved header(s).")
    additions: dict[str, dict[str, set[str]]] = {}
    unresolved = []
    for count, entry in enumerate(headers, 1):
        candidate = next((dep for dep in entry.candidates if is_visible(entry.target, dep)), None)
        if candidate is None:
            unresolved.append(entry)
        else:
            target_additions = additions.setdefault(entry.target, {"deps": set(), "implementation_deps": set()})
            target_additions[entry.attribute].add(candidate)
        if count % 25 == 0:
            log.info(f"Visibility rechecks: {count}/{len(headers)} headers.")

    if not additions:
        return {}, unresolved

    planned: dict[str, dict[str, set[str]]] = {}
    for instructions in planned_fixes.values():
        for instruction in instructions:
            if instruction.operation == "add" and instruction.attribute in ("deps", "implementation_deps"):
                target_planned = planned.setdefault(instruction.target, {"deps": set(), "implementation_deps": set()})
                target_planned[instruction.attribute].update(instruction.dependencies)

    grouped: dict[Path, list[FixInstruction]] = {}
    for target, target_additions in additions.items():
        target_planned = planned.get(target, {"deps": set(), "implementation_deps": set()})
        promoted = target_additions["deps"] & target_planned["implementation_deps"]
        target_additions["deps"] -= target_planned["deps"]
        target_additions["implementation_deps"] -= (
            target_additions["deps"] | target_planned["deps"] | target_planned["implementation_deps"]
        )
        instructions = tuple(
            FixInstruction(target=target, operation="add", attribute=attribute, dependencies=tuple(sorted(deps)))
            for attribute, deps in target_additions.items()
            if deps
        )
        if promoted and planned_fixes_applied:
            instructions += (
                FixInstruction(
                    target=target,
                    operation="remove",
                    attribute="implementation_deps",
                    dependencies=tuple(sorted(promoted)),
                ),
            )
        _group_instructions(workspace, grouped, instructions)
    return grouped, unresolved


def check_visibility(
    workspace: Path, bazel: str, startup_args: tuple[str, ...], query_args: tuple[str, ...], target: str, candidate: str
) -> bool:
    query = f"visible({json.dumps(target)}, {json.dumps(candidate)})"
    command = [bazel, *startup_args, "query", *query_args, query]
    log.debug(f"Executing visibility query: {shlex.join(command)}")
    try:
        result = subprocess.run(command, cwd=workspace, capture_output=True, text=True, check=True)
    except subprocess.CalledProcessError as error:
        raise ValueError(f"Visibility query failed: {shlex.join(command)}\n{error.stderr.strip()}") from error
    return bool(result.stdout.strip())


def apply_build_file(
    workspace: Path,
    binary: str,
    instructions: list[FixInstruction],
    *,
    dry_run: bool,
    verbose: bool,
) -> list[CommandOutcome]:
    """
    Execute one BUILD file's instructions sequentially.
    """
    outcomes = []
    for instruction in instructions:
        attributes = instruction.attribute
        if instruction.destination_attribute is not None:
            attributes += f" {instruction.destination_attribute}"
        command = [binary]
        # It is up to the users if they want shortened names or the verbose ones.
        # People wanting short ones are expected to running buildifier after this tool.
        command.append("-shorten_labels=false")
        if dry_run:
            command.append("-stdout")
        command.extend(
            [
                f"{instruction.operation} {attributes} {' '.join(instruction.dependencies)}",
                instruction.target,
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
    bep = resolve_input_path(args.bep)
    startup_args = tuple(shlex.split(args.bazel_startup_args))
    query_args = tuple(shlex.split(args.bazel_args))
    repo_mapping = load_repo_mapping(workspace, args.repo_mapping, args.bazel, startup_args)
    binary = get_buildozer_binary(args.buildozer)
    log.debug(f"Workspace: {workspace}")
    log.debug(f"BEP: {bep}")
    fix_missing_deps = args.fix_missing_deps or args.fix_all
    visibility_checked = args.check_visibility and fix_missing_deps
    paths = discover_fix_files(bep, workspace)
    grouped, unresolved_headers = load_fixes(
        paths,
        workspace,
        repo_mapping,
        fix_unused_deps=args.fix_unused_deps,
        fix_deps_which_should_be_private=args.fix_deps_which_should_be_private,
        fix_missing_deps=args.fix_missing_deps,
        fix_all=args.fix_all,
    )
    worker_count = args.jobs or (os.cpu_count() or 1)
    log.debug(f"Applying fixes in {len(grouped)} BUILD files with {worker_count} worker(s)")

    def apply_grouped(grouped_fixes: dict[Path, list[FixInstruction]]) -> list[CommandOutcome]:
        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            results = executor.map(
                lambda instructions: apply_build_file(
                    workspace,
                    binary,
                    instructions,
                    dry_run=args.dry_run,
                    verbose=args.verbose,
                ),
                grouped_fixes.values(),
            )
            outcomes = [outcome for file_outcomes in results for outcome in file_outcomes]
        if args.dry_run:
            for outcome in outcomes:
                if outcome.stdout:
                    contents = outcome.stdout.removesuffix("\n")
                    log.info(f"{contents}")
        return outcomes

    outcomes = apply_grouped(grouped)
    if visibility_checked:
        headers_with_candidates = [header for header in unresolved_headers if header.candidates]
        unresolved_headers = [header for header in unresolved_headers if not header.candidates]
        recovered, still_unresolved = recheck_visibility(
            workspace,
            headers_with_candidates,
            grouped,
            lambda target, candidate: check_visibility(
                workspace, args.bazel, startup_args, query_args, target, candidate
            ),
            planned_fixes_applied=not args.dry_run,
        )
        unresolved_headers.extend(still_unresolved)
        outcomes.extend(apply_grouped(recovered))
    summary = Summary(outcomes, unresolved_headers if fix_missing_deps else [], visibility_checked)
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
