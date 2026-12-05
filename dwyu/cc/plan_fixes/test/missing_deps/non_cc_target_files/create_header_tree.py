import sys
from pathlib import Path

directory = Path(sys.argv[1]) / "nested"
directory.mkdir(parents=True, exist_ok=True)
(directory / "header.h").write_text(
    "#ifndef DWYU_CC_PLAN_FIXES_TEST_MISSING_DEPS_GENERATED_TREE_HEADER_H\n"
    "#define DWYU_CC_PLAN_FIXES_TEST_MISSING_DEPS_GENERATED_TREE_HEADER_H\n"
    "\n"
    "#endif // DWYU_CC_PLAN_FIXES_TEST_MISSING_DEPS_GENERATED_TREE_HEADER_H\n",
    encoding="utf-8",
)
