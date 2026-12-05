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
        build_file = self.test_dir / "BUILD"
        # Buildozer automatically replaces CRLF with LF, so we normalize it beforehand to avoid false changes.
        # Related issue: https://github.com/bazel-contrib/buildtools/issues/914
        before = build_file.read_bytes().replace(b"\r\n", b"\n")
        build_file.write_bytes(before)
        self._plan_fixes("//tests/workspace:aspect.bzl%aspect")
        result = self._apply_fixes("--fix-all")
        output = result.stdout + result.stderr
        if "exit code 3" not in output:
            return Error(f"Expected buildozer exit code 3 in output, got:\n{output}")
        if build_file.read_bytes() != before:
            return Error("Buildozer changed the BUILD file despite reporting a no-op")
        return Success()
