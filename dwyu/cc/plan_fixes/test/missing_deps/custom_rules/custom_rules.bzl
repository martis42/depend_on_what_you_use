"""Custom rules for header-provider traversal tests."""

load("@rules_cc//cc/common:cc_common.bzl", "cc_common")
load("@rules_cc//cc/common:cc_info.bzl", "CcInfo")

def _custom_cc_impl(ctx):
    all_deps_cc_info = [ctx.attr.one[CcInfo]]
    for dep in ctx.attr.many:
        if CcInfo in dep:
            all_deps_cc_info.append(dep[CcInfo])

    # Non typical behavior for implementation_deps, but for test purposes we include them in the merged CcInfo.
    for dep in ctx.attr.implementation_deps:
        if CcInfo in dep:
            all_deps_cc_info.append(dep[CcInfo])
    own_cc_info = CcInfo(compilation_context = cc_common.create_compilation_context(
        headers = depset(ctx.files.hdrs),
    ))
    return cc_common.merge_cc_infos(direct_cc_infos = [own_cc_info], cc_infos = all_deps_cc_info)

custom_cc = rule(
    implementation = _custom_cc_impl,
    attrs = {
        "hdrs": attr.label_list(allow_files = True),
        "implementation_deps": attr.label_list(),
        "many": attr.label_list(allow_files = True),
        "one": attr.label(providers = [CcInfo]),
    },
)

def _non_cc_impl(_ctx):
    return []

non_cc = rule(
    implementation = _non_cc_impl,
)
