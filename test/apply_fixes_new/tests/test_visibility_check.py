from test.apply_fixes_new.test_case import TestCaseBase
from test.support.result import Error, Result, Success


class TestCase(TestCaseBase):
    @property
    def test_target(self) -> str:
        return "//tests/workspace:visibility_consumer"

    def execute_test_logic(self) -> Result:
        self._plan_fixes("//tests/workspace:aspect.bzl%optimized_aspect")
        original_deps = {"//tests/workspace:visibility_bridge"}

        # Ensure we do not change the dependencies without checking the visibility via a query
        self._apply_fixes("--fix-missing-deps")
        actual_deps = self._get_target_deps(self.test_target)
        if actual_deps != original_deps:
            return Error(f"Unexpected dependencies with visibility check skipped: {actual_deps}")

        # Run again while checking visibility with queries and now fixing the missing dependencies
        self._apply_fixes("--fix-missing-deps", "--check-visibility")
        actual_deps = self._get_target_deps(self.test_target)
        expected_deps = {"//tests/workspace/default_visibility:provider", "//tests/workspace:visibility_bridge"}
        if actual_deps != expected_deps:
            return Error(f"Unexpected dependencies with visibility check active: {actual_deps}")

        return Success()
