# Can an offline script teach a player to choose its own actions?

## Practice plan, set before training

Use stock Crafter 1.8.3 on CPU. Keep the published pickaxe player and
its evaluation untouched. Train a separate conditional softmax model
to score seven actions. Allow the same 64×64 RGB, the current wood count,
earlier actions, a local visit map and geometry calculated from the frozen
visual classifier. No simulator truth, teacher calls, scripted recipe,
world number, lookup of recorded actions or fallback in the student.

- Record all 32 training worlds again with pre-action wood. Check against
  the original recording when available. Keep failed attempts.
- Fit action weights on worlds 12501–12524. Check agreement on 12525–12532
  both pooled and averaged by world. These worlds also trained the shared
  terrain classifier. They only diagnose action imitation.
- Develop on 16501–16504. Freeze the student, shared visual weights and
  evaluation code by SHA-256 before the separate one-time comparison.
- Use practice worlds 17501–17520 once, paired by copying the initial
  environment with its random state. Compare student, original hybrid
  teacher, blind gatherer with recipe and uniform random from the original
  evaluator. Each has 300 actions to make a wooden pickaxe while alive.
  Record deaths, successes, median successful steps and mean steps with
  every failure charged 300. Keep all worlds, including failures.
- The student passes this **practice** check if it succeeds at least 16/20,
  finishes within two successes of the teacher or better, and beats the
  better of blind and random by at least two successes. Report ties
  plainly. This cannot promote a model, establish cross-game transfer or
  replace the original player's independent release checks.

Do not run the published player's validation, final or demo worlds here.

## Freeze

The fixed student SHA-256 is
`c31a56b6f07f5c1439372717ca9df7c9c73c2456de7a47a0e410bcfd29bb1b4f`.
[All hashes](../devtools/crafter/student_freeze.json) include the evaluator,
trainer and both controllers. The first design got 4/4 but took 152 turns
on world 16501. Using relative tree distance and separating frontier
features from tree features brought the four-world mean from 49.25 to
13 actions (4/4 again). The action model fit 626 of 636 decisions and
matched 286 of 291 on the eight other recordings (98.46% mean per world).

The fresh recordings contain 927 decisions, including one failed run.
Every initial picture matched the earlier 942-decision capture. Later
pictures differed in seven worlds and the actions diverged on 12520
and 12528. Use each new episode's own pre-action wood. Never splice in
observations from a separate recording of the same seed.

## Practice results

All 80 trials counted. The model passed its practice rule.

| Player | Pickaxes | Deaths | Median moves on wins | Mean moves including failures |
|---|---:|---:|---:|---:|
| Action student | 19/20 | 1 | 14 | 28.95 |
| Original hybrid teacher | 19/20 | 1 | 14 | 29.00 |
| Blind gatherer | 13/20 | 7 | 94 | 164.70 |
| Uniform random | 0/20 | 20 | — | 300.00 |

Both student and teacher died in world 17516. The student died at move 169.
Twenty worlds give a rough estimate for one recipe. The tie says little
about longer survival. The winning model has 37 learned action weights
plus the 63 frozen terrain weights. For each move the code calculates
distances and visit history on the visible tiles. For each interaction
it encodes the current inventory, recent spending and facing tile. The
model scores all seven rows and picks the highest. The teacher never
chooses a move during student play. This is imitation learning with
engineered inputs. There is no transformer or online learning.

On a separate demo world (18501) the local preview made the pickaxe in
44 moves with the teacher disabled. The test used the real launcher UI
in Chromium, a bridge to the ModelHub FastAPI app and an SDL dummy display
on Linux. The initial Stop request timed out during map generation under
load. A cancellable startup now detaches the window and controls from
one pending map. Two Stop requests during startup returned in 57 and
29 milliseconds on this host. Between them a restart finished in 44
moves. The background computation may finish after Stop. The app can
reuse this one untouched start state on restart.

This preview requires a prepared test build. The Windows installer and a
clean public ModelHub download still need testing. For handoff use the
[shared commands](student-factory.md). Keep the two existing public cuts
and standalone release separate from this private review.
