#!/usr/bin/env bash

set -o errexit
set -o nounset

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" &>/dev/null && pwd)

source "$SCRIPT_DIR"/print_msg.sh

print_msg "Pre-commit checks"
prek run --all-files

print_msg "Execute unit tests and ensure docs are up to date"
bazel test //...

print_msg "Execute sanitizers"
bazel test --config=sanitize -- //dwyu/... -//dwyu/cc/plan_fixes/test/...

print_msg "Execute DWYU"
bazel build --config=dwyu -- //dwyu/... -//dwyu/cc/plan_fixes/test/...

print_msg "Execute clang-tidy"
bazel build --config=clang_tidy -- //dwyu/... -//dwyu/cc/plan_fixes/test/...

"$SCRIPT_DIR"/ensure_cpp11_compatibility.sh

print_msg "Aspect integration tests scripts unit tests"
"$SCRIPT_DIR"/test_aspect_tests_scripts.sh

print_msg "Build examples"
"$SCRIPT_DIR"/build_examples.sh
