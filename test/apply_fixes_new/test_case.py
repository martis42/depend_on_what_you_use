import logging
import shlex
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path
from tempfile import TemporaryDirectory

from test.support.result import Error, Result

log = logging.getLogger()

PLAN_FIXES_ASPECT = "@depend_on_what_you_use//dwyu/cc/plan_fixes:aspect.bzl%dwyu_cc_plan_fixes"
APPLY_FIXES_TOOL = "@depend_on_what_you_use//dwyu/apply_fixes:apply_fixes_new"


class TestCaseBase(ABC):
    def __init__(self, name: str, test_dir: Path, bazel_binary: Path) -> None:
        self.name = name
        self.test_dir = test_dir
        self._bazel_bin = str(bazel_binary)

    @property
    @abstractmethod
    def test_target(self) -> str:
        """
        Bazel target from workspace under test used in test case implementation
        """

    @abstractmethod
    def execute_test_logic(self) -> Result:
        """
        Overwrite this to implement a concrete test case
        """

    def execute_test(self) -> Result:
        build_files = {path: path.read_bytes() for path in self.test_dir.rglob("BUILD*") if path.is_file()}
        try:
            with TemporaryDirectory() as tmp_dir:
                self._bep_file = Path(tmp_dir) / "bep.json"

                # Ensure we analyse a buildable target
                self._run_cmd([self._bazel_bin, "build", "--", self.test_target])

                # Run test logic
                return self.execute_test_logic()
        finally:
            for path, content in build_files.items():
                path.write_bytes(content)

    def _plan_fixes(self, dwyu_aspect: str) -> None:
        """Run DWYU and dwyu_cc_plan_fixes, recording the generated plans in a BEP."""
        self._run_cmd(
            [
                self._bazel_bin,
                "build",
                "--keep_going",
                f"--aspects={dwyu_aspect},{PLAN_FIXES_ASPECT}",
                "--output_groups=dwyu_fixes",
                f"--build_event_json_file={self._bep_file}",
                "--",
                self.test_target,
            ]
        )

    def _apply_fixes(self, *options: str) -> subprocess.CompletedProcess:
        return self._run_cmd(
            [
                self._bazel_bin,
                "run",
                APPLY_FIXES_TOOL,
                "--",
                "--bep",
                str(self._bep_file),
                *options,
                *(["--verbose"] if log.isEnabledFor(logging.DEBUG) else []),
            ]
        )

    def _get_target_deps(self, target: str) -> set[str]:
        deps = self._query_attribute(target, "deps")
        # cc_binary and cc_test rules automatically depend on this, but it is irrelevant for our analysis
        return deps - {"@rules_cc//:link_extra_lib"}

    def _get_target_impl_deps(self, target: str) -> set[str]:
        return self._query_attribute(target, "implementation_deps")

    def _query_attribute(self, target: str, attribute: str) -> set[str]:
        """
        Returns a set to ensure ordering is no issue
        """
        process = self._run_cmd([self._bazel_bin, "query", f"labels({attribute}, {target})"])
        return {dep for dep in process.stdout.split("\n") if dep}

    @staticmethod
    def _run_cmd(cmd: list[str]) -> subprocess.CompletedProcess:
        log.debug(f"Executing command: {shlex.join(cmd)}")
        process = subprocess.run(cmd, capture_output=True, text=True, check=True)
        log.debug(f"===== stdout =====\n{process.stdout}\n----- stderr -----\n{process.stderr}\n==================")
        return process

    @staticmethod
    def _make_unexpected_deps_error(
        expected_deps: set[str] | None = None,
        expected_implementation_deps: set[str] | None = None,
        actual_deps: set[str] | None = None,
        actual_implementation_deps: set[str] | None = None,
    ) -> Error:
        message = "Unexpected dependencies.\n"
        if expected_deps:
            message += f"Expected deps: {expected_deps}\n"
            message += f"Actual deps: {actual_deps}\n"
        if expected_implementation_deps:
            message += f"Expected implementation_deps: {expected_implementation_deps}\n"
            message += f"Actual implementation_deps: {actual_implementation_deps}\n"
        return Error(message)
