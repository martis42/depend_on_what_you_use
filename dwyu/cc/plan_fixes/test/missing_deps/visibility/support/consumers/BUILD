load("@rules_cc//cc:cc_library.bzl", "cc_library")

package(default_visibility = ["//dwyu/cc/plan_fixes/test/missing_deps/visibility:__pkg__"])

cc_library(
    name = "public_consumer",
    hdrs = ["public_consumer.h"],
    deps = ["//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/providers:bridge"],
)

cc_library(
    name = "limited_matching_consumer",
    hdrs = ["limited_matching_consumer.h"],
    deps = ["//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/providers:bridge"],
)

cc_library(
    name = "private_consumer",
    hdrs = ["private_consumer.h"],
    deps = ["//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/providers:bridge"],
)

cc_library(
    name = "limited_nonmatching_consumer",
    hdrs = ["limited_nonmatching_consumer.h"],
    deps = ["//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/providers:bridge"],
)

cc_library(
    name = "unknown_repo_consumer",
    hdrs = ["limited_nonmatching_consumer.h"],
    deps = ["//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/providers:unknown_repo_bridge"],
)

cc_library(
    name = "implicit_private_consumer",
    hdrs = ["implicit_private_consumer.h"],
    deps = ["//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/providers:bridge"],
)

cc_library(
    name = "implicit_public_consumer",
    hdrs = ["implicit_public_consumer.h"],
    deps = ["//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/public_defaults:bridge"],
)

cc_library(
    name = "default_private_consumer",
    hdrs = ["default_private_consumer.h"],
    deps = ["//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/private_defaults:bridge"],
)

cc_library(
    name = "group_matching_consumer",
    hdrs = ["group_matching_consumer.h"],
    deps = ["//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/providers:bridge"],
)

cc_library(
    name = "group_nonmatching_consumer",
    hdrs = ["group_nonmatching_consumer.h"],
    deps = ["//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/providers:bridge"],
)

cc_library(
    name = "ambiguous_consumer",
    hdrs = ["ambiguous_consumer.h"],
    deps = ["//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/providers:ambiguous_bridge"],
)
