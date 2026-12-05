load("@rules_cc//cc:cc_binary.bzl", "cc_binary")
load("@rules_cc//cc:cc_library.bzl", "cc_library")

exports_files(
    ["aspect.bzl"],
    visibility = ["//visibility:public"],
)

cc_binary(
    name = "main",
    srcs = ["main.cpp"],
    visibility = ["//visibility:public"],
    deps = [
        ":plan_fixes",
        "//dwyu/cc/private:program_options",
        "//dwyu/cc/private:utils",
        "@nlohmann_json//:singleheader-json",
    ],
)

cc_library(
    name = "plan_fixes",
    srcs = ["plan_fixes.cpp"],
    hdrs = ["plan_fixes.h"],
    visibility = ["//dwyu/cc/plan_fixes/test:__pkg__"],
    deps = [
        "@nlohmann_json//:singleheader-json",
    ],
)
