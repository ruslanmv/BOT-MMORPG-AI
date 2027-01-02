# What changed when lessons ended at success?

**Fail. Keep v2 as the reference.** Corrected experts won 107, 95 and
101 out of 180 missions, above archived v2 at 89. All three missed the
minimum of 36/60 on farming. Training through the winning move improved
travel across all three seeds relative to the unmasked controls, but
hurt farming each time. This is an internal test only. No Play release,
video, or move to Luanti or Veloren.

## What the experiment isolates

The [plan](mission-active-task.md) was committed at 473c71ae before
retraining. The [source and 18 checkpoints](mission-active-freeze.json)
were locked at 57f01f76 before the comparison. The first experiment
and its [original results](mission-experts.md) remain available. Treat
IDs 4600–4659 and their resolved attempts as spent.

Every label is a teacher answer for the picture **before** the move.
The first executed action that reaches or exceeds the mission target is
included, even if the student acted or a skill defeated several monsters.
Failed attempts count in full. An intentional wait before a win still counts.
The trainer pads short clips and never scores the padding. The player
receives only pictures and the mission type.

| Training material | Farm kept | Fight kept | Travel kept | Kept / recorded |
|---|---:|---:|---:|---:|
| 180 teacher episodes | 3,361 | 4,085 | 1,471 | 8,917 / 16,200 |
| 90 DAgger episodes in round 1 | 2,344 | 2,361 | 1,133 | 5,838 / 8,100 |
| 90 DAgger episodes in round 2 | 2,171 | 2,359 | 1,287 | 5,817 / 8,100 |
| All 360 episodes | 7,876 | 8,805 | 3,891 | 20,572 / 32,400 |

The teacher finished 60/60 development missions without a budget breach.
The original recordings and first correction round matched the previous
study by hash. Round two used the corrected seed 17 drivers, so those
episodes differ from the earlier study. Each model saw six epochs of
the cumulative pool per round, with 180 then 240 optimizer updates per
epoch (2,520 total). Each applicable label counted once per epoch.

The **unmasked experts** trained on all 32,400 labels, including the 11,828
after success. Comparing with this control isolates the training change on
the same episodes, clip schedule and update count. The **corrected single**
isolates the effect of using three heads. All retrained models start from
the same v2 round-zero checkpoint. Its frozen visual encoder had already
seen post-goal frames during pretraining. **Archived v2** is the unchanged
benchmark player with its own training history.

## One-time gameplay comparison

Thirteen players each ran 60 IDs on each of three missions. That is
2,340 mission runs over 60 independent IDs. Use those IDs as the unit
of comparison. All players had the same two attempts and budgets.
First try counts missions won immediately on the first attempt. One attempt
includes either attempt reaching the whole target by itself. Total includes
progress accumulated over both. No flag counts travel missions with zero
flags across both attempts.

| Player | Farm | Fight | Travel | Total | First try | One attempt | Recoveries | Falls | No flag |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Teacher | 60 | 60 | 60 | 180 | 178 | 179 | 7 | 0 | 0 |
| Random | 0 | 0 | 0 | 0 | 0 | 0 | 713 | 156 | 36 |
| Random scores | 0 | 0 | 4 | 4 | 0 | 2 | 740 | 142 | 36 |
| Archived v2 | 40 | 17 | 32 | 89 | 46 | 56 | 1,210 | 2 | 14 |
| Corrected single 17 | 9 | 46 | 38 | 93 | 45 | 47 | 1,906 | 0 | 1 |
| Unmasked experts 17 | 31 | 49 | 16 | 96 | 45 | 49 | 1,890 | 0 | 21 |
| Corrected experts 17 | 27 | 42 | 38 | 107 | 46 | 57 | 1,644 | 0 | 2 |
| Corrected single 29 | 29 | 44 | 35 | 108 | 42 | 50 | 1,696 | 0 | 7 |
| Unmasked experts 29 | 41 | 40 | 27 | 108 | 42 | 51 | 1,669 | 0 | 5 |
| Corrected experts 29 | 27 | 35 | 33 | 95 | 47 | 55 | 1,700 | 0 | 5 |
| Corrected single 43 | 25 | 45 | 37 | 107 | 49 | 54 | 1,685 | 1 | 5 |
| Unmasked experts 43 | 42 | 43 | 38 | 123 | 52 | 57 | 1,574 | 0 | 0 |
| Corrected experts 43 | 15 | 46 | 40 | 101 | 43 | 48 | 1,825 | 0 | 2 |

All 2,340 saved rows passed a separate check of world order, retry seeds,
targets, completion arithmetic and budgets. No timeouts or overruns.
All 336 farming HUD comparisons matched for the corrected experts.
Fight and travel have no independent counter. The primary seed 17
matched v2's 46 first-try wins and required 434 more recoveries.
It missed the first flag twice, compared with 21 times for its unmasked
control and 14 times for archived v2.

## Paired gains and losses

Each cell counts IDs won only by the corrected experts / won only by the
comparator. The last column is the difference over all 180 missions.

| Corrected seed | Compared with | Farm | Fight | Travel | Total change |
| ---: | --- | ---: | ---: | ---: | ---: |
| 17 | Unmasked experts | 13 / 17 | 7 / 14 | 26 / 4 | +11 |
| 17 | Archived v2 | 7 / 20 | 27 / 2 | 19 / 13 | +18 |
| 17 | Corrected single | 21 / 3 | 7 / 11 | 10 / 10 | +14 |
| 29 | Unmasked experts | 8 / 22 | 8 / 13 | 19 / 13 | -13 |
| 29 | Archived v2 | 9 / 22 | 26 / 8 | 15 / 14 | +6 |
| 29 | Corrected single | 12 / 14 | 8 / 17 | 8 / 10 | -13 |
| 43 | Unmasked experts | 4 / 31 | 11 / 8 | 10 / 8 | -22 |
| 43 | Archived v2 | 5 / 30 | 32 / 3 | 18 / 10 | +12 |
| 43 | Corrected single | 6 / 16 | 10 / 9 | 10 / 7 | -6 |

Travel gained 22, 6 and 2 wins against the unmasked players. Farming lost
4, 14 and 27. The net changes were +11, −13 and −22. Removing post-goal
labels is not a consistent win overall. The corrected experts also lost
to the corrected single head on seeds 29 and 43. Seed 29 fell below 36
on fight and travel too. Random play scored zero, so the 18-win margin
was missed on seed 43 farming. All three beat randomized scores.

## Ranking and cost

Each official AUC uses 5,400 labels per kind. The active columns reuse
the same predictions up to and including the winning move. Top-1 measures
how often the most likely action matches the teacher. Values are means
over the three training seeds. Only the full AUC affects the decision.

| Mission | Full AUC | Separate | Difference | Active labels | Active AUC | Separate | Active top-1 | Separate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Farm | 0.9515 | 0.9514 | +0.0001 | 3,425 | 0.9521 | 0.9522 | 71.6% | 72.7% |
| Fight | 0.9616 | 0.9594 | +0.0022 | 4,065 | 0.9627 | 0.9600 | 79.4% | 78.5% |
| Travel | 0.8591 | 0.8502 | +0.0089 | 1,439 | 0.9356 | 0.9287 | 68.4% | 66.2% |

The full AUC comparison excludes stay in farming, stay and gather in
fighting, and gather in travel because the labels are missing. Active
travel also lacks stay. The class sets differ, so the change in travel
AUC cannot be attributed solely to easier or harder examples. Separate
models retained their own copies of the same pretrained encoder.

All three AUC differences passed the −0.02 tolerance. Median CPU time
for all outputs was 35.71 ms versus 96.79 ms for separate reads (36.9%,
within 70%). Reading one selected mission took 32.31 ms versus 32.21 ms
for v2. This was a warm one-thread benchmark with 180 paired measurements.
Timing is specific to this machine and its load.

## What to check next

Use training worlds to examine farming failures before changing the model.
On the primary seed, nine failed farms ended with seven of eight herbs
and only one ended with none. Look at progress between herbs, attempts
to gather on the wrong square and how often recovery interrupted a pickup.
Those are hypotheses. The current comparison cannot identify the cause.
Keep post-goal labels out of the student. If it needs more practice,
collect more active decisions in fresh training episodes, with the same
budget for both players. Register unused IDs before another comparison.

## Evidence for reviewers

The original training script, masks and tests can be inspected without
replaying the comparison. The new implementation is at 25f304bf and
08226cdf. The benchmark exited 1 with a complete failed summary.
All weights, raw rows and training reports are in the private research
dataset under the following revisions.

* Checkpoints and training metadata at `c014878373781f9fdad38dff32a6dde928c5b465`.
* Reports at `c6650d8e81713682bfdbfb50d3944b3ff518b7bb`, under
  `repo-archive/mission-experts/872b44195a5f1bd7/reports/`.
