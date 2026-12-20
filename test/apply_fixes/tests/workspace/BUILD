load("@rules_cc//cc:cc_binary.bzl", "cc_binary")
load("@rules_cc//cc:cc_library.bzl", "cc_library")
load(":custom_rule.bzl", "custom_cc_bridge", "custom_cc_rule")
load(":macro.bzl", "generated_cc_library")

cc_library(
    name = "unused_dep",
    hdrs = ["unused_dep.h"],
)

cc_library(
    name = "private_dep",
    hdrs = ["private_dep.h"],
)

cc_library(
    name = "missing_dep",
    hdrs = ["missing_dep.h"],
)

cc_library(
    name = "bridge",
    deps = [
        ":missing_dep",
        "@external_dep//sub/dir:external_dep",
    ],
)

alias(
    name = "unused_dep_alias",
    actual = ":unused_dep",
)

custom_cc_rule(
    name = "missing_custom_dep",
    hdrs = ["missing_custom_dep.h"],
)

custom_cc_bridge(
    name = "bridge_custom_rules",
    libraries = [":missing_custom_dep"],
)

# Test target with multiple DWYU violations which we expect to fix via the applying fixes tool
cc_library(
    name = "consumer",
    srcs = ["consumer.cpp"],
    hdrs = ["consumer.h"],
    deps = [
        # Bridge to missing dependencies which we use and expect to be added as dependency
        ":bridge",
        # Bridge to custom rules showing we are not just discovering headers provided through official cc_* rules or rules using the 'deps' attribute to aggregate dependencies.
        ":bridge_custom_rules",
        # Expected to be moved to implementation_deps
        ":private_dep",
        # Also expected to be moved to implementation_deps, making sure buildozer handles "full path" labels correctly as well
        "//tests/workspace/other:private_dep",
        # Expected to be removed
        ":unused_dep",
        # Also expected to be removed, making sure buildozer handles "full path" labels correctly as well
        "//tests/workspace/other:unused_dep",
        # Removing this would fail without the mapping between canonical and apparent repository names known to the tool.
        "@rules_cc//cc/runfiles",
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

cc_library(
    name = "visibility_bridge",
    deps = ["//tests/workspace/default_visibility:provider"],
)

cc_binary(
    name = "visibility_consumer",
    srcs = ["visibility_consumer.cpp"],
    deps = [":visibility_bridge"],
)
