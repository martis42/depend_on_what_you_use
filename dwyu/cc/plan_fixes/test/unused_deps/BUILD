load("@rules_cc//cc:cc_library.bzl", "cc_library")
load("//dwyu/cc/plan_fixes/test:plan_fixes_test.bzl", "plan_fix_test")

cc_library(
    name = "used",
    hdrs = ["used.h"],
)

cc_library(
    name = "unused",
    hdrs = ["unused.h"],
)

cc_library(
    name = "unused_private_dep",
    hdrs = ["unused_private.h"],
)

cc_library(
    name = "unused_public",
    hdrs = ["public_use.h"],
    deps = [
        ":unused",
        ":used",
        # Unused external dependency
        "@nlohmann_json//:json",
    ],
)

cc_library(
    name = "unused_private",
    srcs = ["private_use.cpp"],
    implementation_deps = [
        ":unused",
        ":used",
    ],
)

cc_library(
    name = "unused_public_and_private",
    srcs = ["private_use.cpp"],
    hdrs = ["public_use.h"],
    implementation_deps = [":unused_private_dep"],
    deps = [
        ":unused",
        ":used",
    ],
)

plan_fix_test(
    name = "unused_public_test",
    remove_deps = [
        ":unused",
        "@nlohmann_json//:json",
    ],
    target = ":unused_public",
)

plan_fix_test(
    name = "unused_private_test",
    remove_implementation_deps = [":unused"],
    target = ":unused_private",
)

plan_fix_test(
    name = "unused_public_and_private_test",
    remove_deps = [":unused"],
    remove_implementation_deps = [":unused_private_dep"],
    target = ":unused_public_and_private",
)
