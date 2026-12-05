load("@bazel_skylib//lib:unittest.bzl", "asserts", "unittest")
load("//dwyu/private:utils.bzl", "deps_from_all_attrs", "is_external", "label_to_name", "make_private_kwargs", "string_to_bool", "unique_list")

def _deps_from_all_attrs_test_impl(ctx):
    env = unittest.begin(ctx)
    attrs = struct(
        single = ctx.attr.single,
        multiple = [ctx.attr.multiple, "not a target", Label("//:BUILD"), None],
        implementation_deps = [ctx.attr.implementation_dep],
        keyed = {ctx.attr.keyed: "ignored", "also ignored": ctx.attr.keyed},
        strings = ["ignored"],
        unset = None,
    )
    expected = sorted([str(ctx.attr.single.label), str(ctx.attr.multiple.label)])

    without_impl = deps_from_all_attrs(attrs, skip_impl_deps = True)
    asserts.equals(env, expected, sorted([str(dep.label) for dep in without_impl]))

    with_impl = deps_from_all_attrs(attrs, skip_impl_deps = False)
    asserts.equals(
        env,
        sorted(expected + [str(ctx.attr.implementation_dep.label)]),
        sorted([str(dep.label) for dep in with_impl]),
    )
    asserts.equals(env, [], deps_from_all_attrs(struct(), skip_impl_deps = True))
    return unittest.end(env)

deps_from_all_attrs_test = unittest.make(
    _deps_from_all_attrs_test_impl,
    attrs = {
        "implementation_dep": attr.label(default = Label("//dwyu/private/test:implementation_dep")),
        "keyed": attr.label(default = Label("//dwyu/private/test:keyed_dep")),
        "multiple": attr.label(default = Label("//dwyu/private/test:multiple_dep")),
        "single": attr.label(default = Label("//dwyu/private/test:single_dep")),
    },
)

def _is_external_test_impl(ctx):
    env = unittest.begin(ctx)
    asserts.false(env, is_external(Label("@@//:root")))
    asserts.false(env, is_external(Label("@@//external:target")))
    asserts.true(env, is_external(Label("@bazel_skylib//lib:unittest.bzl")))
    return unittest.end(env)

is_external_test = unittest.make(_is_external_test_impl)

def _label_to_name_test_impl(ctx):
    env = unittest.begin(ctx)

    # No changes
    asserts.equals(env, "some_unchanged_string", label_to_name("some_unchanged_string"))

    # Replace characters which are not valid for file names
    asserts.equals(env, "foo_some_path_to_a_target", label_to_name("@foo//some/path/to/a:target"))

    return unittest.end(env)

label_to_name_test = unittest.make(_label_to_name_test_impl)

def _unique_list_test_impl(ctx):
    env = unittest.begin(ctx)

    # Disjoint lists are simply combined
    asserts.equals(env, [1, 2, 3, 4], unique_list([1, 2], [3, 4]))

    # Duplicates within the combined result are removed, first occurrence is kept
    asserts.equals(env, [1, 2, 3], unique_list([1, 2], [2, 3]))
    asserts.equals(env, [3, 1, 2], unique_list([3, 1, 3], [2, 1, 2]))

    # Duplicates spanning both lists are removed
    asserts.equals(env, [1, 2, 3], unique_list([1, 2, 3], [1, 2, 3]))

    # Empty inputs
    asserts.equals(env, [], unique_list([], []))
    asserts.equals(env, [1, 2], unique_list([1, 2], []))
    asserts.equals(env, [1, 2], unique_list([], [1, 2]))

    return unittest.end(env)

unique_list_test = unittest.make(_unique_list_test_impl)

def _string_to_bool_test_impl(ctx):
    env = unittest.begin(ctx)

    # Truthy values
    asserts.equals(env, True, string_to_bool("true"))
    asserts.equals(env, True, string_to_bool("1"))
    asserts.equals(env, True, string_to_bool("yes"))

    # Falsy values
    asserts.equals(env, False, string_to_bool("false"))
    asserts.equals(env, False, string_to_bool("0"))
    asserts.equals(env, False, string_to_bool("no"))

    # Case-insensitive
    asserts.equals(env, True, string_to_bool("True"))
    asserts.equals(env, True, string_to_bool("TRUE"))
    asserts.equals(env, False, string_to_bool("False"))
    asserts.equals(env, False, string_to_bool("FALSE"))

    return unittest.end(env)

string_to_bool_test = unittest.make(_string_to_bool_test_impl)

def _make_private_kwargs_test_impl(ctx):
    env = unittest.begin(ctx)

    # Neither visibility nor tags exist
    asserts.equals(env, {"tags": ["manual"], "visibility": ["//visibility:private"]}, make_private_kwargs({}))

    # Unrelated attributes are preserved
    asserts.equals(env, {"name": "foo", "tags": ["manual"], "visibility": ["//visibility:private"]}, make_private_kwargs({"name": "foo"}))

    # Existing visibility is overwritten
    asserts.equals(env, {"tags": ["manual"], "visibility": ["//visibility:private"]}, make_private_kwargs({"visibility": ["//visibility:public"]}))

    # Existing tags are kept and manual is appended
    asserts.equals(env, {"tags": ["foo", "bar", "manual"], "visibility": ["//visibility:private"]}, make_private_kwargs({"tags": ["foo", "bar"]}))

    # Manual is not duplicated
    asserts.equals(env, {"tags": ["manual", "foo"], "visibility": ["//visibility:private"]}, make_private_kwargs({"tags": ["manual", "foo"]}))

    # Tags set to None or empty
    asserts.equals(env, {"tags": ["manual"], "visibility": ["//visibility:private"]}, make_private_kwargs({"tags": None}))
    asserts.equals(env, {"tags": ["manual"], "visibility": ["//visibility:private"]}, make_private_kwargs({"tags": []}))

    # Input is not modified
    original = {"tags": ["foo"], "visibility": ["//visibility:public"]}
    make_private_kwargs(original)
    asserts.equals(env, {"tags": ["foo"], "visibility": ["//visibility:public"]}, original)

    return unittest.end(env)

make_private_kwargs_test = unittest.make(_make_private_kwargs_test_impl)

def utils_test_suite(name):
    unittest.suite(
        name,
        deps_from_all_attrs_test,
        is_external_test,
        label_to_name_test,
        make_private_kwargs_test,
        string_to_bool_test,
        unique_list_test,
    )
