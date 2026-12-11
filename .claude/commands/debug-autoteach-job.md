---
description: Explain why a Premium AutoTeach job failed, was blocked or was rejected
---
Investigate Premium AutoTeach job: $ARGUMENTS (a job id, or empty for the newest job).

1. `premium_jobs` (add `data_root` if the user's data lives elsewhere) and pick the job.
2. `premium_job` — read `state`, `reason`, `history`, `metrics` and `artifacts.error_trace`.
3. Classify:
   - `blocked`: policy or preflight. Use `premium_policy` with the plan's game/platform/connector/mode; for a gateway teacher use `ollabridge_preflight`.
   - `rejected`: the evaluation gate did its job. Compare candidate vs baseline/previous in `metrics`; `premium_lineage` shows the accepted history. Do not loosen the gate to make it pass.
   - `failed`: a bug or a limit. Follow the trace into `src/bot_mmorpg/plugins/ai_training/`.
   - `cancelled`: user action; confirm nothing was registered.
4. Reproduce offline with `premium_demo` when the failure is in the pipeline.
5. Report what happened, why, and the smallest fix, with test evidence if you changed code.
