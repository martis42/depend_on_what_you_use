import logging
import shlex
from dataclasses import dataclass, field

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class CommandOutcome:
    command: list[str]
    returncode: int
    operation: str
    attribute: str
    stdout: str = ""
    stderr: str = ""

    @property
    def succeeded(self) -> bool:
        return self.returncode == 0

    @property
    def is_missing_dependency_add(self) -> bool:
        return self.operation == "add" and self.returncode in (2, 3)


@dataclass
class Summary:
    outcomes: list[CommandOutcome] = field(default_factory=list)

    def print_summary(self) -> None:
        successful = sum(outcome.returncode == 0 for outcome in self.outcomes)
        failed = [outcome for outcome in self.outcomes if outcome.returncode == 2]
        without_effect = [outcome for outcome in self.outcomes if outcome.returncode == 3]
        missing_adds = [outcome for outcome in self.outcomes if outcome.is_missing_dependency_add]

        log.info(f"Buildozer commands: {len(self.outcomes)} total, {successful} successful.")
        if failed:
            log.warning(
                "\nSome buildozer commands failed with exit code 2.\n"
                "This means buildozer cannot find the target it should modify in the BUILD file. This can be the case when generating targets with a macro:"
            )
            for outcome in failed:
                log.warning(f"- {shlex.join(outcome.command)}{_output_details(outcome)}")
        if without_effect:
            log.warning(
                "\nSome buildozer commands failed with exit code 3.\n"
                "This means buildozer cannot find the 'deps' or 'implementation_deps' value it should remove. This can happen when using aliases or constructing dependency names:"
            )
            for outcome in without_effect:
                log.warning(f"- {shlex.join(outcome.command)}{_output_details(outcome)}")
        if missing_adds:
            log.warning(
                f"\n{len(missing_adds)} dependency-add command(s) failed or made no change; "
                "verify that the selected dependency candidates provide the missing headers:"
            )
            for outcome in missing_adds:
                log.warning(f"- {shlex.join(outcome.command)}")


def _output_details(outcome: CommandOutcome) -> str:
    details = "\n".join(part for part in (outcome.stdout.strip(), outcome.stderr.strip()) if part)
    return f"\n{details}" if details else ""
