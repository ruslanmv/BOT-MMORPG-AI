# X-Moto • reserved transfer challenge

The canonical title is **X-Moto**. Game Scout assigns `x-moto` and the
[fixed holdout rule](../devtools/next_games/held_out.py) selects it.
Keep training, tuning, teacher search and recordings off. Do not register
an alternative spelling. This title contributes zero to the playable count.

## Exposure record

An initial offline compatibility check on Debian 0.6.3 exercised starting,
moving, braking and flipping before the queue conflict was recognized.
The Max Power level (i01) was seen, including a constant-throttle crash.
Exclude that level and variants from any future claim of blind evaluation.
No X-Moto demonstrations, learned weights or scored runs were produced.
No adapter or game assets are shipped here.

## Proposed future test, pending approval

1. An independent evaluator selects 20 untouched stock levels with one
   start, a finish and no scripted or moving geometry. Group near-duplicates
   by layout. Exclude all relatives of i01 and freeze the eligible list,
   level hashes, engine version, limits and scoring code before any play.
2. Freeze a general player trained only on **other** games. It receives
   rendered observations and its previous actions. No map files, level IDs,
   checkpoints, state queries or future trajectories. One fixed controller
   mapping for throttle, brake, lean and flip. No per-level tuning or retries.
3. On each course use the same three seeds across the frozen player, a
   constant-throttle baseline and its randomized-weight control. Give each
   one life and 120 simulated seconds per start. Only an engine-confirmed
   finish with all required pickups succeeds. Count crashes, timeouts and
   invalid actions as failures. Keep all 60 starts in each denominator.
4. Require at least 36 finishes, at least one finish on 12 different levels
   and at least 12 more finishes than **each** control. Report per-level
   totals, crashes, timeouts and median time among finishers. Report an
   infrastructure failure separately and leave the verdict incomplete.
5. The evaluator runs the test once. Do not feed trajectories back to a
   teacher or tune on the results. A transfer test never adds a release
   to the public game catalog.

These are proposed criteria for a future decision, with no scores yet.
