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
from test.benchmark.lib_apply_fixes import FIXER, run_benchmark, verify_target_deps  # noqa: E402

#
# Test Parameters
#

DIRS = 10
SUBDIRS = 25
TARGETS = 20
ITERATIONS = 1

#
# Generation templates
#

BENCHMARKS_DIR = WS_ROOT / "test/benchmark"
WORKSPACE_NAME = "apply_fixes_unused_deps"
PACKAGE_ROOT = f"generated/{WORKSPACE_NAME}"
OUTPUT_DIR = BENCHMARKS_DIR / PACKAGE_ROOT
BENCHMARK_TARGETS = f"//{PACKAGE_ROOT}/..."

BEP_LOG = OUTPUT_DIR / "fixes.bep.json"
LEGACY_LOG = OUTPUT_DIR / "dwyu.log"

UNUSED_DEP = f"//{PACKAGE_ROOT}:unused"
PRIMER = f"//{PACKAGE_ROOT}:primer"

ROOT_BUILD = """
load("@rules_cc//cc:cc_library.bzl", "cc_library")

cc_library(name = "unused", hdrs = ["unused.h"], visibility = ["//visibility:public"])
cc_library(name = "primer", srcs = ["primer.cc"], deps = [":unused"], tags = ["manual"])
""".lstrip()

PACKAGE_BUILD = """
load("@rules_cc//cc:cc_library.bzl", "cc_library")

{targets}
""".lstrip()

TARGET = 'cc_library(name = "target_{n}", srcs = ["trivial.cc"], deps = ["{dep}"])'


def create_test_setup(workspace: Path, dirs: int, subdirs: int, targets: int) -> None:
    prepare_directory_layout(workspace)

    (workspace / "BUILD").write_text(ROOT_BUILD, encoding="utf-8")
    (workspace / "unused.h").write_text("// Unused header\n", encoding="utf-8")
    (workspace / "primer.cc").write_text("void primer() {}\n", encoding="utf-8")
    content = PACKAGE_BUILD.format(targets="\n".join(TARGET.format(n=n, dep=UNUSED_DEP) for n in range(targets)))
    for directory in range(dirs):
        for subdir in range(subdirs):
            package = workspace / f"dir_{directory}" / f"subdir_{subdir}"
            package.mkdir(parents=True, exist_ok=True)
            (package / "trivial.cc").write_text("void trivial() {}\n", encoding="utf-8")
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
        # Make sure the Python tool is executable
        run(["bazel", "run", f"{FIXER}_legacy", "--", "--random_crap"], expected=2)
    else:
        # Ensure the tools required by the aspect are built in tool config
        apply_fixes(bep_log=OUTPUT_DIR / "primer.bep.json", target=PRIMER)


def apply_fixes_legacy() -> None:
    # The fixer both computes the fixes as well as directly applying them via buildozer
    run(["bazel", "run", f"{FIXER}_legacy", "--", f"--dwyu-log-file={LEGACY_LOG}", "--fix-unused-deps"])


def apply_fixes(bep_log: Path, target: str) -> None:
    # Plan fixes for already found issues
    run(
        [
            "bazel",
            "build",
            "--aspects=//:aspect.bzl%dwyu,@depend_on_what_you_use//dwyu/cc/plan_fixes:aspect.bzl%dwyu_cc_plan_fixes",
            "--output_groups=dwyu_fixes",
            f"--build_event_json_file={bep_log}",
            target,
        ],
    )

    # Orchestrate buildozer applying the fixes
    run(["bazel", "run", FIXER, "--", "--bep", str(bep_log), "--fix-unused-deps"])


def verify_fixes() -> None:
    expected = {
        f"//{PACKAGE_ROOT}/dir_{directory}/subdir_{subdir}:target_{n}": set()
        for directory in range(DIRS)
        for subdir in range(SUBDIRS)
        for n in range(TARGETS)
    }
    verify_target_deps(BENCHMARK_TARGETS, expected)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare workflows for removing unused dependencies.")
    parser.add_argument("--iterations", type=int, default=ITERATIONS, help="Runs per workflow")
    parser.add_argument("--verbose", "-v", action="store_true", help="Show command output")
    args = parser.parse_args()
    if args.verbose:
        log.setLevel(logging.DEBUG)

    log.info("Generated workspace: %s", OUTPUT_DIR)
    log.info(f"Packages: {DIRS * SUBDIRS}; targets and expected fixes: {DIRS * SUBDIRS * TARGETS}")

    # Execute the Bazel commands from within the benchmarks workspace
    os.chdir(BENCHMARKS_DIR)

    setup = partial(create_test_setup, OUTPUT_DIR, DIRS, SUBDIRS, TARGETS)
    run_benchmark(
        create_test_setup=setup,
        prepare_dwyu_results=partial(prepare_dwyu_results, legacy=False),
        warmup_fix_tool=partial(warmup_fix_tool, legacy=False),
        apply_fixes=partial(apply_fixes, bep_log=BEP_LOG, target=BENCHMARK_TARGETS),
        description="Apply fixes",
        iterations=args.iterations,
        verify_fixes=verify_fixes,
    )
    run_benchmark(
        create_test_setup=setup,
        prepare_dwyu_results=partial(prepare_dwyu_results, legacy=True),
        warmup_fix_tool=partial(warmup_fix_tool, legacy=True),
        apply_fixes=apply_fixes_legacy,
        description="Legacy apply fixes",
        iterations=args.iterations,
        verify_fixes=verify_fixes,
    )


if __name__ == "__main__":
    main()
