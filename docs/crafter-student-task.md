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
