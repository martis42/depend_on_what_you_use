This directory contains the integration tests for the automatic fixing tool.
The structure is:

- Support code lives in the root of this directory.
- `tests/` contains the test specifications.
- `tests/workspace/` contains the shared Bazel targets and DWYU aspect definitions.

The `execute_test.py` script is the entry point for the test suite.

The core test logic is:

1. Execute a command planning DWYU fixes while recording the created artifacts with a Build Event Protocol (BEP)
1. Execute `dwyu/apply_fixes:apply_fixes_new` to fix the problem in the example `BUILD` file
1. Check if the expected fix happened
1. Revert changes to the example `BUILD` file

The actual code examples are in a dedicated `workspace` sub directory to ease reverting changes done to them by buildozer.

We test only the main workflows of the tool applying the fixes here.
Testing of all edge cases of the tool itself and the aspect planning the fixes are done in unit tests.
