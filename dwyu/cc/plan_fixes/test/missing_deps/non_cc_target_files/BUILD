load("@rules_cc//cc:cc_library.bzl", "cc_library")
load("@rules_python//python:py_binary.bzl", "py_binary")
load("//dwyu/cc/plan_fixes/test:plan_fixes_test.bzl", "plan_fix_test")
load(":generated_headers.bzl", "generated_header", "header_tree")

py_binary(
    name = "create_header_tree",
    srcs = ["create_header_tree.py"],
)

generated_header(name = "generated.h")

header_tree(name = "generated_tree.h")

filegroup(
    name = "headers",
    srcs = ["filegroup_header.h"],
)

cc_library(
    name = "generated_leaf",
    hdrs = [":generated.h"],
)

cc_library(
    name = "generated_bridge",
    hdrs = ["bridge.h"],
    deps = [":generated_leaf"],
)

cc_library(
    name = "generated_consumer",
    hdrs = ["generated_consumer.h"],
    deps = [":generated_bridge"],
)

cc_library(
    name = "tree_leaf",
    hdrs = [":generated_tree.h"],
)

cc_library(
    name = "tree_bridge",
    hdrs = ["bridge.h"],
    deps = [":tree_leaf"],
)

cc_library(
    name = "tree_consumer",
    hdrs = ["tree_consumer.h"],
    deps = [":tree_bridge"],
)

cc_library(
    name = "filegroup_leaf",
    hdrs = [":headers"],
)

cc_library(
    name = "filegroup_bridge",
    hdrs = ["bridge.h"],
    deps = [":filegroup_leaf"],
)

cc_library(
    name = "filegroup_consumer",
    hdrs = ["filegroup_consumer.h"],
    deps = [":filegroup_bridge"],
)

plan_fix_test(
    name = "generated_header_test",
    add_deps = [":generated_leaf"],
    target = ":generated_consumer",
)

plan_fix_test(
    name = "tree_header_test",
    add_deps = [":tree_leaf"],
    target = ":tree_consumer",
)

plan_fix_test(
    name = "filegroup_header_test",
    add_deps = [":filegroup_leaf"],
    target = ":filegroup_consumer",
)
