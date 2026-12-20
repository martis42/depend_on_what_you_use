#!/usr/bin/env python3

import argparse
import logging
import os
import sys
from functools import partial
from pathlib import Path

logging.basicConfig(format="%(message)s", level=logging.INFO)
log = logging.getLogger()

WS_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(WS_ROOT))

from test.benchmark.lib import prepare_directory_layout, run  # noqa: E402
from test.benchmark.lib_apply_fixes import FIXER, PLAN_ASPECT, run_benchmark, verify_target_deps  # noqa: E402

#
# Test Parameters
#

DIRS = 5
SUBDIRS = 5
TARGETS = 5
MISSING_DEPS = 3
ITERATIONS = 1

BENCHMARKS_DIR = WS_ROOT / "test/benchmark"
WORKSPACE_NAME = "apply_fixes_missing_deps"
PACKAGE_ROOT = f"generated/{WORKSPACE_NAME}"
OUTPUT_DIR = BENCHMARKS_DIR / PACKAGE_ROOT
BEP_LOG = OUTPUT_DIR / "fixes.bep.json"
LEGACY_LOG = OUTPUT_DIR / "dwyu.log"
PRIMER = f"//{PACKAGE_ROOT}:primer"
BENCHMARK_TARGETS = f"//{PACKAGE_ROOT}/..."

ROOT_BUILD = """
load("@rules_cc//cc:cc_library.bzl", "cc_library")

cc_library(name = "primer_dep", hdrs = ["primer_dep.h"])
cc_library(name = "primer_bridge", hdrs = ["primer_bridge.h"], deps = [":primer_dep"])
cc_library(name = "primer", srcs = ["primer.cc"], deps = [":primer_bridge"], tags = ["manual"])
""".lstrip()

PACKAGE_BUILD = """
load("@rules_cc//cc:cc_library.bzl", "cc_library")

{providers}
cc_library(name = "bridge", hdrs = ["bridge.h"], deps = [{dependencies}])
{targets}
""".lstrip()


def create_test_setup(workspace: Path, dirs: int, subdirs: int, targets: int, missing_deps: int) -> None:
    prepare_directory_layout(workspace)
    (workspace / "BUILD").write_text(ROOT_BUILD, encoding="utf-8")
    (workspace / "primer_dep.h").write_text("#pragma once\n", encoding="utf-8")
    (workspace / "primer_bridge.h").write_text(f'#include "{PACKAGE_ROOT}/primer_dep.h"\n', encoding="utf-8")
    (workspace / "primer.cc").write_text(
        f'#include "{PACKAGE_ROOT}/primer_bridge.h"\n#include "{PACKAGE_ROOT}/primer_dep.h"\n', encoding="utf-8"
    )

    for directory in range(dirs):
        for subdir in range(subdirs):
            package = workspace / f"dir_{directory}" / f"subdir_{subdir}"
            package_name = f"{PACKAGE_ROOT}/dir_{directory}/subdir_{subdir}"
            package.mkdir(parents=True, exist_ok=True)
            providers = []
            includes = []
            for n in range(missing_deps):
                header = f"dep_{n}.h"
                (package / header).write_text("#pragma once\n", encoding="utf-8")
                providers.append(f'cc_library(name = "dep_{n}", hdrs = ["{header}"])')
                includes.append(f'#include "{package_name}/{header}"')
            (package / "bridge.h").write_text("\n".join(includes) + "\n", encoding="utf-8")
            header_includes = "\n".join(includes)
            (package / "consumer.cc").write_text(
                f'#include "{package_name}/bridge.h"\n{header_includes}\n', encoding="utf-8"
            )
            content = PACKAGE_BUILD.format(
                providers="\n".join(providers),
                dependencies=", ".join(f'":dep_{n}"' for n in range(missing_deps)),
                targets="\n".join(
                    f'cc_library(name = "target_{n}", srcs = ["consumer.cc"], deps = [":bridge"])'
                    for n in range(targets)
                ),
            )
            (package / "BUILD").write_text(content, encoding="utf-8")


def prepare_dwyu_results(legacy: bool) -> None:
    result = run(
        [
            "bazel",
            "build",
            "--keep_going",
            "--aspects=//:aspect.bzl%dwyu",
            "--output_groups=dwyu",
            BENCHMARK_TARGETS,
        ],
        expected=1,
    )
    if legacy:
        if not result.stdout:
            log.error(f"captured stderr:\n{result.stderr}")
            raise RuntimeError("Expected stdout from DWYU run, but got none")
        LEGACY_LOG.write_text(result.stdout, encoding="utf-8")


def warmup_fix_tool(legacy: bool) -> None:
    if legacy:
        run(["bazel", "run", f"{FIXER}_legacy", "--", "--random_crap"], expected=2)
    else:
        apply_fixes(bep_log=OUTPUT_DIR / "primer.bep.json", target=PRIMER)


def apply_fixes(bep_log: Path, target: str) -> None:
    run(
        [
            "bazel",
            "build",
            f"--aspects=//:aspect.bzl%dwyu,{PLAN_ASPECT}",
            "--output_groups=dwyu_fixes",
            f"--build_event_json_file={bep_log}",
            target,
        ]
    )
    run(["bazel", "run", FIXER, "--", "--bep", str(bep_log), "--fix-missing-deps"])


def apply_fixes_legacy() -> None:
    run(["bazel", "run", f"{FIXER}_legacy", "--", f"--dwyu-log-file={LEGACY_LOG}", "--fix-missing-deps"])


def verify_fixes(dirs: int, subdirs: int, targets: int, missing_deps: int) -> None:
    expected_deps = {}
    for directory in range(dirs):
        for subdir in range(subdirs):
            package = f"//{PACKAGE_ROOT}/dir_{directory}/subdir_{subdir}"
            expected = {f"{package}:bridge"} | {f"{package}:dep_{n}" for n in range(missing_deps)}
            for n in range(targets):
                expected_deps[f"{package}:target_{n}"] = expected
    verify_target_deps(BENCHMARK_TARGETS, expected_deps)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare workflows for adding missing dependencies.")
    parser.add_argument("--iterations", type=int, default=ITERATIONS, help="Runs per workflow")
    parser.add_argument("--verbose", "-v", action="store_true", help="Show command output")
    args = parser.parse_args()
    if args.verbose:
        log.setLevel(logging.DEBUG)

    log.info(f"Generated workspace: {OUTPUT_DIR}")
    log.info(
        f"Packages: {DIRS * SUBDIRS}; targets: {DIRS * SUBDIRS * TARGETS}; "
        f"expected missing dependencies: {DIRS * SUBDIRS * TARGETS * MISSING_DEPS}"
    )
    os.chdir(BENCHMARKS_DIR)
    setup = partial(create_test_setup, OUTPUT_DIR, DIRS, SUBDIRS, TARGETS, MISSING_DEPS)
    verify = partial(verify_fixes, DIRS, SUBDIRS, TARGETS, MISSING_DEPS)
    run_benchmark(
        create_test_setup=setup,
        prepare_dwyu_results=partial(prepare_dwyu_results, legacy=False),
        warmup_fix_tool=partial(warmup_fix_tool, legacy=False),
        apply_fixes=partial(apply_fixes, bep_log=BEP_LOG, target=BENCHMARK_TARGETS),
        description="Apply fixes",
        iterations=args.iterations,
        verify_fixes=verify,
    )
    run_benchmark(
        create_test_setup=setup,
        prepare_dwyu_results=partial(prepare_dwyu_results, legacy=True),
        warmup_fix_tool=partial(warmup_fix_tool, legacy=True),
        apply_fixes=apply_fixes_legacy,
        description="Legacy apply fixes",
        iterations=args.iterations,
        verify_fixes=verify,
    )


if __name__ == "__main__":
    main()
