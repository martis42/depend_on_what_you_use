load("@rules_cc//cc:cc_library.bzl", "cc_library")
load("//dwyu/cc/plan_fixes/test:plan_fixes_test.bzl", "plan_fix_test")

cc_library(
    name = "public_dep",
    hdrs = ["public_dep.h"],
)

cc_library(
    name = "private_dep",
    hdrs = ["private_dep.h"],
)

cc_library(
    name = "private_use",
    srcs = ["private_use.cpp"],
    hdrs = ["public_use.h"],
    deps = [
        ":private_dep",
        ":public_dep",
    ],
)

plan_fix_test(
    name = "private_use_test",
    add_implementation_deps = [":private_dep"],
    remove_deps = [":private_dep"],
    target = ":private_use",
)
