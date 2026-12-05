import logging
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path

from test.apply_fixes_new.test_case import TestCaseBase
from test.support.bazel import get_bazel_binary
from test.support.module_loader import load_module_from_file
from test.support.result import Error

log = logging.getLogger()


@dataclass
class TestDefinition:
    name: str
    script: Path
    test_dir: Path


class ApplyFixesIntegrationTestsExecutor:
    def __init__(self, requested_tests: list[str] | None) -> None:
        self.requested_tests = requested_tests or []
        self.bazel_bin = get_bazel_binary()
        self.test_definitions = self._get_test_definitions()

    def list_tests(self) -> None:
        log.info("Available test cases:")
        log.info("\n".join(f"- {t.name}" for t in self.test_definitions))

    def ensure_no_local_changes(self) -> list[str]:
        errors = []
        for test_dir in {test.test_dir for test in self.test_definitions}:
            cmd = ["git", "status", "--porcelain", "."]
            log.debug(f"Checking for local changes with command: '{shlex.join(cmd)}'")
            result = subprocess.run(cmd, cwd=test_dir, check=True, capture_output=True, text=True)
            if result.stdout.strip():
                details = "\n".join(f"  {line}" for line in result.stdout.splitlines())
                errors.append(f"Local changes in '{test_dir}':\n{details}")
        return errors

    def execute_tests(self) -> list[str]:
        """
        :return: List of failed test cases
        """
        tests = [
            load_module_from_file(test.script).TestCase(
                name=test.name, test_dir=test.test_dir, bazel_binary=self.bazel_bin
            )
            for test in self.test_definitions
            if not self.requested_tests or any(requested in test.name for requested in self.requested_tests)
        ]
        return [test.name for test in tests if not self._execute_test(test)]

    @staticmethod
    def _execute_test(test: TestCaseBase) -> bool:
        log.info(f">>> Test '{test.name}'")

        try:
            result = test.execute_test()
        except subprocess.CalledProcessError as error:
            result = Error(f"Command failed: {shlex.join(error.cmd)}\n{error.stdout}\n{error.stderr}")
        except Exception:
            result = Error("Exception occurred")
            log.exception("Test failed due to exception:")

        if not result.is_success():
            log.info(result.error)
        log.info(f"<<< {'OK' if result.is_success() else 'FAILURE'}\n")

        return result.is_success()

    @staticmethod
    def _get_test_definitions() -> list[TestDefinition]:
        return [
            TestDefinition(
                name=file.stem.replace("test_", "", 1),
                script=file,
                test_dir=file.parent / "workspace",
            )
            for file in sorted(Path.cwd().glob("tests/test_*.py"))
        ]


def main(requested_tests: list[str] | None = None, list_tests: bool = False) -> int:
    executor = ApplyFixesIntegrationTestsExecutor(requested_tests)

    if list_tests:
        executor.list_tests()
        return 0

    if errors := executor.ensure_no_local_changes():
        log.error("Integration tests require clean fixture workspaces to avoid testing local changes.")
        log.error("\n".join(errors))
        return 1

    failed_tests = executor.execute_tests()
    log.info(f"Running tests {'FAILED' if failed_tests else 'SUCCEEDED'}")
    if failed_tests:
        log.info("\nFailed tests:")
        log.info("\n".join(f"- '{test}'" for test in failed_tests))
        return 1

    return 0
