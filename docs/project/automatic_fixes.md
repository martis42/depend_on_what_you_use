# Applying automatic fixes

> [!WARNING]
> Please note that **the tool cannot guarantee that your build is not being broken** by the changes.
> Always make sure your project is still valid after the changes and review the performed changes.

## Recommended workflow

First, run a Bazel build with your DWYU aspect and the generic `dwyu_cc_plan_fixes` aspect.
The DWYU aspect must be listed first so it provides the reports consumed by `dwyu_cc_plan_fixes`.
Request the `dwyu_fixes` output group and write the build event protocol (BEP) to a file:

```sh
bazel build \
  --aspects=//path/to/your_dwyu_aspect.bzl%your_dwyu_aspect,@depend_on_what_you_use//dwyu/cc/plan_fixes:aspect.bzl%dwyu_cc_plan_fixes \
  --output_groups=dwyu_fixes \
  --build_event_json_file=/tmp/dwyu_fixes.bep.json \
  //your/target:pattern
```

Replace the example DWYU aspect label and Bazel target with the ones from your workspace.
Then run the applying fixes tool, passing it the BEP file and selecting which fixes to apply:

```sh
bazel run @depend_on_what_you_use//dwyu/apply_fixes:apply_fixes_new -- \
  --bep /tmp/dwyu_fixes.bep.json \
  --fix-all
```

Instead of `--fix-all`, you can select individual fix kinds with `--fix-unused-deps`, `--fix-deps-which-should-be-private`, or `--fix-missing-deps`.
The full CLI is shown with `--help`.

Unfortunately, the tool cannot promise perfect results due to various constraints:

- If alias targets are involved, this cannot be processed properly.
  Alias targets are resolved to their actual target before the DWYU aspect is running.
  Thus, the DWYU report file contains the actual targets in its report and buildozer is not able to modify the BUILD files containing the alias name.
- Buildozer is working on the plain BUILD files as a user would see them in the editor.
  Meaning without alias resolution or macro expansion.
  Consequently, buildozer cannot work on targets which are generated inside a macro or whose name is constructed.
- Adding missing direct dependencies is based on a heuristic and not guaranteed to find the correct dependency.

## Legacy tool

> [!NOTE]
> This workflow is based on the legacy tool for and workflow for applying fixes for DWYU findings.
> It is working in principal, but it has bad performance.
> We intend to remove it with DWYU 2.0.
> Prefer the new tool described above and if it does not work for you, please raise a bug report.

> [!NOTE]
> This tool is executing Bazel commands.
> If one needs to configure bazel commands with custom options in your workspace, please have a look at the `--bazel-args` and `--bazel-startup-args` options of this tool.

The general workflow is the following:

1. Execute DWYU on your workspace.
   DWYU will create report files containing information about discovered problems in the Bazel output directory.
1. Execute `bazel run @depend_on_what_you_use//dwyu/apply_fixes:apply_fixes -- <your_options>`.
   The tool discovers the report files generated in the previous step and gathers the problems for which a fix is available.
   Then, [buildozer](https://github.com/bazelbuild/buildtools/blob/master/buildozer/README.md) is utilized to adapt the BUILD files in your workspace.

We recommend:

- Execute the DWYU analysis build with `--keep_going` to generate the DWYU reports to find all issues at once.
- Pipe the terminal output from executing DWYU into a file.
  Then, provide this log file to `@depend_on_what_you_use//dwyu/apply_fixes:apply_fixes` via the `--dwyu-log-file` option.
  This is the fastest and most robust option to make the DWYU reports available to the `apply_fixes` tool.

The `apply_fixes` tool requires you to explicitly choose which kind or errors you want to be fixed.
You can see the full command line interface and more information about the script behavior and limitations by executing:<br>
`bazel run @depend_on_what_you_use//dwyu/apply_fixes:apply_fixes -- --help`

If you are not using `--dwyu-log-file`, the `apply_fixes` tool searches by itself for the DWYU reports in the output base, which can be slow for large workspaces.
