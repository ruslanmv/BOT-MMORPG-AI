---
description: Diagnose a broken or misbehaving sidecar/backend with the bot-mmorpg-dev connector
---
Debug the BOT-MMORPG-AI backend. Symptom (may be empty): $ARGUMENTS

1. `environment_check` — stop and report if a project package fails to import.
2. `sidecar_start` (dev data root), then `sidecar_status`. If it never prints READY, read the output it returns.
3. Reproduce the symptom with `sidecar_request` against the route involved.
4. `recent_errors` and `sidecar_logs` for the traceback; open the file and line it names.
5. Fix the root cause, add a regression test, `run_tests` on the affected test file, `lint` the changed files.
6. `sidecar_stop`. Report the cause, the fix and the test evidence.
