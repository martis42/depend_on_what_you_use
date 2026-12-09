load("@rules_cc//cc:action_names.bzl", "CPP_COMPILE_ACTION_NAME")
load("@rules_cc//cc:find_cc_toolchain.bzl", "find_cc_toolchain")
load("@rules_cc//cc/common:cc_common.bzl", "cc_common")
load("@rules_cc//cc/common:cc_info.bzl", "CcInfo")
load("//dwyu/cc/cc_info_mapping:providers.bzl", "DwyuCcInfoMappingInfo")
load("//dwyu/private:utils.bzl", "make_param_file_args", "string_to_bool")
load(":providers.bzl", "DwyuReportInfo")

# Map of '-std=c++XX' to the corresponding standard version
# Source for this mapping: https://gcc.gnu.org/onlinedocs/gcc/C-Dialect-Options.html#index-std-1
_CPP_AMENDMENTS_VERSIONS_MAP = {
    "0x": "11",
    "1y": "14",
    "1z": "17",
    "2a": "20",
    "2b": "23",
    "2c": "26",
    "2d": "29",
}

# Map of possible '__cplusplus' values to the corresponding C++ standard version
# Source for the mapping: https://en.cppreference.com/w/cpp/preprocessor/replace#Predefined_macros
_CPLUSPLUS_VERSIONS_MAP = {
    "199711": "98",
    "201103": "11",
    "201402": "14",
    "201703": "17",
    "202002": "20",
    "202302": "23",
    "202603": "26",
}

# While we are able to parse a wide range of version identifiers and associate them with specific c++ standards, our preprocessor is limited to specific versions.
# Keep in sync to 'getLanguageSupport(..)' from dwyu/cc/aspect/private/preprocessing/wave/process_files.h
# Keep this list sorted chronologically, the last entry is the default for 'latest'
_SUPPORTED_CPP_STANDARDS = ["98", "03", "11", "14", "17", "20", "23", "26"]

PREPROCESSOR_MODES = ["full", "ignore_system_includes", "fast"]

# Used for 'analysis_reports_unused_deps_without_headers'. Imaginary header
# associated with a dependency so it is never matched.
_DEP_WITHOUT_HEADERS_MARKER = "dwyu_nonexistent_dummy_header.hpp"

def _is_verbose(ctx):
    return ctx.attr.dwyu_verbose

def _is_external(ctx):
    return ctx.label.workspace_root.startswith("external")

def is_external_header(header):
    return header.owner != None and header.owner.repo_name != ""

def _hash(value):
    """
    Using '%x' prevents negative numbers being returned
    """
    return "%x" % hash(value)

def matches_target_pattern(label, pattern):
    """
    Check a label against the subset of the Bazel target pattern syntax supported by 'skip_targets'.

    The pattern is expected to be validated by the aspect factory. Meaning, we do not handle invalid patterns here.

    Args:
        label: The Label of the target under inspection
        pattern: A single pattern from the 'skip_targets' aspect configuration

    Returns:
        True if the label is matched by the pattern
    """
    repo, _, rest = pattern.partition("//")

    # Patterns without a repository prefix refer to the main repository, for which 'repo_name' is an empty string.
    # Users have to spell out the canonical repository name for external repositories.
    if repo.lstrip("@") != label.repo_name:
        return False

    if rest == "...":
        return True
    if rest.endswith("/..."):
        package_prefix = rest[:-len("/...")]
        return label.package == package_prefix or label.package.startswith(package_prefix + "/")

    package, _, name = rest.partition(":")
    if package != label.package:
        return False
    return name == "all" or name == label.name

def _is_skipped_target(ctx, target):
    return any([matches_target_pattern(target.label, pattern) for pattern in ctx.attr._skip_targets])

def _make_dwyu_config(ctx):
    """
    Some values can be configured by tags on top of the aspect factory attributes.
    For those values we have to combine the factory and tag configuration.
    For single state values the tag overwrites the factory config. For list values the tag adds to the factory config.
    """

    analysis_ignores_private_headers_from_deps = ctx.attr.dwyu_analysis_ignores_private_headers_from_deps
    analysis_optimizes_impl_deps = ctx.attr.dwyu_analysis_optimizes_impl_deps
    analysis_reports_missing_direct_deps = ctx.attr.dwyu_analysis_reports_missing_direct_deps
    analysis_reports_unused_deps = ctx.attr.dwyu_analysis_reports_unused_deps
    preprocessing_mode = ctx.attr._preprocessing_mode
    ignore_external_dependencies = ctx.attr._ignore_external_dependencies
    ignored_includes = []
    ignored_unused_deps = ctx.attr._ignored_unused_deps[:]

    for tag in ctx.rule.attr.tags:
        if tag.startswith("dwyu:ignore_private_headers_from_deps="):
            analysis_ignores_private_headers_from_deps = string_to_bool(tag.split("=", 1)[1])
        elif tag.startswith("dwyu:optimize_impl_deps="):
            analysis_optimizes_impl_deps = string_to_bool(tag.split("=", 1)[1])
        elif tag.startswith("dwyu:report_missing_direct_deps="):
            analysis_reports_missing_direct_deps = string_to_bool(tag.split("=", 1)[1])
        elif tag.startswith("dwyu:report_unused_deps="):
            analysis_reports_unused_deps = string_to_bool(tag.split("=", 1)[1])
        elif tag.startswith("dwyu:preprocessing_mode="):
            preprocessing_mode = tag.split("=", 1)[1]
            if preprocessing_mode not in PREPROCESSOR_MODES:
                fail("Provided invalid value '{}' for 'dwyu:preprocessing_mode' tag. Supported values are {}".format(preprocessing_mode, PREPROCESSOR_MODES))
        elif tag.startswith("dwyu:ignore_external_dependencies="):
            ignore_external_dependencies = string_to_bool(tag.split("=", 1)[1])
        elif tag.startswith("dwyu:ignore_include="):
            ignored_includes.append(tag.split("=", 1)[1])
        elif tag.startswith("dwyu:ignore_unused_dep="):
            ignored_unused_deps.append(tag.split("=", 1)[1])

    return struct(
        extra_ignored_includes = ignored_includes,
        ignored_unused_deps = ignored_unused_deps,
        ignore_external_dependencies = ignore_external_dependencies,
        preprocessing_mode = preprocessing_mode,
        ignore_private_headers_from_deps = analysis_ignores_private_headers_from_deps,
        optimize_impl_deps = analysis_optimizes_impl_deps,
        report_missing_direct_deps = analysis_reports_missing_direct_deps,
        report_unused_deps = analysis_reports_unused_deps,
    )

def _get_target_sources(rule):
    public_files = []
    private_files = []

    if hasattr(rule.attr, "srcs"):
        private_files.extend(rule.files.srcs)
    if hasattr(rule.attr, "hdrs"):
        public_files.extend(rule.files.hdrs)
    if hasattr(rule.attr, "textual_hdrs"):
        public_files.extend(rule.files.textual_hdrs)

    return public_files, private_files

def _get_relevant_header(target_cc, include_private_headers):
    if include_private_headers:
        return target_cc.direct_public_headers + target_cc.direct_private_headers + target_cc.direct_textual_headers
    else:
        return target_cc.direct_public_headers + target_cc.direct_textual_headers

def _get_includes(ctx, target_cc):
    includes = [target_cc.includes]
    quote_includes = [target_cc.quote_includes]
    external_includes = [target_cc.external_includes]
    system_includes = [target_cc.system_includes]
    if hasattr(ctx.rule.attr, "implementation_deps"):
        # Because of bug https://github.com/bazelbuild/bazel/issues/19663 the compilation context is not actually
        # containing the information to compile a target when it is using implementation_deps. Thus, we have to
        # aggregate this information ourselves.
        for impl_dep in ctx.rule.attr.implementation_deps:
            impl_dep_cc = impl_dep[CcInfo].compilation_context
            if impl_dep_cc.includes:
                includes.append(impl_dep_cc.includes)
            if impl_dep_cc.quote_includes:
                quote_includes.append(impl_dep_cc.quote_includes)
            if impl_dep_cc.external_includes:
                external_includes.append(impl_dep_cc.external_includes)
            if impl_dep_cc.system_includes:
                system_includes.append(impl_dep_cc.system_includes)

    return includes, quote_includes, external_includes, system_includes

def _process_target(ctx, target, config, output_path, is_target_under_inspection):
    processing_output = ctx.actions.declare_file(output_path)
    header_files = _get_relevant_header(
        target_cc = target.cc_info.compilation_context,
        include_private_headers = is_target_under_inspection or not config.ignore_private_headers_from_deps,
    )

    args = make_param_file_args(ctx)
    args.add("--target", str(target.label))
    args.add("--output", processing_output)
    args.add_all("--header_files", header_files, expand_directories = True, omit_if_empty = False)
    if not is_target_under_inspection and str(target.label) in ctx.attr._analysis_reports_unused_deps_without_headers:
        args.add("--header_files", "{}/{}".format(target.label.package, _DEP_WITHOUT_HEADERS_MARKER))
    if is_target_under_inspection:
        args.add("--is_target_under_inspection")
    if _is_verbose(ctx):
        args.add("--verbose")

    ctx.actions.run(
        inputs = header_files,
        executable = ctx.executable._tool_process_target,
        arguments = [args],
        mnemonic = "DwyuProcessTargetInfo",
        outputs = [processing_output],
    )

    return processing_output

def _process_dependencies(ctx, target, config, deps):
    return [_process_target(
        ctx,
        target = dep,
        config = config,
        output_path = "{}_processed_dep_{}.json".format(target.label.name, _hash(str(dep.label))),
        is_target_under_inspection = False,
    ) for dep in deps]

def _define_macro(defines, define):
    define_name = define.split("=", 1)[0]

    # For the cc_* rules copts attribute users have to double escape the quote character to define macros pointing to strings.
    # Our own processing however cannot handle double escaped characters and needs single escaping.
    defines[define_name] = define.replace('\\"', '\"')

def extract_defines_from_compiler_flags(compiler_flags):
    defines = {}

    expect_undefine_macro = False
    expect_define_macro = False
    for cflag in compiler_flags:
        if expect_undefine_macro:
            defines.pop(cflag, None)
            expect_undefine_macro = False
            continue
        if expect_define_macro:
            _define_macro(defines, cflag)
            expect_define_macro = False
            continue

        # Undefine macros with gcc/clang or MSVC syntax
        if cflag.startswith(("-U", "/U", "/u")):
            undefine = cflag[2:]
            defines.pop(undefine, None)
        elif cflag.startswith("--undefine-macro="):
            undefine = cflag[len("--undefine-macro="):]
            defines.pop(undefine, None)
        elif cflag == "--undefine-macro":
            expect_undefine_macro = True

        # Define macros with gcc/clang or MSVC syntax
        if cflag.startswith(("-D", "/D")):
            define = cflag[2:]
            _define_macro(defines, define)
        elif cflag.startswith("--define-macro="):
            define = cflag[len("--define-macro="):]
            _define_macro(defines, define)
        elif cflag == "--define-macro":
            expect_define_macro = True

    return defines.values()

def extract_cpp_standard_from_compiler_flags(compiler_flags):
    """
    Concrete examples for possible values:
    - https://gcc.gnu.org/onlinedocs/gcc/C-Dialect-Options.html#index-std-1
    - https://learn.microsoft.com/en-us/cpp/build/reference/std-specify-language-standard-version?view=msvc-170

    We map C++03 to C++98.
    boost.wave has no dedicated handling for C++03 and from preprocessor perspective and regarding the __cplusplus value both are identical.

    Args:
        compiler_flags: A list of compiler flags to extract the C++ standard from.
    Returns:
        The extracted C++ standard as a string, "latest" or None
    """
    cpp_standard = None

    expect_value = False
    for cflag in compiler_flags:
        if expect_value:
            cpp_standard = cflag
            expect_value = False
            continue

        if cflag.startswith(("-std=", "--std=")):
            cpp_standard = cflag.split("=", 1)[1]
        elif cflag == "--std":
            expect_value = True
        elif cflag.startswith("/std:"):
            cpp_standard = cflag.split(":", 1)[1]

    if cpp_standard != None:
        if "++" in cpp_standard:
            cpp_standard = cpp_standard.split("++", 1)[1]
        if "preview" in cpp_standard:
            cpp_standard = cpp_standard.replace("preview", "")

        if cpp_standard == "latest":
            return _SUPPORTED_CPP_STANDARDS[-1]

        if cpp_standard == "03":
            # boost.wave has no dedicated C++03 mode.
            # We use instead C++98 since it is the same on preprocessor level and C++03 has the same '__cplusplus' value like C++98.
            return "98"

        if cpp_standard.isdigit():
            return cpp_standard

        return _CPP_AMENDMENTS_VERSIONS_MAP.get(cpp_standard, None)

    return None

def extract_cpp_standard_from_defines(defines):
    cpp_standard = None
    for define in defines:
        if define.startswith("__cplusplus="):
            standard_value = define.split("=")[1]
            standard_value = standard_value.replace("L", "")
            cpp_standard_candidate = _CPLUSPLUS_VERSIONS_MAP.get(standard_value, None)
            if cpp_standard_candidate == None:
                # buildifier: disable=print
                print("WARNING: Found '__cplusplus' value '{}' in define '{}' which does not match the expected values: {}".format(standard_value, define, _CPLUSPLUS_VERSIONS_MAP.keys()))
            cpp_standard = cpp_standard_candidate
    return cpp_standard

def _extract_cpp_standard(compiler_command_line_flags, defines):
    """
    A C++ standard set via macro '__cplusplus' has priority over compiler flags (e.g. --std=c++20).
    This decision is based on how gcc and clang behave during compilation of code.
    """
    cpp_standard_defines = extract_cpp_standard_from_defines(defines)
    if cpp_standard_defines != None:
        cpp_standard = cpp_standard_defines
    else:
        cpp_standard_flags = extract_cpp_standard_from_compiler_flags(compiler_command_line_flags)
        if cpp_standard_flags != None:
            cpp_standard = cpp_standard_flags
        else:
            fail("Failed to determine C++ standard from compiler flags and defines.")
    if cpp_standard not in _SUPPORTED_CPP_STANDARDS:
        fail("Unsupported C++ standard: {}. Supported standards are: {}.".format(cpp_standard, _SUPPORTED_CPP_STANDARDS))

    return cpp_standard

def _parse_compiler_command(ctx, target_compilation_context, cc_toolchain, feature_configuration):
    """
    We extract the relevant defines from the compiler command line flags. We utilize the compiler flags since the
    toolchain can set defines which are not available through CcInfo or the cpp fragments. Furthermore, defines
    potentially overwrite or deactivate each other depending on the order in which they appear in the compiler
    command. Thus, this is the only way to make sure DWYU analyzes what would actually happen during compilation.

    References for the compiler command line flags:
    - https://clang.llvm.org/docs/ClangCommandLineReference.html
    - https://gcc.gnu.org/onlinedocs/gcc/Option-Index.html#Option-Index
    - https://learn.microsoft.com/en-us/cpp/build/reference/compiler-options?view=msvc-170

    Returns:
        A list of preprocessor defines extracted from the compiler command line flags
        The C++ standard used for the compilation
    """
    defines = []
    if hasattr(ctx.rule.attr, "implementation_deps"):
        # Because of bug https://github.com/bazelbuild/bazel/issues/19663 the compilation context is not actually
        # containing the information to compile a target when it is using implementation_deps. Thus, we have to
        # aggregate this information ourselves.
        for impl_dep in ctx.rule.attr.implementation_deps:
            impl_dep_cc = impl_dep[CcInfo].compilation_context
            if impl_dep_cc.defines:
                defines.append(impl_dep_cc.defines)

    # Add the target defines last in case the order is important for undefining already defined macros
    defines.append(target_compilation_context.defines)

    compile_variables = cc_common.create_compile_variables(
        feature_configuration = feature_configuration,
        cc_toolchain = cc_toolchain,
        user_compile_flags = ctx.rule.attr.copts + ctx.fragments.cpp.cxxopts + ctx.fragments.cpp.copts,
        preprocessor_defines = depset(transitive = defines + [target_compilation_context.local_defines]),
    )

    # We cannot directly work with 'compile_variables' in Starlark, thus we translate them into string representation
    compiler_command_line_flags = cc_common.get_memory_inefficient_command_line(
        feature_configuration = feature_configuration,
        action_name = CPP_COMPILE_ACTION_NAME,
        variables = compile_variables,
    )

    defines = extract_defines_from_compiler_flags(compiler_command_line_flags)
    cpp_standard = _extract_cpp_standard(compiler_command_line_flags, defines)

    return defines, cpp_standard

def _exchange_cc_info(deps, mapping):
    transformed = []
    mapping_info = mapping[0][DwyuCcInfoMappingInfo].mapping
    for dep in deps:
        if dep.label in mapping_info:
            transformed.append(struct(label = dep.label, cc_info = mapping_info[dep.label]))
        else:
            transformed.append(struct(label = dep.label, cc_info = dep[CcInfo]))
    return transformed

def _preprocess_deps(ctx):
    """
    Normally this function does nothing and simply stores dependencies and their CcInfo providers in a specific format.
    If the user chooses to use the target mapping feature, we exchange here the CcInfo provider for some targets with a
    different one.
    """
    target_impl_deps = []
    if ctx.attr._target_mapping:
        target_deps = _exchange_cc_info(deps = ctx.rule.attr.deps, mapping = ctx.attr._target_mapping)
        if hasattr(ctx.rule.attr, "implementation_deps"):
            target_impl_deps = _exchange_cc_info(deps = ctx.rule.attr.implementation_deps, mapping = ctx.attr._target_mapping)
    else:
        target_deps = [struct(label = dep.label, cc_info = dep[CcInfo]) for dep in ctx.rule.attr.deps if CcInfo in dep]
        if hasattr(ctx.rule.attr, "implementation_deps"):
            target_impl_deps = [struct(label = dep.label, cc_info = dep[CcInfo]) for dep in ctx.rule.attr.implementation_deps]

    return target_deps, target_impl_deps

def _do_ensure_private_deps(ctx, config):
    """
    The implementation_deps feature is only meaningful and available for cc_library, where in contrast to cc_binary
    and cc_test a separation between public and private files exists.
    """
    return ctx.rule.kind == "cc_library" and config.optimize_impl_deps

def _dywu_results_from_deps(deps, output_group):
    """
    We cannot rely on DWYU being executed on the dependencies as analysis of the dependency might have been skipped.
    """
    return [getattr(dep[OutputGroupInfo], output_group) for dep in deps if hasattr(dep[OutputGroupInfo], output_group)]

def _gather_transitive_results(ctx, output_group):
    """
    In recursive operation mode we have to propagate the DWYU results of all transitive dependencies to ensure
    the DWYU actions run for all targets. Not doing this will cause DWYU not being executed at all as without returning
    the result files Bazel prunes the DWYU actions.
    """
    results = []
    if ctx.attr._recursive:
        results.extend(_dywu_results_from_deps(ctx.rule.attr.deps, output_group))
        if hasattr(ctx.rule.attr, "implementation_deps"):
            results.extend(_dywu_results_from_deps(ctx.rule.attr.implementation_deps, output_group))
    return results

def _aspect_return_value(ctx, report = None, check = None):
    direct_report = [report] if report else []
    direct_check = [check] if check else []
    transitive_reports = depset(transitive = _gather_transitive_results(ctx, "dwyu_report"))
    transitive_checks = depset(transitive = _gather_transitive_results(ctx, "dwyu_check"))
    return [
        DwyuReportInfo(report = report),
        OutputGroupInfo(
            dwyu = depset(direct = direct_report + direct_check, transitive = [transitive_reports, transitive_checks]),
            dwyu_report = depset(direct = direct_report, transitive = [transitive_reports]),
            dwyu_check = depset(direct = direct_check, transitive = [transitive_checks]),
        ),
    ]

def _return_on_skip(ctx):
    """
    In recursive mode we have to decide if skipping a target also stops the recursive analysis of its dependencies.
    """
    if ctx.attr._recursion_stops_on_skip:
        return [DwyuReportInfo(report = None)]
    return _aspect_return_value(ctx)

def _extract_includes_from_files(ctx, config, target, files, defines, cpp_standard, cc_toolchain, attr_prefix):
    """
    For each given file perform a preprocessing step to find all relevant include statements
    """
    if not files:
        return []

    # Work around the bug described in https://github.com/bazelbuild/bazel/issues/19663
    # Implementation_deps are not added to CcInfo.compilation_context
    if hasattr(ctx.rule.attr, "implementation_deps"):
        impl_deps_hdrs = depset(direct = [], transitive = [impl_dep[CcInfo].compilation_context.headers for impl_dep in ctx.rule.attr.implementation_deps])
    else:
        impl_deps_hdrs = depset(direct = [], transitive = [])

    # Based on https://bazel.build/rules/lib/builtins/CompilationContext.html the logic is:
    # - includes -> Search paths for resolving include statements using angle brackets or quotes
    # - quote_includes -> Search paths for resolving include statements using quotes
    # - system_includes -> Search paths for resolving include statements using angle brackets
    # - external_includes -> Special list controlled by a CC toolchain feature.
    #                        Search paths for resolving include statements using angle brackets for external dependencies
    #
    # We are ignoring 'framework_includes'. Our preprocessor does not support this.
    # Furthermore, this is mostly used for the system and toolchain headers as well as external dependencies.
    # We want to ignore system and toolchain headers either way.
    includes, quote_includes, external_includes, system_includes = _get_includes(ctx, target[CcInfo].compilation_context)
    include_paths = depset(transitive = quote_includes + includes)
    system_include_paths = depset(transitive = system_includes + external_includes + includes)

    preprocessor_results = []
    for file in files:
        pp_output = ctx.actions.declare_file("{}.dwyu_psf_{}_{}.json".format(target.label.name, attr_prefix, _hash(file.short_path)))

        # The source files could be a TreeArtifact! Thus, process each file as list, although we want to process the individual source files in parallel by default.
        args = make_param_file_args(ctx)
        args.add_all("--files", [file])
        args.add("--mode", config.preprocessing_mode)
        if ctx.attr._preprocessing_fallback:
            args.add("--fallback_to_fast_mode")
        args.add_all("--include_paths", include_paths)
        args.add_all("--system_include_paths", system_include_paths)
        args.add_all("--defines", defines)
        args.add("--cpp_standard", cpp_standard)
        args.add("--output", pp_output)
        if _is_verbose(ctx):
            args.add("--verbose")

        inputs = depset(direct = files, transitive = [target[CcInfo].compilation_context.headers, impl_deps_hdrs, cc_toolchain.all_files])
        ctx.actions.run(
            executable = ctx.executable._tool_preprocessing,
            inputs = inputs,
            outputs = [pp_output],
            mnemonic = "DwyuProcessSourceFile",
            arguments = [args],
        )

        preprocessor_results.append(pp_output)

    return preprocessor_results

def dwyu_cc_aspect_impl(target, ctx):
    """
    Implementation for the "Depend on What You Use" (DWYU) aspect.

    Args:
        target: Target under inspection. Aspect will only do work for specific cc_* rules
        ctx: Context

    Returns:
        OutputGroup containing the generated report file
    """

    #
    # Check whether DWYU should run on this target
    #

    # We might extend the list of supported rules eventually, but right now we only support and test the core cc_* rules.
    if not ctx.rule.kind in ["cc_binary", "cc_library", "cc_test"]:
        return _return_on_skip(ctx)

    # Skip targets which the user explicitly excluded from the analysis.
    # In contrast to the other skipping mechanisms we still propagate the reports of the dependencies.
    # Excluding a single target from the analysis shall not stop the recursive analysis below it.
    if _is_skipped_target(ctx, target):
        return _return_on_skip(ctx)

    # If configured, skip external targets
    if ctx.attr._skip_external_targets and _is_external(ctx):
        return _return_on_skip(ctx)

    # Skip targets which explicitly opt-out
    if any([tag in ctx.attr._skip_tags for tag in ctx.rule.attr.tags]):
        return _return_on_skip(ctx)

    cc_toolchain = find_cc_toolchain(ctx)
    feature_configuration = cc_common.configure_features(
        ctx = ctx,
        cc_toolchain = cc_toolchain,
        requested_features = ctx.features,
        unsupported_features = ctx.disabled_features,
    )

    for feature in ctx.attr._skip_features:
        if feature.startswith("-"):
            if feature[1:] in ctx.disabled_features:
                return _return_on_skip(ctx)
        elif feature in ctx.features:
            return _return_on_skip(ctx)

    for feature in ctx.attr._skip_toolchain_features:
        if feature.startswith("-"):
            if not cc_common.is_enabled(feature_configuration = feature_configuration, feature_name = feature[1:]):
                return _return_on_skip(ctx)
        elif cc_common.is_enabled(feature_configuration = feature_configuration, feature_name = feature):
            return _return_on_skip(ctx)

    public_files, private_files = _get_target_sources(ctx.rule)

    # We skip targets which have no source files. cc_* targets can also be of value if they only specify the 'deps'
    # attribute without own sources. But those targets are not of interest for DWYU.
    if not public_files and not private_files:
        return _return_on_skip(ctx)

    #
    # Execute DWYU analysis for the target under inspection
    #

    config = _make_dwyu_config(ctx)

    if config.preprocessing_mode == "fast":
        defines = []
        cpp_standard = ""
    else:
        defines, cpp_standard = _parse_compiler_command(ctx, target[CcInfo].compilation_context, cc_toolchain, feature_configuration)

    processed_target = _process_target(
        ctx,
        target = struct(label = target.label, cc_info = target[CcInfo]),
        config = config,
        output_path = "{}_processed_target_under_inspection.json".format(target.label.name),
        is_target_under_inspection = True,
    )

    target_deps, target_impl_deps = _preprocess_deps(ctx)

    external_headers = []
    if config.ignore_external_dependencies:
        headers = depset(transitive = [target[CcInfo].compilation_context.headers] + [
            dep[CcInfo].compilation_context.headers
            for dep in getattr(ctx.rule.attr, "implementation_deps", [])
        ])
        external_headers = [header for header in headers.to_list() if is_external_header(header)]
        config.ignored_unused_deps.extend([
            str(dep.label)
            for dep in target_deps + target_impl_deps
            if dep.label.repo_name != ""
        ])

    # This is not an ideal implementation since we repeat the work when multiple targets under inspection share common dependencies.
    # However, executing this computation just once (e.g. via another aspect) is not straightforward.
    # Such a delegation would have to consider among other things our target remapping feature, that it can be configured whether private headers are considered and has to be robust against transitions.
    # Since expanding the header files into a json list is quite fast, we accept this suboptimal implementation in favor of an overall more robust solution.
    processed_deps = _process_dependencies(ctx, target = target, config = config, deps = target_deps)
    processed_impl_deps = _process_dependencies(ctx, target = target, config = config, deps = target_impl_deps)

    report_file = ctx.actions.declare_file("{}_dwyu_report.json".format(target.label.name))

    preprocessed_public_files = _extract_includes_from_files(
        ctx = ctx,
        config = config,
        target = target,
        files = public_files,
        defines = defines,
        cpp_standard = cpp_standard,
        cc_toolchain = cc_toolchain,
        attr_prefix = "pub",
    )
    preprocessed_private_files = _extract_includes_from_files(
        ctx = ctx,
        config = config,
        target = target,
        files = private_files,
        defines = defines,
        cpp_standard = cpp_standard,
        cc_toolchain = cc_toolchain,
        attr_prefix = "priv",
    )

    args = make_param_file_args(ctx)
    args.add("--output", report_file)
    args.add("--target_under_inspection", str(target.label))
    args.add_all("--preprocessed_public_files", preprocessed_public_files, omit_if_empty = False)
    args.add_all("--preprocessed_private_files", preprocessed_private_files, omit_if_empty = False)
    args.add("--target_under_inspection_info", processed_target)
    args.add_all("--deps", processed_deps, omit_if_empty = False)
    args.add_all("--implementation_deps", processed_impl_deps, omit_if_empty = False)
    if ctx.attr._ignored_includes:
        args.add("--ignored_includes_config", ctx.files._ignored_includes[0])
    args.add_all("--extra_ignored_includes", config.extra_ignored_includes, omit_if_empty = True)
    args.add_all("--ignored_unused_deps", config.ignored_unused_deps, omit_if_empty = True)
    args.add_all("--ignored_missing_dependency_headers", external_headers, expand_directories = True, omit_if_empty = True)
    if _do_ensure_private_deps(ctx, config):
        args.add("--optimize_implementation_deps")
    if config.report_missing_direct_deps:
        args.add("--report_missing_direct_deps")
    if config.report_unused_deps:
        args.add("--report_unused_deps")
    if _is_verbose(ctx):
        args.add("--verbose")

    analysis_inputs = depset(
        direct = [processed_target] + public_files + private_files + processed_deps + processed_impl_deps + ctx.files._ignored_includes + preprocessed_public_files + preprocessed_private_files + external_headers,
        transitive = [target[CcInfo].compilation_context.headers],
    )
    ctx.actions.run(
        executable = ctx.executable._tool_analyze_includes,
        inputs = analysis_inputs,
        outputs = [report_file],
        mnemonic = "DwyuAnalyzeTarget",
        progress_message = "Analyze dependencies of {}".format(target.label),
        arguments = [args],
    )

    check_file = ctx.actions.declare_file("{}_dwyu_check_marker".format(target.label.name))
    check_args = make_param_file_args(ctx)
    check_args.add("--report", report_file)
    check_args.add("--output", check_file)
    ctx.actions.run(
        executable = ctx.executable._tool_analysis_check,
        inputs = [report_file],
        outputs = [check_file],
        mnemonic = "DwyuAnalysisCheck",
        progress_message = "Check DWYU analysis result of {}".format(target.label),
        arguments = [check_args],
    )

    return _aspect_return_value(ctx, report = report_file, check = check_file)
