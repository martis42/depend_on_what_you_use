from test.apply_fixes_new.test_case import TestCaseBase
from test.support.result import Result, Success


class TestCase(TestCaseBase):
    @property
    def test_target(self) -> str:
        return "//tests/workspace:consumer"

    def execute_test_logic(self) -> Result:
        self._plan_fixes("//tests/workspace:aspect.bzl%optimized_aspect")
        self._apply_fixes("--fix-all")

        actual_deps = self._get_target_deps(self.test_target)
        actual_implementation_deps = self._get_target_impl_deps(self.test_target)
        expected_deps = {
            "//tests/workspace:bridge",
            "//tests/workspace:bridge_custom_rules",
            "//tests/workspace:missing_dep",
            "//tests/workspace:missing_custom_dep",
            "@external_dep//sub/dir:external_dep",
        }
        expected_implementation_deps = {"//tests/workspace:private_dep", "//tests/workspace/other:private_dep"}
        if actual_deps != expected_deps or actual_implementation_deps != expected_implementation_deps:
            return self._make_unexpected_deps_error(
                expected_deps=expected_deps,
                expected_implementation_deps=expected_implementation_deps,
                actual_deps=actual_deps,
                actual_implementation_deps=actual_implementation_deps,
            )
        return Success()
