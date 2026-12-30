# AI Learning Lab (developer tool, optional)

Design and rules: [docs/learning-lab/architecture.md](../../docs/learning-lab/architecture.md). The offline comparison tools read
existing data read-only and write only to `.dev-data/learning-lab/<experiment>/`. The app does not use this folder.

| Step | Tool | Status |
|---|---|---|
| 1 | `inspect_recordings.py`: check lessons before training (black, frozen, too short, one action only, bad labels) | ✅ |
| 2 | judge validation on known results | planned |
| 3 | `compare_runs.py`: is the new model really better? paired seeds only, 95% intervals, exact sign test | ✅ |

## PC survival reports

`guarded_run.py` and `restore_team.py` are separate PC tools that can start a game job or send inputs.
Use the offline tests for review. This worker requires `--stand-slot 1` and ignores the old `--low` option.
It verifies that all four slots are at full health
at the start, including after any restoration or relocation. During the job only the survival engine controls
the character. The worker reads the final `game_job.end.engine` report.

A `complete` report describes a finished run. Check the threat and win counts separately.
Both `failed` and `incomplete` return a nonzero exit code. Missing evidence can leave `deaths`
or `lowest_health` null. Never replace those values with zero deaths or full health.
Run `python -m pytest -q tests/test_guarded_run_report.py` to check this without a game.
