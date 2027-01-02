# Does training only through the winning move improve MissionWorld?

## Registered before retraining

Follow [the original protocol](mission-experts-task.md) at 8f253846,
including **all** its gates. The first comparison consumed 3900–3959.
Use **4600–4659** once for this comparison, including the three raw teacher
traces per ID and the manager seeds ID × 1000 + attempt (0 or 1). Exclude
every older test, reserved final, development and training split. No other game.

Keep the same frozen round-zero checkpoint and archived v2. Both already
saw the original demonstrations with post-goal labels. This experiment
changes the supervision during retraining. It cannot undo pretraining.
Check the teacher on development IDs 3600–3619 first (at least 19/20 per
kind without a breach). Regenerate the 180 demonstrations and two rounds
of 90 mixed-driver episodes. Use the same drivers as before, with the
corrected single and shared models of seed 17 driving round two. Every
arm shares those recordings, including teacher labels on student steps.

Keep the picture and teacher answer for the first executed action that
reaches or crosses the objective. Ignore everything later in that episode.
Use actual cumulative progress, including multi-kill actions. Keep every
step of unsuccessful attempts and every legitimate wait. Record counts
and fingerprints for the full data and active prefixes. Goal progress
is training metadata only. Never feed it into a player.

Split each recording from step zero into non-overlapping 16-step clips.
Right-pad short tails, never score padding. Shuffle active clips and
post-goal clips separately within each mission. Distribute them across
the same update slots for every arm, with at least one active clip per
mission per slot. Use the smaller of the shortest active stream length
and the longest full stream length divided by three (rounded up). Each
label is seen once per epoch per applicable arm. Average cross-entropy
over included labels within each mission, then give missions equal weight.
Keep AdamW and six epochs over all data so far in each correction round.

Train corrected single, shared and three separate controls for each
seed (17 primary, 29 and 43). Also fit an unmasked three-head control per
seed with identical clips, updates and recordings, scoring all real labels.
Its paired difference isolates the masking change. It is descriptive.
Comparisons with the earlier experiment involve different worlds and clips.

## Decision fixed in advance

Freeze the source, archived baseline and 18 checkpoints before evaluation.
Play 60 IDs × three objectives per policy. Retain the original manager,
teacher, seeded random, random-score and archived v2 controls. Preserve the
two attempts, 150 steps per attempt, 400 actions and 600 seconds. Each
corrected shared seed must reach 36/60 **and** beat random by at least 18
per objective with zero budget breaches. It must beat archived v2, the
paired single and randomized scores overall. Ties fail. Report paired gains
and losses, recoveries, falls, first attempts and missed first flags.

The original full-trace macro AUC gate stays (mean gap no worse than −0.02
per objective against separate controls). Also report active-only scores
from those same predictions as a diagnostic. Keep the one-thread median
three-output timing limit of 70% of three separate networks. Report the
routed read against v2. No best-seed selection, retests or changes to gates.
Keep reports and weights private. No progression on failure.
