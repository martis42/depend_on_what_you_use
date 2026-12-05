load("@rules_cc//cc:cc_library.bzl", "cc_library")

package(default_visibility = ["//visibility:private"])

# In principle this test is superfluous since this target would either way private due to not declaring any visibility explicitly.
# Still we test it to be sure there is no edge case hidden here.
cc_library(
    name = "leaf",
    hdrs = ["leaf.h"],
)

cc_library(
    name = "bridge",
    hdrs = ["bridge.h"],
    visibility = ["//visibility:public"],
    deps = [":leaf"],
)
