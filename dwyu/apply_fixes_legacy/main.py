import logging
import sys

from dwyu.apply_fixes_legacy.apply_fixes import main
from dwyu.apply_fixes_legacy.cli import cli

logging.basicConfig(format="%(message)s", level=logging.INFO)

if __name__ == "__main__":
    sys.exit(main(cli()))
