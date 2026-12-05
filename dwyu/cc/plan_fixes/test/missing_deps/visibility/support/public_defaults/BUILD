load("@rules_cc//cc:cc_library.bzl", "cc_library")

package(default_visibility = ["//visibility:public"])

cc_library(
    name = "leaf",
    hdrs = ["leaf.h"],
)

cc_library(
    name = "bridge",
    hdrs = ["bridge.h"],
    deps = [":leaf"],
)
