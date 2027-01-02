# Blobby Volley 2 • attack student

**Failed.** Eight wins, eight losses and 32 timeouts across 48 short
matches. Keep this model private and out of the playable count.
The [original student](blobby-volley-results.md) stays at 9/48 on a
different pair of opponents. The two scores are not a paired comparison.

## What learned to play

The teacher uses a second toss and the receiver's position to aim for
uncovered court. A network learns movement and jump choices at 75 Hz from
48 observation features with two 64-unit ReLU layers (7,621 parameters).
The stock game supplies current physical state. The inputs include the
other player's position and velocity and estimates of the ball's path.
No opponent name, game script, future frames or teacher calls enter the
student's decisions. This is a CPU state-based model.

On the same 36 practice starts (seed 302), the teacher comparison was

| Teacher | Wins | Timeouts | Points | Ticks | Points per game minute |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 25 | 11 | 84 | 258,348 | 1.46 |
| Attack | 30 | 6 | 96 | 189,546 | 2.28 |

Training used all 189,546 attack examples. The student won **13/16**
development starts against Union. On a separate diagnostic sample with
practice seed 341 it won 12/12 against axji-0-2, 6/12 against reduced and
3/12 against hyp014. A 3–0 demo against axji-0-2 overstates its strength.

## What went wrong

1. The [plan](blobby-volley-v2-task.md) preceded training. The first
   evaluation aborted in the first teacher match because old/com_10hB1
   called an unavailable Lua function. No match completed. The
   [retired freeze](../devtools/blobby_volley/freeze-v2-aborted.json)
   stays closed. Two different stock scripts, new seeds and identical
   gates were registered at 3ff2699. We reproduced the lessons and both
   networks byte for byte and verified all development results. Commit
   b11935a pinned the [replacement freeze](../devtools/blobby_volley/freeze-v2.json)
   before scoring. A separate local build reproduced the binary and assets.
2. Checking for clean native output missed a stalled opponent. All 12
   starts with old/com_10eB2 serving first ended 0–0 for **each** player.
   On separate compatibility seed 51 the ball never moved in 13,500 ticks.
   The server stopped 9 pixels from the ball where its script requires
   a 7-pixel offset with strictly less than 2 pixels of error. The other
   opponent scored five points in 1,542 ticks against the idle receiver.
   The frozen test keeps every timeout. Even giving the student all 12
   stalled matches would yield only 20 wins.
3. All eight wins came at the longest opponent delay. A separate
   first-to-15 game against reduced ended in a **6–15 loss** after
   35,419 ticks. The prime weakness is scoring against quick defenders.
   A practice probe changed the fallback for a ball whose trajectory never
   reaches the high contact. It fired on zero ticks in 36 seed-317 starts.
   Both teachers won 30/36 and scored 93 points. We discarded that change.

## Full comparison

Each policy faced the same 48 starts. First to 3, win by two, 13,500 ticks.
A timeout always counts as a non-win. Starts share scripts and seeds.

| Policy | Wins | Losses | Timeouts |
| --- | ---: | ---: | ---: |
| Trained student | 8 | 8 | 32 |
| Teacher | 12 | 0 | 36 |
| Follow and jump | 0 | 24 | 24 |
| Same net before training | 0 | 6 | 42 |

| Student breakdown | Starts | Wins | Losses | Timeouts |
| --- | ---: | ---: | ---: | ---: |
| old/com_10eB2 | 24 | 3 | 6 | 15 |
| old/gintonicV7 | 24 | 5 | 2 | 17 |
| Delay 24 | 16 | 8 | 2 | 6 |
| Delay 17 | 16 | 0 | 3 | 13 |
| Delay 8 | 16 | 0 | 3 | 13 |
| Serving first | 24 | 6 | 7 | 11 |
| Receiving first | 24 | 2 | 1 | 21 |

The student beat both opponents at least once. It missed the 24-win
threshold and gained only eight of the required twelve wins over random
initialization. Four timeouts ended with a lead. Keep the 192 paired
rollouts and exhibition closed. [Score digests](../devtools/blobby_volley/review-v2.json)
bind the evidence to the exact student.

## Restore and check

Use the trusted Debian setup in the [factory guide](blobby-volley-factory.md).
Prepare the v1 source tree once. The second build needs a fresh directory.
With authorized access to the private backup, use an empty restore folder.

```bash
python -m devtools.blobby_volley.second_engine --fetch
export BOTMMO_BLOBBY_ENGINE="$PWD/.dev-data/blobby-volley-v2/blobby-play"
python devtools/backup_models.py restore accdac940c00bdc8 .dev-data/restore-attack
export BOTMMO_FACTORY_HOME="$PWD/.dev-data/attack-review"
python -c "import os, shutil; shutil.copytree('.dev-data/restore-attack/models/accdac940c00bdc8', os.path.join(os.environ['BOTMMO_FACTORY_HOME'], 'blobby_volley_v2'))"
./factory benchmark blobby_volley_v2
```

The benchmark reads the archived score and returns exit code 1. Check
for **FAIL** and the table above. Export, verified Play and release video
preparation correctly refuse the failed student. No public registration.

A private download verified all eight files and the backup index. An
isolated developer test loaded those weights in the app. It used the real
local game, Play API, controls and web UI with simulated Tauri messaging
and a temporary package list. The network won 3–0 on seed 17. Stop and
Escape cancelled seeds 18 and 19. The regular package list omitted the
failed student. This does not verify a packaged Windows installation.

For the next experiment require a moving serve and a completed point
using the [idle receiver probe](../devtools/blobby_volley/preflight.py)
on each side and at every delay **before** accepting new opponents.
Measure converted returns against quick practice defenders and collect
teacher corrections on student mistakes. Require improvement there before
reserving any new test. Do not select another opponent pair for this model.
