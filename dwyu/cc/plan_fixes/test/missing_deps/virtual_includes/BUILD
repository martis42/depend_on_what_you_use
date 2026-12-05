load("@rules_cc//cc:cc_library.bzl", "cc_library")
load("//dwyu/cc/plan_fixes/test:plan_fixes_test.bzl", "plan_fix_test")

cc_library(
    name = "include_prefix_leaf",
    hdrs = ["include_prefix.h"],
    include_prefix = "prefixed",
)

cc_library(
    name = "includes_leaf",
    hdrs = ["headers/includes.h"],
    includes = ["headers"],
)

cc_library(
    name = "strip_include_prefix_leaf",
    hdrs = ["headers/strip.h"],
    strip_include_prefix = "headers",
)

cc_library(
    name = "combined_leaf",
    hdrs = ["headers/combined.h"],
    include_prefix = "prefixed",
    strip_include_prefix = "headers",
)

cc_library(
    name = "absolute_strip_leaf",
    hdrs = ["headers/absolute_strip.h"],
    strip_include_prefix = "/dwyu/cc/plan_fixes/test/missing_deps/virtual_includes/headers",
)

cc_library(
    name = "absolute_combined_leaf",
    hdrs = ["headers/absolute_combined.h"],
    include_prefix = "prefixed",
    strip_include_prefix = "/dwyu/cc/plan_fixes/test/missing_deps/virtual_includes/headers",
)

cc_library(
    name = "bridge",
    hdrs = ["bridge.h"],
    deps = [
        ":absolute_combined_leaf",
        ":absolute_strip_leaf",
        ":combined_leaf",
        ":include_prefix_leaf",
        ":includes_leaf",
        ":strip_include_prefix_leaf",
    ],
)

cc_library(
    name = "include_prefix_consumer",
    hdrs = ["include_prefix_consumer.h"],
    deps = [":bridge"],
)

cc_library(
    name = "includes_consumer",
    hdrs = ["includes_consumer.h"],
    deps = [":bridge"],
)

cc_library(
    name = "original_include_prefix_consumer",
    hdrs = ["original_include_prefix_consumer.h"],
    deps = [":bridge"],
)

cc_library(
    name = "original_strip_include_prefix_consumer",
    hdrs = ["original_strip_include_prefix_consumer.h"],
    deps = [":bridge"],
)

cc_library(
    name = "strip_include_prefix_consumer",
    hdrs = ["strip_include_prefix_consumer.h"],
    deps = [":bridge"],
)

cc_library(
    name = "combined_consumer",
    hdrs = ["combined_consumer.h"],
    deps = [":bridge"],
)

cc_library(
    name = "absolute_strip_consumer",
    hdrs = ["absolute_strip_consumer.h"],
    deps = [":bridge"],
)

cc_library(
    name = "absolute_combined_consumer",
    hdrs = ["absolute_combined_consumer.h"],
    deps = [":bridge"],
)

plan_fix_test(
    name = "include_prefix_test",
    add_deps = [":include_prefix_leaf"],
    target = ":include_prefix_consumer",
)

plan_fix_test(
    name = "includes_test",
    add_deps = [":includes_leaf"],
    target = ":includes_consumer",
)

plan_fix_test(
    name = "original_include_prefix_test",
    add_deps = [":include_prefix_leaf"],
    target = ":original_include_prefix_consumer",
)

plan_fix_test(
    name = "original_strip_include_prefix_test",
    add_deps = [":strip_include_prefix_leaf"],
    target = ":original_strip_include_prefix_consumer",
)

plan_fix_test(
    name = "strip_include_prefix_test",
    add_deps = [":strip_include_prefix_leaf"],
    target = ":strip_include_prefix_consumer",
)

plan_fix_test(
    name = "combined_test",
    add_deps = [":combined_leaf"],
    target = ":combined_consumer",
)

plan_fix_test(
    name = "absolute_strip_test",
    add_deps = [":absolute_strip_leaf"],
    target = ":absolute_strip_consumer",
)

plan_fix_test(
    name = "absolute_combined_test",
    add_deps = [":absolute_combined_leaf"],
    target = ":absolute_combined_consumer",
)
