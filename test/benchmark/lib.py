import logging
import shlex
import subprocess
from pathlib import Path
from shutil import rmtree
from time import perf_counter

log = logging.getLogger()


def prepare_directory_layout(output_dir: Path) -> None:
    if output_dir.exists():
        rmtree(output_dir)
    output_dir.mkdir(parents=True)


def run(command: list[str], capture_output: bool = True, expected: int = 0) -> subprocess.CompletedProcess:
    log.debug(f"\nRunning: {shlex.join(command)}")
    start = perf_counter()

    result = subprocess.run(command, capture_output=capture_output, text=True, check=False)

    duration = perf_counter() - start
    log.debug(f"Duration: {duration:.3f} [s]")
    if result.returncode != expected:
        raise RuntimeError(
            f"{shlex.join(command)} returned {result.returncode}, expected {expected}\n{result.stdout}\n{result.stderr}"
        )
    return result
