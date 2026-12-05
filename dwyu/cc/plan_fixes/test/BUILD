load("@rules_cc//cc:cc_test.bzl", "cc_test")
load(":plan_fixes_test.bzl", "external_plan_test")
load(":visibility_test.bzl", "visibility_test_suite")

exports_files(
    ["check_plan.py"],
    visibility = ["//dwyu/cc/plan_fixes/test:__subpackages__"],
)

visibility_test_suite(name = "visibility_tests")

cc_test(
    name = "plan_fixes_test",
    srcs = ["plan_fixes_test.cpp"],
    deps = [
        "//dwyu/cc/plan_fixes",
        "@googletest//:gtest",
        "@googletest//:gtest_main",
        "@nlohmann_json//:singleheader-json",
    ],
)

external_plan_test(
    name = "external_plan_test",
    target = "@nlohmann_json//:json",
)
