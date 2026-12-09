load("@rules_cc//cc:cc_library.bzl", "cc_library")
load("//dwyu/cc/plan_fixes/test:plan_fixes_test.bzl", "plan_fix_test")

cc_library(
    name = "missing_public_a",
    hdrs = ["missing_public_a.h"],
)

cc_library(
    name = "missing_public_b",
    hdrs = ["missing_public_b.h"],
)

cc_library(
    name = "missing_private_a",
    hdrs = ["missing_private_a.h"],
)

cc_library(
    name = "missing_private_b",
    hdrs = ["missing_private_b.h"],
)

cc_library(
    name = "missing_public_and_private",
    hdrs = [
        "missing_public_and_private_private.h",
        "missing_public_and_private_public.h",
    ],
)

cc_library(
    name = "bridge",
    hdrs = ["bridge.h"],
    deps = [
        ":missing_private_a",
        ":missing_private_b",
        ":missing_public_a",
        ":missing_public_and_private",
        ":missing_public_b",
    ],
)

cc_library(
    name = "move_to_private",
    hdrs = ["move_to_private.h"],
)

cc_library(
    name = "unused_public_a",
    hdrs = ["unused_public_a.h"],
)

cc_library(
    name = "unused_public_b",
    hdrs = ["unused_public_b.h"],
)

cc_library(
    name = "unused_private_a",
    hdrs = ["unused_private_a.h"],
)

cc_library(
    name = "unused_private_b",
    hdrs = ["unused_private_b.h"],
)

cc_library(
    name = "consumer",
    srcs = ["consumer.cpp"],
    hdrs = ["consumer.h"],
    implementation_deps = [
        ":unused_private_a",
        ":unused_private_b",
    ],
    deps = [
        ":bridge",
        ":move_to_private",
        ":unused_public_a",
        ":unused_public_b",
    ],
)

plan_fix_test(
    name = "multiple_fixes_test",
    add_deps = [
        ":missing_public_a",
        ":missing_public_and_private",
        ":missing_public_b",
    ],
    add_implementation_deps = [
        ":missing_private_a",
        ":missing_private_b",
        ":move_to_private",
    ],
    remove_deps = [
        ":move_to_private",
        ":unused_public_a",
        ":unused_public_b",
    ],
    remove_implementation_deps = [
        ":unused_private_a",
        ":unused_private_b",
    ],
    target = ":consumer",
)
