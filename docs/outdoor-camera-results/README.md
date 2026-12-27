# Camera looks where she walks: old against new, 20 practice walks

Independent comparison by the Studio session of BOT's `feature/keep-running` at 32325d2. Pretend worlds only, not the game.

**Rule, written 2026-12-27 before any of these worlds was walked.** Areas 601-620, 120 seconds each, the same areas for both. Old: `still_camera=True`. New: as built.
Each once; a crash counts as a lost run. The new one is better if all hold:
1. it ends early because the place is lost in no more walks than the old one, and in at most 1 of 20,
2. new squares a minute: at least 90 % of the old one's, over all 20 walks,
3. the place at the end is right: at most 2 map pixels off in the middle walk and never more than 5,
4. the camera looks where she walks (within 30 degrees) at least 70 % of the walking time.

Blur, hits and enemies are not in the practice world, so this says nothing about them.
