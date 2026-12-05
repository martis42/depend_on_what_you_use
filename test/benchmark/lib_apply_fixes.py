import json
import logging
import sys
from collections.abc import Callable
from pathlib import Path
from statistics import stdev
from time import perf_counter

log = logging.getLogger()

WS_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WS_ROOT))

from test.benchmark.lib import run  # noqa: E402

PLAN_ASPECT = "@depend_on_what_you_use//dwyu/cc/plan_fixes:aspect.bzl%dwyu_cc_plan_fixes"
FIXER = "@depend_on_what_you_use//dwyu/apply_fixes:apply_fixes"


def verify_target_deps(target_pattern: str, expected_deps: dict[str, set[str]]) -> None:
    result = run(["bazel", "query", target_pattern, "--output=streamed_jsonproto"])
    rules = {}
    for line in result.stdout.splitlines():
        target = json.loads(line)
        if target["type"] == "RULE":
            rule = target["rule"]
            rules[rule["name"]] = rule

    for label, expected in expected_deps.items():
        if label not in rules:
            raise RuntimeError(f"Missing target in Bazel query output: {label}")
        attributes = {attr["name"]: attr for attr in rules[label]["attribute"]}
        for name, expected_values in (("deps", expected), ("implementation_deps", set())):
            actual = set(attributes[name].get("stringListValue", []))
            if actual != expected_values:
                raise RuntimeError(f"Unexpected {name} for {label}: expected {expected_values}, got {actual}")


def run_benchmark(
    create_test_setup: Callable[[], None],
    prepare_dwyu_results: Callable[[], None],
    warmup_fix_tool: Callable[[], None],
    apply_fixes: Callable[[], None],
    description: str,
    iterations: int,
    verify_fixes: Callable[[], None],
) -> None:
    log.info(f"\n#### Running Benchmark - {description}\n")
    times = []

    # The first iteration takes longer in most cases.
    # We did not discover why exactly.
    # Most likely due to some warmup effects only happening with a full build instead of just building the primer to make the DWYU tools available.
    for n in range(1, iterations + 1):
        log.info(f"\n>> Iteration {n}")
        # Fresh workspace copy without changes from last run
        create_test_setup()

        # Make sure no cached results are used
        run(["bazel", "clean"])

        # Ensure DWYU analysis is done, all tools are build in exec config and the Bazel server is ready
        prepare_dwyu_results()
        warmup_fix_tool()

        start = perf_counter()
        apply_fixes()
        duration = perf_counter() - start

        verify_fixes()

        times.append(duration)
        log.info(f">> Duration {duration:.3f} [s]")

    log.info("\nSummary")
    average_time = sum(times) / len(times)
    log.info(f"  Minimum runtime    : {min(times):.3f} [s]")
    if len(times) > 1:
        log.info(f"  Average runtime    : {average_time:.3f} [s]")
        log.info(f"  Standard deviation : {stdev(times):.3f} [s]")
    log.info("")
