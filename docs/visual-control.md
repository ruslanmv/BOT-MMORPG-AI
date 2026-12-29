# Visual control for MissionWorld and Luanti

## Development protocol

Base for this integration is `ultimate` at `42d9470`. These checks repeat a local
prototype studied at `fad03da`. The development worlds have already been seen.
Do not use these results as a fresh evaluation of a trained student.

| Check | Fixed rule |
|---|---|
| MissionWorld | IDs 2900–2959, farm 8 herbs, defeat 10 monsters or reach 3 flags in order. Keep the manager's 2 attempts, 150 steps per attempt, 400 actions and 600 seconds. Each task needs at least 36/60 and 18 more successes than seeded random, with zero action, step or attempt overruns. Report first tries and complete routes within one attempt separately. |
| Memory | Compare the visual planner with a variant that tries gathering after each move. Record completion on all 60 farming missions, total actions on paired successes, automatic recoveries and the final bag reading versus the referee. No independent counter is available for flags or kills. |
| Learning | On mixed teacher and student turns and forced recovery steps, check one student observation per input frame and advance cooldowns once with the move sent. Replay a recorded sequence to verify label, action and event alignment. Keep old recording keys readable. |
| Event recognition | Replay the saved detector on the published teacher splits (900–959 and 1900–1959). Require macro F1 within 0.005 of each reported value. Score transition t against picture t+1. |
| Luanti | Offline tests must pass for marker bearing, backing labels, alternating sidesteps, bounded search, time gaps and key release. No claim about 3D completion without game traces. Use only 23001–23040 for practice. Leave the [final worlds](open-world-m1-task.md) untouched. |

The expert and referee may access game state. Both visual players get only
the current picture, their objective, and memory of earlier observations and
commands. The MissionWorld planner deliberately uses the default renderer's
palette and geometry. It sets a reference for that renderer only.

## Architecture

Keep the same control sequence across games. Give each game its own visual
encoder, action vocabulary and planner. The grid simulator lets us measure
which decisions need memory. The 3D walker must prove those decisions work on
its own terrain.

```mermaid
flowchart LR
    RGB[RGB frame] --> Observe[Update visual memory]
    Observe --> Propose[Propose a move]
    Propose --> Choose[Choose the driver]
    Expert[Teacher during collection] --> Choose
    Recovery[Bounded recovery] --> Choose
    Choose --> Guard{Time and budget left?}
    Guard -->|yes| Move[Send one command]
    Guard -->|no| Stop[Stop and release inputs]
    Move --> Commit[Remember issued command]
    Commit --> RGB
    Move --> Ref[Separate referee and result log]
```

**Short memory.** Keep MobileNetV3 Small, the 3×3 spatial grid, 128 features
and the 15-frame causal TCN as the reference student. Its deployed cost and
completion rate make it a useful starting point. The [v2 benchmark](mission-results/bench-v2-early.json)
reports 95/180 for this student and 65/180 for the single-frame model.
[EfficientNet + LSTM](mission-results/bench-v2-effnet.json) reached 34/180.
Single-frame MobileNet still won the fight comparison, 32/60 versus 22/60 for
the TCN. These runs differ in more than one variable.

**Persistent memory.** A crop of the recent past cannot tell the player
everything. The avatar covers the herb it stands on. The visual planner
remembers that cell until the bag grows or the player moves away. It reads
the next visible flag and ready indicators, reacts to nearby threats and
recomputes a shortest path after each decision. Wrong image shape or unknown
cell colours cause an error. The planner uses no model weights.

**Learning from corrections.** The MissionWorld model observes every frame,
including teacher and recovery turns. Only the action sent advances its
skill timers. In DAgger files, `frames[t]` precedes the move, `acts[t]` is
the teacher label, `proposal[t]` is the student's legal choice, and
`driver[t]` selects the source of `executed[t]`. The outcome `events[t]`
is visible on the next frame. The old training loader still reads these
files. The manager rechecks its deadline after inference.

**Walking.** The opt-in `supervised` player uses the existing checkpoint.
The marker detector runs at 640×360 before the walking model's resize. A
nonzero learned detour takes priority over steering toward the marker.
On a sustained forward push with almost no change in the side regions, the
supervisor backs up with jump for 0.6 s, then sidesteps for 0.8 s. It alternates
sides, stops after two unsuccessful recoveries, and clears the count after
one second of apparent forward progress. A missing marker and idle proposal
trigger a scan for at most three seconds. A gap over 250 ms clears the TCN
and releases movement. Animation or camera rotation can fool the motion
test. Practice measurements are needed to tune these thresholds.

The Luanti teacher records a clean three-column label (turn, forward, jump).
While backing up it labels forward as false and jump as true. The new
`executed` columns are turn, forward, jump and reverse. `driver` identifies
teacher, student or recovery. These are issued commands. The game referee
scores displacement separately. Reverse and sidestepping currently come
from the supervisor. Existing student weights still have the original heads.

## Reproduced development results

| Task | First attempt | Mean actions | Automatic recoveries |
|---|---:|---:|---:|
| Gather 8 herbs | 60/60 | 57.47 | 1 |
| Defeat 10 monsters | 60/60 | 68.10 | 0 |
| Reach 3 flags in order | 60/60 | 22.87 | 0 |

The [recorded results](mission-results/pixel-development.json) include
the policy hash, limits and baselines. Random completed 0/180 and the
privileged teacher 180/180. There were zero action, step or attempt overruns.
The HUD bag matched the referee on all 60 visual planner farming attempts.
Only the referee counted kills and flags. The manager turns an ID into
`ID × 1000 + zero-based attempt`. The table uses different worlds from the
published network tests. It establishes a reference for this fixed renderer,
without measuring a new learned model or transfer to Luanti.

Trying to gather after every move completed 59/60, with 44 first-try
successes and 52 recoveries. On the 59 common successes the remembered-cell
planner used **3,370 actions versus 7,103**, a 52.6% reduction in total
actions including retries. The one failed comparison run remains in the
completion rate.

The saved EventNet checkpoint reproduced macro F1 of 0.784 on v1 and 0.782 on
v2. Wind-up F1 was 0.909 on v2, while herb and flag F1 were 0.639 and 0.612.
Use the detector for diagnostics. A confirmed HUD change is stronger evidence
of a pickup than a single predicted event. The detector did not drive the
visual planner.

## Reproduce from the repository root

Use the project's Python environment with NumPy, Pillow, OpenCV, PyTorch
and torchvision. The comparison writes a new directory with all 600 runs
in `attempts.jsonl` and aggregates in `summary.json`.

```bash
python -m devtools.mission_compare --out .dev-data/mission/visual-check
python devtools/logs/store.py get docs/mission-results/events-fixed.pt   # from Hugging Face, do not commit
python devtools/mission_bench.py events --model docs/mission-results/events-fixed.pt --test v1 --threads 1 --out .dev-data/mission/events-v1.json
python devtools/mission_bench.py events --model docs/mission-results/events-fixed.pt --test v2 --threads 1 --out .dev-data/mission/events-v2.json
python -m pytest -q tests/test_mission_alignment.py tests/test_mission_pixels.py tests/test_walk_recovery.py
```

With a trained MissionWorld checkpoint and its sibling `train.json`, collect
90 mixed episodes. Use offset 90 for a separate second round with the
updated student. The first offset maps to training ID 300.

```bash
python devtools/mission_bench.py dagger --arch mnv3_tcn --model .dev-data/mission/mnv3_tcn/model.pt --episodes 90 --first 0 --beta 0.5 --out .dev-data/mission/round1
```

For local single-player Luanti, use the [M1 setup](open-world-m1-task.md)
and an existing Walker checkpoint. The game, Xvfb, python-xlib and mss
are needed for a real walk. Compare the same practice places and checkpoint.
The supervisor writes mode changes in the result row.

```bash
python devtools/open_world/walk.py places --worlds 2 --seeds 23001-23010 --out practice.json
python devtools/open_world/walk.py run --places practice.json --player student --model model.pt --out .dev-data/walk/plain
python devtools/open_world/walk.py run --places practice.json --player supervised --model model.pt --out .dev-data/walk/recovery
python devtools/learning_lab/compare_runs.py .dev-data/walk/plain/results.jsonl .dev-data/walk/recovery/results.jsonl --field arrived
```

## Next experiments

1. Compare arrivals, median time on common successes, stalls, successful
   escapes, frame gaps and decision rate on the same practice routes. Log
   false stalls separately. Keep the 120 s deadline and both simple players.
2. On training worlds only, predict local traversability and a short waypoint
   from images, using the teacher path as a target. Condition on the previous
   issued move and elapsed time. Prepend up to 14 history frames to 16 scored
   steps, resetting at episode boundaries. Change one factor per experiment.
3. Freeze the best candidate before the one-time M1 final. Keep the original
   gate of at least 15/20 arrivals and at least six ahead of the stronger
   simple player. The offline checks here establish no 3D success rate.
