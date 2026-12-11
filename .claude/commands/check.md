---
description: Pre-push check of the current change (tests + lint on changed files)
---
Verify the current change before it is pushed:

1. `project_map` for the branch and the changed files.
2. `lint` (changed files only; the existing code has pre-existing findings — do not mass-fix them).
3. `run_tests` on the test files that cover the changed modules, then the full suite (`target` = `tests`).
4. Report pass/fail counts and any failure verbatim. Do not commit or push unless asked.
