"""Compare a generated fix plan with its expected contents."""

import difflib
import json
import sys
from copy import deepcopy
from pathlib import Path


def main() -> int:
    actual_path, expected_path = map(Path, sys.argv[1:])
    actual = json.loads(actual_path.read_text(encoding="utf-8"))
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    candidates = expected.pop("add_deps_one_of", [])
    for candidate in candidates:
        candidate_expected = deepcopy(expected)
        candidate_expected["add"]["deps"].append(candidate)
        candidate_expected["add"]["deps"].sort()
        if actual == candidate_expected:
            return 0
    if not candidates and actual == expected:
        return 0

    expected_lines = (json.dumps(expected, indent=2, sort_keys=True) + "\n").splitlines(keepends=True)
    actual_lines = (json.dumps(actual, indent=2, sort_keys=True) + "\n").splitlines(keepends=True)
    if candidates:
        sys.stderr.write(f"Expected exactly one additional dependency from: {candidates}\n")
    sys.stderr.writelines(difflib.unified_diff(expected_lines, actual_lines, fromfile="expected", tofile="actual"))
    return 1


if __name__ == "__main__":
    sys.exit(main())
