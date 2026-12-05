"""Generate headers used by the missing-dependency tests."""

def _generated_header_impl(ctx):
    output = ctx.actions.declare_file(ctx.label.name)
    ctx.actions.write(output, "#ifndef DWYU_CC_PLAN_FIXES_TEST_MISSING_DEPS_GENERATED_H\n#define DWYU_CC_PLAN_FIXES_TEST_MISSING_DEPS_GENERATED_H\n\n#endif // DWYU_CC_PLAN_FIXES_TEST_MISSING_DEPS_GENERATED_H\n")
    return [DefaultInfo(files = depset([output]))]

generated_header = rule(implementation = _generated_header_impl)

def _header_tree_impl(ctx):
    output = ctx.actions.declare_directory(ctx.label.name)
    ctx.actions.run(
        executable = ctx.executable._creator,
        arguments = [output.path],
        outputs = [output],
    )
    return [DefaultInfo(files = depset([output]))]

header_tree = rule(
    implementation = _header_tree_impl,
    attrs = {
        "_creator": attr.label(
            default = Label("//dwyu/cc/plan_fixes/test/missing_deps/non_cc_target_files:create_header_tree"),
            executable = True,
            cfg = "exec",
        ),
    },
)
