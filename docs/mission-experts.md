# Should we share one model across missions?

Start with [the preregistered rules](mission-experts-task.md).
The study is offline. The weights and raw reports are private.

## Decision after the one-time comparison

**Fail. Keep archived v2 as the reference.** No three-head run reached 36/60
in every mission or beat archived v2 overall. Do not advance to Luanti or
Veloren. Nothing here qualifies a Play release.

The protocol was committed at 6e3cf3f7. The source and weight hashes were
[locked](mission-experts-freeze.json) at 6fb8326c. IDs 3900–3959, both
the raw teacher traces and the manager's resolved retries, are now spent.
This check used 60 distinct mission IDs, each replayed for all three
objectives and ten players. There were 1,800 mission runs. Repeats across
players and training seeds do not increase the number of independent IDs.

| Player | Farm /60 | Fight /60 | Travel /60 | Total /180 | Recoveries | Falls |
|---|---:|---:|---:|---:|---:|---:|
| Teacher | 60 | 60 | 60 | 180 | 8 | 0 |
| Seeded random | 0 | 0 | 2 | 2 | 753 | 145 |
| Random scores with skills and recovery | 0 | 0 | 0 | 0 | 772 | 130 |
| Archived v2 | 42 | 24 | 39 | 105 | 927 | 0 |
| Single 17 | 25 | 35 | 18 | 78 | 2,222 | 0 |
| Three heads 17 (primary) | 31 | 34 | 19 | 84 | 2,030 | 0 |
| Single 29 | 13 | 36 | 5 | 54 | 2,662 | 0 |
| Three heads 29 | 34 | 38 | 27 | 99 | 1,851 | 1 |
| Single 43 | 21 | 41 | 33 | 95 | 1,928 | 0 |
| Three heads 43 | 30 | 32 | 9 | 71 | 2,153 | 0 |

All players used the same manager. There were zero action, step or attempt
overruns and zero timeouts. A fall ends an attempt. A later attempt can complete the mission.
The three expert runs had 321/321 independent farm HUD matches. Fight and
travel have no independent counter. The primary player's successes split as
follows. V2's original 63%, 37%, 58% benchmark came from other worlds.

| Mission | First try | Reached target within one attempt | Completed including accumulated progress | Gained / lost vs paired single | Gained / lost vs archived v2 |
|---|---:|---:|---:|---:|---:|
| Farm | 13 | 16 | 31 | 17 / 11 | 7 / 18 |
| Fight | 16 | 17 | 34 | 9 / 10 | 14 / 4 |
| Travel | 7 | 9 | 19 | 13 / 12 | 4 / 24 |

The matched comparison isolates the action heads. The archived comparison
also includes changes in data collection, training and the frozen encoder.
All three expert runs improved farming over their paired controls by 6, 21
and 9 wins, respectively. Overall differences were +6, +45 and −24.
The apparent fighting gain over archived v2 also appears with just one head.
This evidence does not justify attributing the gain to specialization.
The primary player needed 11.28 recoveries per mission versus 5.15 for v2.
In travel, 15/60 primary runs never reached even one flag, compared with
4/60 for archived v2.

## What sharing saved

Teacher-action macro AUC passed the 0.02 tolerance for each mission.
All separate controls have their own copy of the jointly trained, frozen
convolutions and independently fitted projections, memory and readouts.
This leaves independent pretraining of each encoder untested.

| Mission | Three heads | Separate | Difference |
|---|---:|---:|---:|
| Farm | 0.9540 | 0.9322 | +0.0219 |
| Fight | 0.9661 | 0.9652 | +0.0009 |
| Travel | 0.9836 | 0.9831 | +0.0005 |

Differences were calculated before rounding. Each set of teacher traces has
5,400 labels. Fight had no stay or gather labels, travel had no gathers.
Those absent classes were excluded. Farm had only two stay examples.
Travel had 4,081 stay examples. AUC measures ranking on teacher states.
It cannot establish how often a student recovers from its own wrong turn.

On this cloud CPU, with one thread and 180 paired observations after
warmup, returning all three outputs took 30.45 ms versus 83.58 ms for three
models (36.4% of the time, within the 70% limit). A single selected mission
took 27.01 ms versus 26.27 ms for v2. There is no single-mission speedup.
The three-head checkpoint was 7,105,104 bytes versus 7,094,347 for the matched
single head. The reference checkpoint sizes and timings apply to this setup.

Archive locations for authorized reviewers in the private research dataset
are listed here so the evidence can be checked without rerunning the trial.

* Reference revision `34eb8f0faae4451481606ede78fc1af508a6e731`.
* Models and training evidence at `b43f1ba32e9752a5dbcfe86d9d1cf85545174a9c`.
  Each model lives under `models/<first 16 hash digits>`.
* Reports at `da7d31555da8200ac1c8f345ffbbb74e647c01a8`, under
  `repo-archive/mission-experts/6aac4cd35c715250/reports/`.

## A problem with the lessons

After the comparison, `python -m devtools.audit_mission_lessons` replayed
the 180 original **training** episodes only. Each kind has 5,400 frames.
The recorder keeps going to 90 steps even when the target is already met.

| Objective | Frames after the goal | Stay labels before / after the goal |
|---|---:|---:|
| Farm | 2,039 | 18 / 1 |
| Fight | 1,315 | 0 / 0 |
| Travel | 3,929 (72.8%) | 0 / 3,842 |

This leaves only 1,471 active travel decisions in the initial lessons.
It may explain why travel is unstable. The comparison cannot identify the
cause on its own. It also shows why a teacher-action score that includes
finished episodes can overstate navigation quality.

**Next experiment.** Register new IDs before collecting any new results.
Keep the winning step, mask the later steps from training and report the
number of useful labels per objective. Compare masked and unmasked losses
on the same raw traces with the same optimizer budget. Measure active
teacher-action accuracy separately and keep the original gameplay gates.
Record failure to reach the first flag, route completion and recoveries.
Then test unfreezing the last visual block separately. Only after that
comparison consider adding a visited-cell map or a learned router.

## What changes in the factory

The current player already sees a 3×3 grid and knows which mission was
requested. The new player shares the image encoder, projection and temporal
memory. A small action layer for each mission chooses between the same nine
commands. The mission selects the layer. The gate has no weights of its own.

| Stage | What to keep | What to verify |
|---|---|---|
| Teacher | One reliable behavior per objective | Check all objectives before recording. Never expose the referee's state at inference. |
| Lessons | One pool of observations with mission, action and episode identity | Label the picture before the action. Keep other missions unlabeled. A takeover updates both visual history and the cooldowns of the executed move. |
| Training | Equal numbers of clips from each mission in a joint update | Compare the heads against a matched single layer. Save independent controls too. |
| Play | One mission choice, one neural suggestion, the existing rules last | Recheck completion in the game and repeat with random suggestions. Tally help, retries, falls and budget breaches. |
| Release | A data-only neural student and a tested app adapter | Verify a clean download and Play without the teacher. Check distribution rights and review footage before publishing. Count the game once. |

A shared training pipeline is useful across games. Whether **weights** transfer
is a separate experimental question. An action head for a different game also
needs its own observation and control contract. Crafter and MiniGrid can keep
their small neural players until a matched trial shows that a larger model helps.

## Why this order

The [Luanti comparison](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/e3e5471d719f0d9959397b562d43a82b97000305/docs/experts-design.md)
found that jointly taught wall and edge detectors kept nearly all of their
ranking accuracy at 48% of the two-network inference time. Adding an edge
detector after freezing wall-only features lost 0.032 AUC. Water lost only
0.005 on a broader base. That makes joint learning a strong starting point,
with a new check for each added skill. It gives no guarantee for action
selection, or for a different renderer.

Keep the following decisions independent.

1. **Specialization.** Test the action layer change first. The original v2
   backbone has already seen all three objectives. Its convolutions stay fixed
   in this test, so it cannot tell us whether end-to-end retraining helps.
   The per-task models also start with those same shared visual features.
2. **Longer memory.** Keep the causal TCN for this test. Count failures that
   follow a hidden pickup, a turn, a blocked route or a monster wind-up before
   proposing a larger memory. Checking one picture versus fifteen here does
   not answer how often a racing player should act.
3. **Map.** For navigation, store observations, recent attempts, timestamps and
   confidence. An unsuccessful step may mean a moving enemy or an uncertain
   position. Decay the evidence and require repeated failures before closing
   a route. Compare map on/off on new layouts while keeping the learned player
   and action frequency fixed. The map can be wrong even when its stored
   history is exact.
4. **Gate.** Use the stated mission when it is available. If activities can
   overlap, log disagreements and measure how often switching is needed.
   Consider a learned router only after collecting labeled transitions.
   Keep the final limits outside the neural network.
5. **Evidence.** Report all seeds and pair wins and losses by world.
   A fast three-output read is useful for simultaneous detectors. A player
   choosing one mission normally needs only one read, so measure that too.

## Reproduction for authorized research

Use a CPU PyTorch environment with torchvision and NumPy. From the repository
root, make the source package available with `PYTHONPATH=src`. Restore the two
reference checkpoints listed in the protocol from the private model archive.
Copy each `models/<first 16 hash digits>/model.pt` to an external working
directory as `<first 16 hash digits>.pt`. The loader checks the entire hash.
Use the archive revision recorded with the results. Only use the following
commands for a newly authorized comparison with unused IDs. Leave consumed
IDs and all reserved finals alone.

```bash
python -m devtools.mission_experts "$RUN"
python -m devtools.mission_experts_check freeze "$RUN"
# Commit the source and freeze file before the one-time check.
python -m devtools.mission_experts_check check "$RUN"
```

The check refuses to overwrite an existing result directory. Exit 1 with a
complete summary records a missed gate. A missing summary indicates an
incomplete comparison. Never erase a partial attempt to improve the score.
For routine verification use these tests instead.

```bash
python -m pytest -q tests/test_audit_mission_lessons.py tests/test_mission_experts*.py tests/test_mission_batch.py \
    tests/test_mission_alignment.py tests/test_mission_manager.py tests/test_mission_pixels.py
```
