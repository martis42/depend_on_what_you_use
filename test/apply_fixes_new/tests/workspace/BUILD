load("@rules_cc//cc:cc_library.bzl", "cc_library")
load(":macro.bzl", "generated_cc_library")

cc_library(
    name = "unused_dep",
    hdrs = ["unused_dep.h"],
)

cc_library(
    name = "public_dep",
    hdrs = ["public_dep.h"],
)

cc_library(
    name = "missing_dep",
    hdrs = ["missing_dep.h"],
)

cc_library(
    name = "bridge",
    hdrs = ["bridge.h"],
    deps = [":missing_dep"],
)

alias(
    name = "unused_dep_alias",
    actual = ":unused_dep",
)

cc_library(
    name = "consumer",
    srcs = ["consumer.cpp"],
    hdrs = ["consumer.h"],
    deps = [
        ":bridge",
        ":public_dep",
        ":unused_dep",
    ],
)

# Macro generating targets which buildozer cannot see by parsing this BUILD file.
generated_cc_library(
    name = "macro_target",
    deps = [":unused_dep"],
)

# DWYU reports the resolved target, while buildozer sees the alias in this deps list.
# Thus, buildozer cannot modify the dependency reported by DWYU.
cc_library(
    name = "return_code_3_consumer",
    srcs = ["empty.cpp"],
    deps = [":unused_dep_alias"],
)
