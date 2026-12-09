load("@rules_cc//cc:cc_binary.bzl", "cc_binary")

exports_files(
    ["aspect.bzl"],
    visibility = ["//visibility:public"],
)

cc_binary(
    name = "main",
    srcs = ["main.cpp"],
    visibility = ["//visibility:public"],
    deps = [
        "//dwyu/cc/private:program_options",
        "//dwyu/cc/private:utils",
        "@nlohmann_json//:singleheader-json",
    ],
)
