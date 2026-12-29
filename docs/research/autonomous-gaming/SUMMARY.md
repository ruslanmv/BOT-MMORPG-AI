# Autonomous gaming research: where we stand (read this first)

Last updated 2026-12-29 by the PC session. One page; the details are in LOG.md and the linked documents.

## What we know
- **The goal is solvable in our narrowed form** (walk, explore, survive, simple tasks in open worlds with a static map and a minimap):
  determinism + minimap + locality turn the hard POMDP into online graph exploration. General game playing is not solvable. (math/)
- **Seeing walls straight ahead works in Genshin**: the deployed way eyes found 93 % of stuck moments at 8.5 % false alarms on fresh test
  areas (may have seen those areas in training); the owner's check passed 44/50 closed, 49/50 open.
- **Transfer between games is real**: a Luanti-trained wall network reached AUC 0.90 on Genshin with no Genshin data; OpenAI's VPT
  (Minecraft) as frozen eyes reached AUC 0.93 vs 0.85 untrained.
- **Big pre-trained models beat our small ones on small data**: our small walker learned nothing useful from 2 GB of BASALT; VPT did better
  with no training of ours.

## What failed (do not repeat without a new idea)
- Copying the explorer's camera turns from the picture alone (the teacher decides from its map).
- A physical TARGET (time to contact) instead of yes/no, with the same labels and pixel input: no gain.
- Looming (picture growth) without removing the camera's own turn: worse than chance.
- Evaluations with the area taken from a run's last log line (wrong after teleports) or thresholds set on training data.

## Biggest open problems
1. Repeated failures at the same rock (188 incidents): exact memory of failed (place, direction) tries — predicted to fix most of it.
2. Cliffs: no real fall examples yet; edge eyes not passed.
3. Too few independent test examples: one split, ~90 stuck pictures; needs several splits and confidence intervals.
4. The side check of the way eyes (no human labelling any more).

## Next most valuable experiments
- Failed-try memory in the explorer (BOT session), measured as repeated failures per hour.
- VPT backbone, lightly fine-tuned, for the Genshin wall eyes (PC), with several area splits.
- Looming with the camera's turn subtracted (PC), as a zero-parameter early warning.

## History by month
- 2026-12: first datasets and students, wall eyes checks, ChatGPT review and fixes, BASALT/VPT, mathematics, physics test 1 (LOG.md).
