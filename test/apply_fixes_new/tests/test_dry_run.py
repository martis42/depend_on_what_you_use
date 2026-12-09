from test.apply_fixes_new.test_case import TestCaseBase
from test.support.result import Error, Result, Success


class TestCase(TestCaseBase):
    @property
    def test_target(self) -> str:
        return "//tests/workspace:consumer"

    def execute_test_logic(self) -> Result:
        build_file = self.test_dir / "BUILD"
        before = build_file.read_bytes()
        self._plan_fixes("//tests/workspace:aspect.bzl%optimized_aspect")
        self._apply_fixes("--fix-all", "--dry-run")
        if build_file.read_bytes() != before:
            return Error("Dry-run changed the fixture BUILD file")
        return Success()
