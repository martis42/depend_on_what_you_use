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


@dataclass(frozen=True)
class UnresolvedHeader:
    target: str
    header: str
    candidates: tuple[str, ...]
    attribute: str


@dataclass
class Summary:
    outcomes: list[CommandOutcome] = field(default_factory=list)
    unresolved_headers: list[UnresolvedHeader] = field(default_factory=list)
    visibility_checked: bool = False

    def print_summary(self) -> None:
        successful = sum(outcome.returncode == 0 for outcome in self.outcomes)
        failed = [outcome for outcome in self.outcomes if outcome.returncode == 2]
        without_effect = [outcome for outcome in self.outcomes if outcome.returncode == 3]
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
                "This can mean buildozer cannot find an attribute value to remove or move, for example when using aliases or constructing dependency names:"
            )
            for outcome in without_effect:
                log.warning(f"- {shlex.join(outcome.command)}{_output_details(outcome)}")
        self._print_unresolved_headers()

    def _print_unresolved_headers(self) -> None:
        without_candidates = [entry for entry in self.unresolved_headers if not entry.candidates]
        with_candidates = [entry for entry in self.unresolved_headers if entry.candidates]
        if without_candidates:
            log.warning("\nNo dependency candidates found providing these headers:")
            for entry in without_candidates:
                log.warning(f"- {entry.target}: {entry.header}")
        if with_candidates:
            if self.visibility_checked:
                log.warning(
                    "\nNo dependency could be selected for these headers. There are candidates providing these headers, but they are not visible to the target under inspection:"
                )
            else:
                log.warning(
                    "\nNo dependency could be selected for these headers. All candidates failed the fixes planning aspect's simplified visibility check.\n"
                    "You can perform a proper visibility check with option '--check-visibility', which can however be slow:"
                )
            for entry in with_candidates:
                log.warning(f"- {entry.target}: {entry.header}")
                for candidate in entry.candidates:
                    log.warning(f"    - {candidate}")


def _output_details(outcome: CommandOutcome) -> str:
    details = "\n".join(part for part in (outcome.stdout.strip(), outcome.stderr.strip()) if part)
    return f"\n{details}" if details else ""
