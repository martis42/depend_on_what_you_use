load("@rules_cc//cc/common:cc_common.bzl", "cc_common")
load("@rules_cc//cc/common:cc_info.bzl", "CcInfo")

def _custom_cc_rule_impl(ctx):
    own_cc_info = CcInfo(compilation_context = cc_common.create_compilation_context(
        headers = depset(ctx.files.hdrs),
    ))
    return [own_cc_info]

custom_cc_rule = rule(
    implementation = _custom_cc_rule_impl,
    attrs = {
        "hdrs": attr.label_list(allow_files = [".h"]),
    },
)

def _custom_cc_bridge_impl(ctx):
    return [cc_common.merge_cc_infos(
        direct_cc_infos = [],
        cc_infos = [dep[CcInfo] for dep in ctx.attr.libraries],
    )]

custom_cc_bridge = rule(
    implementation = _custom_cc_bridge_impl,
    attrs = {
        "libraries": attr.label_list(providers = [CcInfo]),
    },
)
