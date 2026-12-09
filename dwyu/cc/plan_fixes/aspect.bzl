"""Experimental aspect that converts DWYU reports into dependency-fix instructions."""

load("@rules_cc//cc/common:cc_info.bzl", "CcInfo")
load("//dwyu/cc/aspect:providers.bzl", "DwyuReportInfo")
load("//dwyu/private:utils.bzl", "make_param_file_args")

HeaderProvidersInfo = provider(
    doc = "The headers provided by this target and its transitive deps.",
    fields = {
        "dependency_headers": "Encoded header records from this target's transitive deps.",
        "headers": "Encoded header paths, providing target labels.",
    },
)

def dependency_is_visible(visibility, dependency, target):
    """
    Determine whether a dependency is visible to a target.

    The visibility list comes from the dependency's rule attribute.
    There are some distinct cases in handling it:

    - An empty list '[]'.
      Please note setting for a target 'visibility = None' yields for the aspect value '[]', but explicitly setting 'visibility = []' yields '[//visibility:private]'.
      We see an empty list whenever a target does not explicitly set its visibility.
      By default this means the target has private visibility, unless overridden by a package default.
      Package default visibility is however invisible to aspects, so we treat an empty list as private even when the package default grants access.
    - A list containing a concrete visibility specification which we can analyze by comparing labels:
      - //visibility:public grants access to all targets.
      - //visibility:private grants access only within the dependency's package.
      - //package:__pkg__ grants access to that package and the dependency's package.
      - //package:__subpackages__ grants access to that package, its subpackages and the dependency's package.
    - A list containing a package group label.
      We cannot analyze package group visibility in aspect scope, so we treat package groups as private.

    An explicit entry that grants access takes precedence over package groups.
    Also, if a dependency is from the same package, it is always visible to the target.

    Args:
        visibility: List of visibility labels for the dependency.
        dependency: Label of the dependency.
        target: Label of the target trying to access the dependency.

    Returns:
        True if the target is allowed to access the dependency, False otherwise.
    """

    if dependency.repo_name == target.repo_name and dependency.package == target.package:
        # Targets in the same package are always visible to each other.
        return True

    if not visibility:
        # An empty list is the value associated with a target that does not explicitly set its visibility.
        # This may be wrong when the package default visibility grants access, which is however invisible to this aspect.
        return False

    for entry in visibility:
        label = Label(entry)
        if label == Label("@@//visibility:public"):
            return True
        if label.name == "__pkg__":
            if label.repo_name == target.repo_name and label.package == target.package:
                return True
        elif label.name == "__subpackages__":
            if (
                label.repo_name == target.repo_name and
                (not label.package or target.package == label.package or target.package.startswith(label.package + "/"))
            ):
                return True

    # We reach here if either the explicit visibility statements did not match or some visibility entries are package groups targets.
    # In this aspect we can't analyze package groups.
    # Thus we are defensive and assume private visibility for any unresolved case.
    return False

def _choose_dependency(header, candidates):
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) == 0:
        # buildifier: disable=print
        print("DWYU - WARNING: Could not find any dependency candidate for header {}".format(header))
        return None

    # buildifier: disable=print
    print("DWYU - WARNING: Found multiple dependencies offering header {}: {}".format(header, ", ".join(sorted(candidates))))
    return candidates[0]

def select_header_providers(headers, target):
    """Choose exactly one providing target per header, or an empty string if none is visible.

    Args:
        headers: JSON encoded [header, dependency, visibility] records of the transitive deps.
        target: Label of the target under inspection.

    Returns:
        A list of JSON encoded [header, dependency] pairs sorted by header.
    """
    candidates = {}
    for entry in headers:
        header, dependency, visibility = json.decode(entry)
        candidates.setdefault(header, [])
        if dependency_is_visible(visibility, Label(dependency), target):
            candidates[header].append(dependency)
    return [
        json.encode([header, _choose_dependency(header, deps) or ""])
        for header, deps in sorted(candidates.items())
    ]

def _header_providers_impl(target, ctx):
    direct_headers = []
    if CcInfo in target:
        visibility = [str(label) for label in ctx.rule.attr.visibility]

        # A trailing slash marks a tree artifact for matching its files in the fixes tool.
        direct_headers = [
            json.encode([header.path + ("/" if header.is_directory else ""), str(target.label), visibility])
            for header in target[CcInfo].compilation_context.direct_headers
        ]

    transitive_headers = []
    if ctx.rule != None and hasattr(ctx.rule.attr, "deps"):
        transitive_headers = [
            dep[HeaderProvidersInfo].headers
            for dep in ctx.rule.attr.deps
            if HeaderProvidersInfo in dep
        ]

    return [HeaderProvidersInfo(
        headers = depset(direct = direct_headers, transitive = transitive_headers),
        dependency_headers = depset(transitive = transitive_headers),
    )]

_header_providers = aspect(
    implementation = _header_providers_impl,
    attr_aspects = ["deps"],
    provides = [HeaderProvidersInfo],
)

def _dwyu_cc_plan_fixes_impl(target, ctx):
    if DwyuReportInfo not in target:
        return []
    report = target[DwyuReportInfo].report
    output = ctx.actions.declare_file(ctx.label.name + "_dwyu_fixes.json")
    if report:
        args = make_param_file_args(ctx)
        args.add("--output", output)
        args.add("--report", report)
        args.add_all("--headers", select_header_providers(target[HeaderProvidersInfo].dependency_headers.to_list(), target.label))
        ctx.actions.run(
            executable = ctx.executable._tool,
            inputs = depset([report]),
            outputs = [output],
            arguments = [args],
            mnemonic = "DwyuPlanFixes",
        )
    else:
        # DWYU analysis was skipped for this target
        ctx.actions.write(output, json.encode({
            "add": {"deps": [], "implementation_deps": []},
            "remove": {"deps": [], "implementation_deps": []},
            "target": str(target.label),
        }))
    return [OutputGroupInfo(dwyu_fixes = depset([output]))]

dwyu_cc_plan_fixes = aspect(
    implementation = _dwyu_cc_plan_fixes_impl,
    required_aspect_providers = [[DwyuReportInfo], [HeaderProvidersInfo]],
    requires = [_header_providers],
    attrs = {
        "_tool": attr.label(
            default = Label("//dwyu/cc/plan_fixes:main"),
            executable = True,
            cfg = "exec",
        ),
    },
)
