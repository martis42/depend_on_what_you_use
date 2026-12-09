"""Test generated fix plans against declared expectations."""

load("@rules_python//python:py_test.bzl", "py_test")
load("//dwyu/cc:defs.bzl", "dwyu_cc_aspect_factory")
load("//dwyu/cc/plan_fixes:aspect.bzl", "dwyu_cc_plan_fixes")

_dwyu = dwyu_cc_aspect_factory(analysis_optimizes_impl_deps = True)

def _fix_plan_impl(ctx):
    expected = ctx.actions.declare_file(ctx.label.name + "_expected.json")
    expected_plan = {
        "add": {
            "deps": sorted([str(dep.label) for dep in ctx.attr.add_deps]),
            "implementation_deps": sorted([str(dep.label) for dep in ctx.attr.add_implementation_deps]),
        },
        "remove": {
            "deps": sorted([str(dep.label) for dep in ctx.attr.remove_deps]),
            "implementation_deps": sorted([str(dep.label) for dep in ctx.attr.remove_implementation_deps]),
        },
        "target": str(ctx.attr.target.label),
    }
    if ctx.attr.add_deps_one_of:
        expected_plan["add_deps_one_of"] = sorted([str(dep.label) for dep in ctx.attr.add_deps_one_of])
    ctx.actions.write(expected, json.encode(expected_plan))
    return [OutputGroupInfo(
        actual = ctx.attr.target[OutputGroupInfo].dwyu_fixes,
        expected = depset([expected]),
    )]

_fix_plan = rule(
    implementation = _fix_plan_impl,
    attrs = {
        "add_deps": attr.label_list(),
        "add_deps_one_of": attr.label_list(),
        "add_implementation_deps": attr.label_list(),
        "dwyu_analysis_optimizes_impl_deps": attr.bool(
            default = True,
            doc = "We need to define this explicitly due this being an aspect_parameter, which has to be explicitly in a rule based on an aspect if the parameter is by default False.",
        ),
        "dwyu_verbose": attr.bool(
            default = False,
            doc = "We need to define this explicitly due this being an aspect_parameter, which has to be explicitly in a rule based on an aspect if the parameter is by default False.",
        ),
        "remove_deps": attr.label_list(),
        "remove_implementation_deps": attr.label_list(),
        "target": attr.label(
            mandatory = True,
            aspects = [_dwyu, dwyu_cc_plan_fixes],
        ),
    },
)

def plan_fix_test(name, target, add_deps = [], add_implementation_deps = [], remove_deps = [], remove_implementation_deps = [], add_deps_one_of = []):
    """Compare the planned fix for a target with the expected dependency changes.

    Args:
        name: Test name.
        target: Target to analyze.
        add_deps: Dependencies expected to be added to deps.
        add_implementation_deps: Dependencies expected to be added to implementation_deps.
        remove_deps: Dependencies expected to be removed from deps.
        remove_implementation_deps: Dependencies expected to be removed from implementation_deps.
        add_deps_one_of: Candidates of which exactly one is expected in deps, in addition to add_deps.
    """
    plan = name + "_plan"
    actual = name + "_actual"
    expected = name + "_expected"
    _fix_plan(
        name = plan,
        target = target,
        add_deps = add_deps,
        add_deps_one_of = add_deps_one_of,
        add_implementation_deps = add_implementation_deps,
        remove_deps = remove_deps,
        remove_implementation_deps = remove_implementation_deps,
    )
    native.filegroup(name = actual, srcs = [":" + plan], output_group = "actual")
    native.filegroup(name = expected, srcs = [":" + plan], output_group = "expected")
    py_test(
        name = name,
        srcs = ["//dwyu/cc/plan_fixes/test:check_plan.py"],
        main = "//dwyu/cc/plan_fixes/test:check_plan.py",
        args = ["$(location :" + actual + ")", "$(location :" + expected + ")"],
        data = [":" + actual, ":" + expected],
    )
