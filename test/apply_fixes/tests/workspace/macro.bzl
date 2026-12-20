load("@rules_cc//cc:cc_library.bzl", "cc_library")

def generated_cc_library(name, deps):
    cc_library(
        name = name + "_generated",
        srcs = ["empty.cpp"],
        deps = deps,
    )
