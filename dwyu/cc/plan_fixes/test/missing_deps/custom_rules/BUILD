load("@rules_cc//cc:cc_library.bzl", "cc_library")
load("//dwyu/cc/plan_fixes/test:plan_fixes_test.bzl", "plan_fix_test")
load(":custom_rules.bzl", "custom_cc", "non_cc")

cc_library(
    name = "leaf_private",
    hdrs = ["leaf_private.h"],
)

cc_library(
    name = "leaf_public",
    hdrs = ["leaf_public.h"],
)

cc_library(
    name = "hidden_leaf",
    hdrs = ["leaf_hidden.h"],
)

non_cc(
    name = "non_cc",
)

custom_cc(
    name = "custom_bridge",
    hdrs = ["bridge.h"],
    # For test setup purposes our custom rule makes 'implementation_deps' available to consumers in contrast to how cc_library works.
    # Still, the fixes plan won't attempt to add the hidden leaf as we explicitly skip dependency trees provided by 'implementation_deps'.
    implementation_deps = [":hidden_leaf"],
    many = [
        ":leaf_private",
        # Show targets not providing CcInfo are skipped
        ":non_cc",
        # Show files in a label_list are skipped
        "bridge.h",
    ],
    one = ":leaf_public",
)

cc_library(
    name = "custom_consumer",
    srcs = ["consumer_private.cpp"],
    hdrs = ["consumer_public.h"],
    deps = [":custom_bridge"],
)

plan_fix_test(
    name = "custom_attributes_test",
    add_deps = [":leaf_public"],
    add_implementation_deps = [":leaf_private"],
    # Show we handle custom rules providing headers like cc_* targets.
    # We see bridge.h is provided, but unused.
    remove_deps = [":custom_bridge"],
    target = ":custom_consumer",
    # We do not expect ':hidden_leaf' to be added, since we by design do not follow 'implementation_deps' attributes.
    unresolved_headers = {"dwyu/cc/plan_fixes/test/missing_deps/custom_rules/leaf_hidden.h": []},
)
