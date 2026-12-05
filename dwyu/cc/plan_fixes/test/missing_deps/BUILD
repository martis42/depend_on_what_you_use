load("@rules_cc//cc:cc_binary.bzl", "cc_binary")
load("@rules_cc//cc:cc_library.bzl", "cc_library")
load("//dwyu/cc/plan_fixes/test:plan_fixes_test.bzl", "plan_fix_test")

cc_library(
    name = "private_leaf",
    hdrs = [
        "private_leaf.h",
        "private_leaf_second.h",
    ],
)

cc_library(
    name = "private_bridge",
    hdrs = ["bridge.h"],
    deps = [":private_leaf"],
)

cc_library(
    name = "private_consumer",
    srcs = ["private_consumer.cpp"],
    hdrs = ["private_consumer.h"],
    deps = [":private_bridge"],
)

cc_library(
    name = "private_consumer_without_optimization",
    srcs = ["private_consumer.cpp"],
    hdrs = ["private_consumer.h"],
    tags = [
        # Tests run by default with enabled implementation-dependency optimization.
        # This target ensures we also can handle it being off
        "dwyu:optimize_impl_deps=False",
    ],
    deps = [":private_bridge"],
)

cc_library(
    name = "public_and_private_consumer",
    srcs = ["public_and_private_consumer.cpp"],
    hdrs = ["public_and_private_consumer.h"],
    deps = [":private_bridge"],
)

cc_binary(
    name = "binary_consumer",
    srcs = ["binary_consumer.cpp"],
    deps = [":private_bridge"],
)

cc_library(
    name = "external_bridge",
    hdrs = ["bridge.h"],
    deps = ["@nlohmann_json//:json"],
)

cc_library(
    name = "external_consumer",
    hdrs = ["external_consumer.h"],
    deps = [":external_bridge"],
)

cc_library(
    name = "ambiguous_leaf_a",
    hdrs = ["ambiguous_header.h"],
)

cc_library(
    name = "ambiguous_leaf_b",
    hdrs = ["ambiguous_header.h"],
)

cc_library(
    name = "ambiguous_bridge",
    hdrs = ["bridge.h"],
    deps = [
        ":ambiguous_leaf_a",
        ":ambiguous_leaf_b",
    ],
)

cc_library(
    name = "ambiguous_consumer",
    hdrs = ["ambiguous_consumer.h"],
    deps = [":ambiguous_bridge"],
)

plan_fix_test(
    name = "ambiguous_header_test",
    add_deps_one_of = [
        ":ambiguous_leaf_a",
        ":ambiguous_leaf_b",
    ],
    target = ":ambiguous_consumer",
)

plan_fix_test(
    name = "private_header_test",
    add_implementation_deps = [":private_leaf"],
    target = ":private_consumer",
)

# With disabled implementation-dependency optimization, a privately used missing dependency must be added to deps
plan_fix_test(
    name = "private_header_without_optimization_test",
    add_deps = [":private_leaf"],
    target = ":private_consumer_without_optimization",
)

# Public deps take precedence when their headers are used in both public and private files.
plan_fix_test(
    name = "public_and_private_test",
    add_deps = [":private_leaf"],
    target = ":public_and_private_consumer",
)

# Show that we automatically realize a dependency used only in srcs is still added to deps if the target under inspection is not a cc_library
plan_fix_test(
    name = "binary_test",
    add_deps = [":private_leaf"],
    target = ":binary_consumer",
)

plan_fix_test(
    name = "external_header_test",
    add_deps = ["@nlohmann_json//:json"],
    target = ":external_consumer",
)
