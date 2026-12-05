from test.apply_fixes_new.test_case import TestCaseBase
from test.support.result import Error, Result, Success


class TestCase(TestCaseBase):
    @property
    def test_target(self) -> str:
        """
        Modifying a target buildozer cannot discover triggers exit code 2.
        """
        return "//tests/workspace:macro_target_generated"

    def execute_test_logic(self) -> Result:
        self._plan_fixes("//tests/workspace:aspect.bzl%aspect")
        result = self._apply_fixes("--fix-all")
        output = result.stdout + result.stderr
        if "exit code 2" not in output:
            return Error(f"Expected buildozer exit code 2 in output, got:\n{output}")
        return Success()
