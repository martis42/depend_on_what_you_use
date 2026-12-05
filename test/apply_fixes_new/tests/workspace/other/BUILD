load("@rules_cc//cc:cc_library.bzl", "cc_library")

cc_library(
    name = "unused_dep",
    hdrs = ["unused_dep.h"],
    visibility = ["//tests/workspace:__pkg__"],
)

cc_library(
    name = "private_dep",
    hdrs = ["private_dep.h"],
    visibility = ["//tests/workspace:__pkg__"],
)
