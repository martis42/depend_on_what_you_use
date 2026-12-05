load("@bazel_skylib//lib:unittest.bzl", "asserts", "unittest")
load("//dwyu/cc/plan_fixes:aspect.bzl", "dependency_is_visible", "select_header_providers")

def _visibility_test_impl(ctx):
    env = unittest.begin(ctx)

    # Public visibility
    asserts.true(env, dependency_is_visible(["//visibility:public"], Label("@@//lib:dep"), Label("@@//app:consumer")))
    asserts.true(env, dependency_is_visible(["@@//visibility:public"], Label("@@//lib:dep"), Label("@@other//app:consumer")))

    # Private visibility
    asserts.false(env, dependency_is_visible(["@@//visibility:private"], Label("@@//lib:dep"), Label("@@//app:consumer")))
    asserts.false(env, dependency_is_visible(["@@//visibility:private"], Label("@@//lib:dep"), Label("@@other//lib:consumer")))

    # __pkg__ visibility
    asserts.true(env, dependency_is_visible(["@@//:__pkg__"], Label("@@//lib:dep"), Label("@@//:consumer")))
    asserts.true(env, dependency_is_visible(["@@//app:__pkg__"], Label("@@//lib:dep"), Label("@@//app:consumer")))
    asserts.false(env, dependency_is_visible(["@@//:__pkg__"], Label("@@//lib:dep"), Label("@@//child:consumer")))
    asserts.false(env, dependency_is_visible(["@@//app:__pkg__"], Label("@@//lib:dep"), Label("@@//app/child:consumer")))
    asserts.false(env, dependency_is_visible(["@@//app:__pkg__"], Label("@@//lib:dep"), Label("@@other//app:consumer")))
    asserts.true(env, dependency_is_visible(["@@other//app:__pkg__"], Label("@@//lib:dep"), Label("@@other//app:consumer")))

    # __subpackages__ visibility
    asserts.true(env, dependency_is_visible(["@@//:__subpackages__"], Label("@@//lib:dep"), Label("@@//:consumer")))
    asserts.true(env, dependency_is_visible(["@@//:__subpackages__"], Label("@@//lib:dep"), Label("@@//app:consumer")))
    asserts.true(env, dependency_is_visible(["@@//app:__subpackages__"], Label("@@//lib:dep"), Label("@@//app:consumer")))
    asserts.true(env, dependency_is_visible(["@@//app:__subpackages__"], Label("@@//lib:dep"), Label("@@//app/child:consumer")))
    asserts.false(env, dependency_is_visible(["@@//app:__subpackages__"], Label("@@//lib:dep"), Label("@@//application:consumer")))
    asserts.false(env, dependency_is_visible(["@@//app:__subpackages__"], Label("@@//lib:dep"), Label("@@other//app:consumer")))
    asserts.false(env, dependency_is_visible(["@@//:__subpackages__"], Label("@@//lib:dep"), Label("@@other//app:consumer")))
    asserts.true(env, dependency_is_visible(["@@other//:__subpackages__"], Label("@@//lib:dep"), Label("@@other//app:consumer")))

    # Empty visibility and package groups are treated as private.
    asserts.false(env, dependency_is_visible([], Label("@@//lib:dep"), Label("@@//app:consumer")))
    asserts.false(env, dependency_is_visible([], Label("@@//lib:dep"), Label("@@other//lib:consumer")))
    asserts.false(env, dependency_is_visible(["@@//foo:friends"], Label("@@//lib:dep"), Label("@@//app:consumer")))
    asserts.false(env, dependency_is_visible(["@@//foo:friends"], Label("@@//lib:dep"), Label("@@other//lib:consumer")))

    # List of visibilities
    asserts.false(env, dependency_is_visible(["@@//foo:__pkg__", "@@//bar:__subpackages__"], Label("@@//lib:dep"), Label("@@//app:consumer")))
    asserts.true(env, dependency_is_visible(["@@//foo:__pkg__", "@@//app:__subpackages__"], Label("@@//lib:dep"), Label("@@//app/child:consumer")))
    asserts.false(env, dependency_is_visible(["@@//foo:__pkg__", "@@//bar:friends"], Label("@@//lib:dep"), Label("@@//app:consumer")))
    asserts.true(env, dependency_is_visible(["@@//bar:friends", "@@//app:__pkg__"], Label("@@//lib:dep"), Label("@@//app:consumer")))
    asserts.true(env, dependency_is_visible(["@@//app:__pkg__", "@@//bar:friends"], Label("@@//lib:dep"), Label("@@//app:consumer")))

    # Bazel exposes an unmapped "@unavailable_visibility_repo//app:__pkg__" entry as "@@[unknown repo 'unavailable_visibility_repo' requested from @@]//app:__pkg__", a synthetic label string that Label() cannot parse.
    unknown_repo = "@@[unknown repo 'unavailable_visibility_repo' requested from @@]//app"
    asserts.false(env, dependency_is_visible(visibility = [unknown_repo + ":__pkg__"], dependency = Label("@@//lib:dep"), target = Label("@@//app:consumer")))
    asserts.false(env, dependency_is_visible(visibility = [unknown_repo + ":__subpackages__"], dependency = Label("@@//lib:dep"), target = Label("@@//app/child:consumer")))
    asserts.true(env, dependency_is_visible(visibility = [unknown_repo + ":__subpackages__", "@@//app:__pkg__"], dependency = Label("@@//lib:dep"), target = Label("@@//app:consumer")))

    # Same package visibility
    asserts.true(env, dependency_is_visible([], Label("@@//lib:dep"), Label("@@//lib:consumer")))
    asserts.true(env, dependency_is_visible(["@@//visibility:private"], Label("@@//lib:dep"), Label("@@//lib:consumer")))
    asserts.true(env, dependency_is_visible(["@@//app:__pkg__"], Label("@@//lib:dep"), Label("@@//lib:consumer")))
    asserts.true(env, dependency_is_visible(["@@//other:__subpackages__"], Label("@@//lib:dep"), Label("@@//lib:consumer")))
    asserts.true(env, dependency_is_visible(["@@//foo:friends"], Label("@@//lib:dep"), Label("@@//lib:consumer")))

    return unittest.end(env)

visibility_test = unittest.make(_visibility_test_impl)

def _select_headers_test_impl(ctx):
    env = unittest.begin(ctx)
    headers = [
        json.encode(["a.h", "@@//lib:private", ["@@//visibility:private"]]),
        json.encode(["a.h", "@@//lib:public", ["@@//visibility:public"]]),
        json.encode(["a.h", "@@//lib:another", []]),
        json.encode(["b.h", "@@//lib:private", ["@@//visibility:private"]]),
        json.encode(["b.h", "@@//lib:another", []]),
    ]
    asserts.equals(env, [
        json.encode(["a.h", "@@//lib:public", ["@@//lib:another", "@@//lib:private"]]),
        json.encode(["b.h", "", ["@@//lib:another", "@@//lib:private"]]),
    ], select_header_providers(headers, Label("@@//app:consumer")))
    asserts.equals(env, [
        json.encode(["a.h", "@@//lib:private", []]),
        json.encode(["b.h", "@@//lib:private", []]),
    ], select_header_providers(headers, Label("@@//lib:consumer")))
    return unittest.end(env)

select_headers_test = unittest.make(_select_headers_test_impl)

def visibility_test_suite(name):
    unittest.suite(
        name,
        visibility_test,
        select_headers_test,
    )
