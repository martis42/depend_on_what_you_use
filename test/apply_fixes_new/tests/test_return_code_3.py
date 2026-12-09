from test.apply_fixes_new.test_case import TestCaseBase
from test.support.result import Error, Result, Success


class TestCase(TestCaseBase):
    @property
    def test_target(self) -> str:
        """
        Removing a dependency that is not present triggers buildozer exit code 3.
        """
        return "//tests/workspace:return_code_3_consumer"

    def execute_test_logic(self) -> Result:
        self._plan_fixes("//tests/workspace:aspect.bzl%aspect")
        result = self._apply_fixes("--fix-all")
        output = result.stdout + result.stderr
        if "exit code 3" not in output:
            return Error(f"Expected buildozer exit code 3 in output, got:\n{output}")
        return Success()
