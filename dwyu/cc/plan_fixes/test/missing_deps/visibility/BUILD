load("//dwyu/cc/plan_fixes/test:plan_fixes_test.bzl", "plan_fix_test")

_SUPPORT_PKG = "dwyu/cc/plan_fixes/test/missing_deps/visibility/support/"

# Some tests do not add targets.
# They can't find a dependency providing the desired header which is visible to the target under inspection.
# Either because the targets providing the header are indeed not visible to the target under inspection, or because our heuristic can't process it and assumes private by default.

plan_fix_test(
    name = "public_test",
    add_deps = ["//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/providers:public"],
    target = "//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/consumers:public_consumer",
)

plan_fix_test(
    name = "limited_matching_test",
    add_deps = ["//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/providers:limited_matching"],
    target = "//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/consumers:limited_matching_consumer",
)

plan_fix_test(
    name = "private_test",
    target = "//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/consumers:private_consumer",
    unresolved_headers = {_SUPPORT_PKG + "providers/private.h": ["//" + _SUPPORT_PKG + "providers:private"]},
)

plan_fix_test(
    name = "limited_nonmatching_test",
    target = "//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/consumers:limited_nonmatching_consumer",
    unresolved_headers = {_SUPPORT_PKG + "providers/limited_nonmatching.h": ["//" + _SUPPORT_PKG + "providers:limited_nonmatching"]},
)

plan_fix_test(
    name = "unknown_repo_test",
    target = "//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/consumers:unknown_repo_consumer",
    unresolved_headers = {_SUPPORT_PKG + "providers/limited_nonmatching.h": ["//" + _SUPPORT_PKG + "providers:unknown_repo"]},
)

plan_fix_test(
    name = "implicit_private_test",
    target = "//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/consumers:implicit_private_consumer",
    unresolved_headers = {_SUPPORT_PKG + "providers/implicit_private.h": ["//" + _SUPPORT_PKG + "providers:implicit_private"]},
)

plan_fix_test(
    name = "implicit_public_test",
    target = "//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/consumers:implicit_public_consumer",
    unresolved_headers = {_SUPPORT_PKG + "public_defaults/leaf.h": ["//" + _SUPPORT_PKG + "public_defaults:leaf"]},
)

plan_fix_test(
    name = "default_private_test",
    target = "//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/consumers:default_private_consumer",
    unresolved_headers = {_SUPPORT_PKG + "private_defaults/leaf.h": ["//" + _SUPPORT_PKG + "private_defaults:leaf"]},
)

plan_fix_test(
    name = "group_matching_test",
    target = "//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/consumers:group_matching_consumer",
    unresolved_headers = {_SUPPORT_PKG + "providers/group_matching.h": ["//" + _SUPPORT_PKG + "providers:group_matching"]},
)

plan_fix_test(
    name = "group_nonmatching_test",
    target = "//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/consumers:group_nonmatching_consumer",
    unresolved_headers = {_SUPPORT_PKG + "providers/group_nonmatching.h": ["//" + _SUPPORT_PKG + "providers:group_nonmatching"]},
)

plan_fix_test(
    name = "visible_over_private_test",
    add_deps = ["//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/providers:ambiguous_confirmed"],
    target = "//dwyu/cc/plan_fixes/test/missing_deps/visibility/support/consumers:ambiguous_consumer",
)
