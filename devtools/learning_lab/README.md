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
Use the worker and explorer from the same checkout. By default all four slots must be at
100% after any restoration or relocation. For an attended exploration trial only,
`--start-health 98` accepts four confirmed readings of at least 98%. A missing reading
still blocks startup. The report includes the minimum. Keep these trials separate from
the full-health benchmark. Restoration itself still aims for 100%.

The read-only MCP tool `game_readiness` checks the current Genshin helper, calibration
file, FFmpeg and local exploration jobs. While idle it reads the four health estimates
from one temporary game frame. A null party means the check could not verify readiness.
FFmpeg presence alone does not verify drive space or successful recording.

Use `--leave-exhausted` for exploration when an earlier run marked the
current area depleted. This checks the party before departure and again
at the landing, before starting the timer. The worker looks for a quiet
waypoint with the local place reader. Only a confirmed lack of destinations
with the walking screen restored allows a quiet statue attempt. A refusal,
unknown screen, missing reader or unverified destination stops preparation.
This option cannot be combined with unrestricted destinations or roaming.

During the job only the survival engine controls
the character. The worker reads the final `game_job.end.engine` report.

A `complete` report describes a finished run. Check the threat and win counts separately.
Both `failed` and `incomplete` return a nonzero exit code. Missing evidence can leave `deaths`
or `lowest_health` null. Never replace those values with zero deaths or full health.
Run `python -m pytest -q tests/test_guarded_run_report.py` to check this without a game.
