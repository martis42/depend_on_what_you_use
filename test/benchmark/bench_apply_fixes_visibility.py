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

DIRS = 5
SUBDIRS = 5
TARGETS = 10
MISSING_DEPS = 1
ITERATIONS = 1

BENCHMARKS_DIR = WS_ROOT / "test/benchmark"
PACKAGE_ROOT = "generated/apply_fixes_visibility"
OUTPUT_DIR = BENCHMARKS_DIR / PACKAGE_ROOT
BENCHMARK_TARGETS = f"//{PACKAGE_ROOT}/..."
PRIMER = f"//{PACKAGE_ROOT}:primer"
BEP_LOG = OUTPUT_DIR / "fixes.bep.json"
LEGACY_LOG = OUTPUT_DIR / "dwyu.log"

ROOT_BUILD = """
load("@rules_cc//cc:cc_library.bzl", "cc_library")

cc_library(name = "primer_dep", hdrs = ["primer_dep.h"])
cc_library(name = "primer_bridge", hdrs = ["primer_bridge.h"], deps = [":primer_dep"])
cc_library(name = "primer", srcs = ["primer.cc"], deps = [":primer_bridge"], tags = ["manual"])
""".lstrip()


def create_test_setup(dirs: int, subdirs: int, targets: int, missing_deps: int) -> None:
    prepare_directory_layout(OUTPUT_DIR)
    (OUTPUT_DIR / "BUILD").write_text(ROOT_BUILD, encoding="utf-8")
    (OUTPUT_DIR / "primer_dep.h").write_text("#pragma once\n", encoding="utf-8")
    (OUTPUT_DIR / "primer_bridge.h").write_text(f'#include "{PACKAGE_ROOT}/primer_dep.h"\n', encoding="utf-8")
    (OUTPUT_DIR / "primer.cc").write_text(
        f'#include "{PACKAGE_ROOT}/primer_bridge.h"\n#include "{PACKAGE_ROOT}/primer_dep.h"\n', encoding="utf-8"
    )

    for directory in range(dirs):
        for subdir in range(subdirs):
            package = OUTPUT_DIR / f"dir_{directory}" / f"subdir_{subdir}"
            providers = package / "providers"
            providers.mkdir(parents=True)
            provider_package = f"{PACKAGE_ROOT}/dir_{directory}/subdir_{subdir}/providers"
            includes = []
            rules = []
            dependencies = []
            for n in range(missing_deps):
                header = f"dep_{n}.h"
                (providers / header).write_text("#pragma once\n", encoding="utf-8")
                includes.append(f'#include "{provider_package}/{header}"')
                rules.append(f'cc_library(name = "dep_{n}", hdrs = ["{header}"])')
                dependencies.append(f'"//{provider_package}:dep_{n}"')
            (providers / "BUILD").write_text(
                'load("@rules_cc//cc:cc_library.bzl", "cc_library")\n\n'
                'package(default_visibility = ["//visibility:public"])\n\n' + "\n".join(rules) + "\n",
                encoding="utf-8",
            )
            (package / "bridge.h").write_text("\n".join(includes) + "\n", encoding="utf-8")
            (package / "consumer.cc").write_text(
                f'#include "{PACKAGE_ROOT}/dir_{directory}/subdir_{subdir}/bridge.h"\n' + "\n".join(includes) + "\n",
                encoding="utf-8",
            )
            consumer_rules = "\n".join(
                f'cc_library(name = "target_{n}", srcs = ["consumer.cc"], deps = [":bridge"])' for n in range(targets)
            )
            (package / "BUILD").write_text(
                'load("@rules_cc//cc:cc_library.bzl", "cc_library")\n\n'
                f'cc_library(name = "bridge", hdrs = ["bridge.h"], deps = [{", ".join(dependencies)}])\n'
                f"{consumer_rules}\n",
                encoding="utf-8",
            )


def prepare_dwyu_results(legacy: bool) -> None:
    result = run(
        ["bazel", "build", "--keep_going", "--aspects=//:aspect.bzl%dwyu", "--output_groups=dwyu", BENCHMARK_TARGETS],
        expected=1,
    )
    if legacy:
        if not result.stdout:
            raise RuntimeError(f"Expected stdout from DWYU run, but got none; stderr:\n{result.stderr}")
        LEGACY_LOG.write_text(result.stdout, encoding="utf-8")


def apply_fixes(bep: Path, target: str) -> None:
    capture_output = not log.isEnabledFor(logging.DEBUG)
    run(
        [
            "bazel",
            "build",
            f"--aspects=//:aspect.bzl%dwyu,{PLAN_ASPECT}",
            "--output_groups=dwyu_fixes",
            f"--build_event_json_file={bep}",
            target,
        ],
        capture_output=capture_output,
    )
    run(
        ["bazel", "run", FIXER, "--", "--bep", str(bep), "--fix-missing-deps", "--check-visibility"],
        capture_output=capture_output,
    )


def warmup_fix_tool(legacy: bool) -> None:
    if legacy:
        run(["bazel", "run", f"{FIXER}_legacy", "--", "--random_crap"], expected=2)
    else:
        apply_fixes(OUTPUT_DIR / "primer.bep.json", PRIMER)


def apply_fixes_legacy() -> None:
    run(["bazel", "run", f"{FIXER}_legacy", "--", f"--dwyu-log-file={LEGACY_LOG}", "--fix-missing-deps"])


def verify_fixes(dirs: int, subdirs: int, targets: int, missing_deps: int) -> None:
    expected_deps = {}
    for directory in range(dirs):
        for subdir in range(subdirs):
            package = f"{PACKAGE_ROOT}/dir_{directory}/subdir_{subdir}"
            providers = {f"//{package}/providers:dep_{n}" for n in range(missing_deps)}
            for n in range(targets):
                expected_deps[f"//{package}:target_{n}"] = {f"//{package}:bridge"} | providers
    verify_target_deps(BENCHMARK_TARGETS, expected_deps)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare workflows when missing dependencies require visibility queries."
    )
    parser.add_argument("--iterations", type=int, default=ITERATIONS, help="Runs per workflow")
    parser.add_argument("--verbose", "-v", action="store_true", help="Show command output")
    args = parser.parse_args()
    if args.verbose:
        log.setLevel(logging.DEBUG)

    log.info(f"Generated workspace: {OUTPUT_DIR}")
    log.info(
        f"Packages: {DIRS * SUBDIRS}; targets: {DIRS * SUBDIRS * TARGETS}; "
        f"expected visibility checks: {DIRS * SUBDIRS * TARGETS * MISSING_DEPS}"
    )
    os.chdir(BENCHMARKS_DIR)
    setup = partial(create_test_setup, DIRS, SUBDIRS, TARGETS, MISSING_DEPS)
    verify = partial(verify_fixes, DIRS, SUBDIRS, TARGETS, MISSING_DEPS)
    run_benchmark(
        create_test_setup=setup,
        prepare_dwyu_results=partial(prepare_dwyu_results, legacy=False),
        warmup_fix_tool=partial(warmup_fix_tool, legacy=False),
        apply_fixes=partial(apply_fixes, BEP_LOG, BENCHMARK_TARGETS),
        description="Apply fixes with visibility rechecks",
        iterations=args.iterations,
        verify_fixes=verify,
    )
    run_benchmark(
        create_test_setup=setup,
        prepare_dwyu_results=partial(prepare_dwyu_results, legacy=True),
        warmup_fix_tool=partial(warmup_fix_tool, legacy=True),
        apply_fixes=apply_fixes_legacy,
        description="Legacy apply fixes with visibility queries",
        iterations=args.iterations,
        verify_fixes=verify,
    )


if __name__ == "__main__":
    main()
