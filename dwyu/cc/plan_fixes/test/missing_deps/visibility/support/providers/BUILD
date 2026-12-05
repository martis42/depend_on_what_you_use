load("@rules_cc//cc:cc_library.bzl", "cc_library")

package_group(
    name = "matching_group",
    packages = [
        "//dwyu/cc/plan_fixes/test/missing_deps/visibility",
        "//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/consumers",
    ],
)

package_group(
    name = "nonmatching_group",
    packages = ["//dwyu/cc/plan_fixes/test/missing_deps/visibility/other"],
)

cc_library(
    name = "public",
    hdrs = ["public.h"],
    visibility = ["//visibility:public"],
)

cc_library(
    name = "limited_matching",
    hdrs = ["limited_matching.h"],
    visibility = [
        "//dwyu/cc/plan_fixes/test/missing_deps/visibility:__pkg__",
        "//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/consumers:__pkg__",
    ],
)

cc_library(
    name = "private",
    hdrs = ["private.h"],
    visibility = ["//visibility:private"],
)

cc_library(
    name = "limited_nonmatching",
    hdrs = ["limited_nonmatching.h"],
    visibility = ["//dwyu/cc/plan_fixes/test/missing_deps/visibility/other:__pkg__"],
)

cc_library(
    name = "unknown_repo",
    hdrs = ["limited_nonmatching.h"],
    visibility = [
        "@unavailable_visibility_repo//foo:__subpackages__",
    ],
)

cc_library(
    name = "unknown_repo_bridge",
    hdrs = ["bridge.h"],
    visibility = ["//visibility:public"],
    deps = [":unknown_repo"],
)

cc_library(
    name = "implicit_private",
    hdrs = ["implicit_private.h"],
)

cc_library(
    name = "group_matching",
    hdrs = ["group_matching.h"],
    visibility = [":matching_group"],
)

cc_library(
    name = "group_nonmatching",
    hdrs = ["group_nonmatching.h"],
    visibility = [":nonmatching_group"],
)

cc_library(
    name = "ambiguous_assumed",
    hdrs = ["ambiguous.h"],
)

cc_library(
    name = "ambiguous_confirmed",
    hdrs = ["ambiguous.h"],
    visibility = ["//visibility:public"],
)

cc_library(
    name = "ambiguous_bridge",
    hdrs = ["bridge.h"],
    visibility = ["//visibility:public"],
    deps = [
        ":ambiguous_assumed",
        ":ambiguous_confirmed",
    ],
)

cc_library(
    name = "bridge",
    hdrs = ["bridge.h"],
    visibility = ["//visibility:public"],
    deps = [
        ":group_matching",
        ":group_nonmatching",
        ":implicit_private",
        ":limited_matching",
        ":limited_nonmatching",
        ":private",
        ":public",
    ],
)
