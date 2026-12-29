# Football measurements for docs/autonomy-math.md: questions and rules, written before the runs (2026-12-29)

Script: `devtools/autonomy_math/football_lab.py`. Practice seeds only (601 and up); no final seed of any task is touched.
A pilot on seeds 601, 621-623 and 700 only checked the script; it does not count.

1. **Is the game deterministic?** From a saved state, the same actions must give the same goal at the same step and 0 m drift, every time.
2. **Is blind replay enough?** 6 s before a goal of v6 (easy, seeds 641-656) our player runs half a second in a wrong direction. Then the recorded
   keys are replayed blindly (`replay`), or v6 looks and decides again (`look`). Counted: is there still a goal by at most 4 s after the old one?
   Expected from the theory: `look` keeps clearly more goals than `replay`.
3. **Does planning with the exact simulator beat the same player without planning?** Medium, seeds 661-668, each seed once per mode, every 15 steps, 60 steps
   ahead. `fair` tries with new dice (2 per option), `oracle` with the real dice (an upper bound, not a player).
   Counted: goal difference per match against `base` on the same seeds. "Better" is only said if the mean difference is above 0 and a sign-flip
   test over the seeds gives p < 0.05. Eight matches are few: a miss means "not shown", not "useless".

4. **Does built-in physics need less data?** (written before the run) Task: where is the ball in 1 s, from positions and speeds of the ball and all players?
   Training: matches of v6 on seeds 701-708, examples 0.5 s apart; exam: seeds 709-712, never trained on. Same small network (2 x 64) and same training
   everywhere, 5 random draws per size (50 to 3,000 examples). Four players: `all` learns the place itself; `rest` learns only what is left after a fixed law (speed
   goes on, slowed by one friction number fitted on the training examples); `mirror` = `all` plus every example mirrored across the pitch; `rest+mirror` = both.
   `law` = the fixed law alone. Counted: mean error in metres. Question: how many examples does `all` need to be as good as `rest` with 200?

## Results in short (2026-12-29)

| # | Result |
|---|---|
| 1 | Exactly deterministic: 65 of 65 goals again at the same step, 0 m off |
| 2 | Not clear: 31 of 65 goals kept when looking, 27 with blind replay. Ball off by 0.4 m after 1 s, 3.7 m after 3 s, 6.2 m after 5 s (median) |
| 3 | Better: 70:0 goals against 18:3 without planning (8 of 8 seeds, p = 0.004); knowing the dice 117:0 |
| 4 | Yes: law + rest with 50 examples 4.1 m off, learning everything with 3,000 4.8 m, so more than 15 times the examples would be needed to match `rest` with 200 |

Only this summary is kept here. All raw rows are in the private dataset `ruslanmv/bot-mmorpg-ai-backups`, folder `repo-archive/docs/autonomy-math-results/`.
