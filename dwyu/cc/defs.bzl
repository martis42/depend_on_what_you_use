"""
Public symbols available to DWYU users.
"""

load("//dwyu/cc/aspect:factory.bzl", _dwyu_cc_aspect_factory = "dwyu_cc_aspect_factory")
load(
    "//dwyu/cc/cc_info_mapping:cc_info_mapping.bzl",
    _MAP_DIRECT_DEPS = "MAP_DIRECT_DEPS",
    _MAP_DIRECT_DEPS_GREEDILY = "MAP_DIRECT_DEPS_GREEDILY",
    _MAP_EXPLICIT_DEPS = "MAP_EXPLICIT_DEPS",
    _MAP_TRANSITIVE_DEPS = "MAP_TRANSITIVE_DEPS",
    _MAP_TRANSITIVE_DEPS_GREEDILY = "MAP_TRANSITIVE_DEPS_GREEDILY",
    _dwyu_make_cc_info_mapping = "dwyu_make_cc_info_mapping",
)
load("//dwyu/cc/plan_fixes:aspect.bzl", _dwyu_cc_plan_fixes = "dwyu_cc_plan_fixes")

dwyu_cc_aspect_factory = _dwyu_cc_aspect_factory

dwyu_cc_plan_fixes = _dwyu_cc_plan_fixes

dwyu_make_cc_info_mapping = _dwyu_make_cc_info_mapping
MAP_DIRECT_DEPS = _MAP_DIRECT_DEPS
MAP_DIRECT_DEPS_GREEDILY = _MAP_DIRECT_DEPS_GREEDILY
MAP_EXPLICIT_DEPS = _MAP_EXPLICIT_DEPS
MAP_TRANSITIVE_DEPS = _MAP_TRANSITIVE_DEPS
MAP_TRANSITIVE_DEPS_GREEDILY = _MAP_TRANSITIVE_DEPS_GREEDILY
