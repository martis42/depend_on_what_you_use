load("@rules_python//python:py_binary.bzl", "py_binary")
load("@rules_python//python:py_library.bzl", "py_library")

py_library(
    name = "lib",
    srcs = [
        "core.py",
        "summary.py",
    ],
    visibility = [":__subpackages__"],
    deps = ["@rules_python//python/runfiles"],
)

py_binary(
    name = "apply_fixes",
    srcs = ["main.py"],
    data = ["@buildozer_binary//:buildozer.exe"],
    # Compatibility to --experimental_python_import_all_repositories=false
    imports = ["../.."],
    main = "main.py",
    visibility = ["//visibility:public"],
    deps = [
        ":lib",
    ],
)

# Keeps the documented label of the legacy tool stable
alias(
    name = "apply_fixes_legacy",
    actual = "//dwyu/apply_fixes_legacy:apply_fixes_legacy",
    visibility = ["//visibility:public"],
)
