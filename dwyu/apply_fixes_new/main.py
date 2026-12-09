"""Apply dependency fixes planned by the DWYU aspect."""

import argparse
import logging
import sys
from pathlib import Path

from dwyu.apply_fixes_new.core import run

log = logging.getLogger(__name__)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bep",
        type=Path,
        required=True,
        help="JSON Build Event Protocol (BEP) from a successful fixes build.",
    )
    parser.add_argument(
        "--fix-unused-deps",
        action="store_true",
        help="Remove unused deps and implementation_deps.",
    )
    parser.add_argument(
        "--fix-deps-which-should-be-private",
        action="store_true",
        help="Move deps used only privately from deps to implementation_deps.",
    )
    parser.add_argument(
        "--fix-missing-deps",
        action="store_true",
        help="Add dependency candidates for headers without a direct dependency.",
    )
    parser.add_argument(
        "--fix-all",
        action="store_true",
        help="Apply all available fixes.",
    )
    parser.add_argument(
        "--buildozer",
        help="Path to a buildozer binary or executable name on PATH (defaults to the bundled binary).",
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=0,
        metavar="N",
        help="Maximum number of BUILD files to edit concurrently; 0 uses the available CPU count (default: 0).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned BUILD file contents without editing.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print buildozer commands and debugging information.",
    )
    args = parser.parse_args(argv)

    if args.jobs < 0:
        parser.error("--jobs must be zero or a positive integer")
    if not (args.fix_unused_deps or args.fix_deps_which_should_be_private or args.fix_missing_deps or args.fix_all):
        parser.error("Choose at least one fix type or use --fix-all")

    return args


def main() -> int:
    args = parse_args()
    logging.basicConfig(format="%(message)s", level=logging.DEBUG if args.verbose else logging.INFO)
    try:
        return run(args)
    except (OSError, ValueError, KeyError, TypeError):
        log.exception("ERROR: Failed to apply fixes")
        return 1


if __name__ == "__main__":
    sys.exit(main())
