load(":visibility_test.bzl", "visibility_test_suite")

exports_files(
    ["check_plan.py"],
    visibility = ["//dwyu/cc/plan_fixes/test:__subpackages__"],
)

visibility_test_suite(name = "visibility_tests")
