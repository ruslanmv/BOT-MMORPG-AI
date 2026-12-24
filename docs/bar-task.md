# Beyond All Reason: our tuned BARb profile vs default BARb (draft rule, 2026-12-24)

Beyond All Reason (BAR, free and open source, Recoil engine, GPL; official site https://www.beyondallreason.info/)
runs on the owner's Windows PC with graphics (installed on E:, owner 2026-12-24). Matches are **local offline
skirmishes, AI against AI; we only spectate. Nothing goes online and no account is used.**

## Our bot

BAR ships BARb (BARbarIAn, a CircuitAI build), a native skirmish AI that reads its behaviour from JSON config files and
AngelScript scripts in a *profile* folder (`AI/Skirmish/BARb/stable/{config,script}/<profile>/`; the script option
`profile` picks it). **Our bot is a new profile `botmmo`**: a copy of BARb's `dev` profile whose settings we tune
(economy, factory, behaviour, build chain, response). It uses only BAR's official AI interface; no memory reading.

## Harness (`devtools/bar/`)

`bar_match.py` writes the start script (fixed RNG seed, fixed start positions, both AIs, profiles, our mod option
`botmmo=1`), runs BAR in a small window with our widget (`widgets/botmmo_fast_match.lua`: game speed 10-20x, logs
the winning ally team, quits) and writes one JSON line per match; BAR saves each match as a replay (`.sdfz`) for
filming at normal speed. Measured 2026-12-24: BARb vs SimpleAI, Red Comet Remake 1.8, seed 1: BARb won at 11.5
game-minutes in 75 s real time (20x).

## Rule (written before any tuning; to be confirmed by the command center)

- Opponent: default BARb (no profile option), same side (Armada) for both teams.
- Design (tuning) maps: Red Comet Remake 1.8 plus the design maps listed in the progress log; seeds 1-99.
  Every design result is played with sides swapped (`--swap`), so a start position cannot decide.
- Baseline first: default BARb vs default BARb, 10 seeds swapped (20 games), to measure how even the setup is.
- Freeze: the sha256 of every file in the `botmmo` profile folders is written here before the final.
- Final (run once): 2 maps never used in design, seeds 101-110, sides swapped = 40 games vs default BARb.
- **PASS if `botmmo` wins at least 24 of 40 (60 %).** A fail is recorded as a fail.

## Progress log

- 2026-12-24: BAR installed (E:), game `Beyond All Reason test-32347-d46b6e9`, engine Recoil 2026.09.03, map Red
  Comet Remake 1.8 downloaded with BAR's own pr-downloader. Harness works (10x and 20x). Rule drafted.
- 2026-12-24 baseline (rule step 1): default BARb vs default BARb, Red Comet Remake 1.8, seeds 1-10 with sides
  swapped = 20 games: team 0 won 10, team 1 won 10, all finished (game length 21-99 min, mean 44.8; 98.6 real
  minutes at 20x). The setup is even. Results: E:/botmmo-results/bar/baseline-mirror-redcomet.jsonl (replays kept).
  The harness's first a_won column was wrong for mirror matches (equal names); fixed to judge by team number.
- 2026-12-24 08:54 UTC: command center CONFIRMED the rule, with: label it honestly as "a tuned BARb profile (ours) vs
  default BARb" (controller kind hybrid); baseline mirror on every design map before tuning. Design maps: Red Comet
  Remake 1.8, Comet Catcher Redux, Altair Crossing. Final maps (once, after freezing the profile hashes): Supreme
  Isthmus and All That Glitters, seeds 101-110, sides swapped = 40 games, PASS >= 24/40. After a pass: 60 s evidence
  capture (1080p30, cursor hidden), upload_capture --game bar.
- 2026-12-24: maps downloaded with BAR's pr-downloader under their exact names: "Comet Catcher Redux",
  "Altair_Crossing_V4.1", "Supreme Isthmus v1.8", "All That Glitters v2.2" (the unversioned names fail).
- 2026-12-24: bar_match.py --window-pos X,Y moves the engine window (the engine ignores WindowPosX/Y) so BAR matches
  can run while another game is filmed. Baseline mirrors on Comet Catcher Redux and Altair Crossing started.
- 2026-12-24: default BARb loads the GAME's "hard" profile (LuaRules/Configs/BARb/stable, inside the game package), not
  the engine's "dev" (attack quota 60 vs 30, raid [6, 150] vs [9, 420]). Tuning therefore starts from a copy of the
  game's hard profile ("game-hard", extracted from the rapid pool), never from dev.
- Tuning round 1 (written before it runs): Red Comet Remake 1.8, seeds 1-5, sides swapped = 10 games per profile vs
  default BARb. Control "game-hard" (no change; must come out about even). Candidates, one change each vs hard:
  c1 quota.attack 40 (attack earlier), c2 quota.attack 90 (attack later), c3 retreat.fighter [0.35, 1.0] (fight
  longer), c4 economy.buildpower 1.5. A candidate goes on only with clearly more than half; noisy 10-game screens are
  re-checked on the other design maps before anything is frozen. devtools/bar/tune_round.sh.
- 2026-12-24 baselines on the other design maps (default BARb vs default BARb, seeds 1-10, sides swapped, 20x):
  Comet Catcher Redux: side A won 10/20, the first start position won 14/20, mean game 54.8 min;
  Altair_Crossing_V4.1: side A won 9/20, first start position 15/20, mean 26.1 min. The mirrors are even; the start
  position matters on these two maps, so every tuning and final game swaps sides
  (docs/bar-results/baseline-mirror-{cometcatcher,altair}.jsonl).
- 2026-12-24: first start of round 1 thrown away: a profile that is not inside the game package is compiled from the
  engine folder, whose shared scripts (common.as, unit.as, ...) are older than the game's ("No matching symbol
  'Side::LEGION'"); the AI did nothing and "lost" in 8 s. extract_game_profiles.py now installs the game's shared
  scripts as script/game-common and rewires the profile's includes; bar_match.py marks a compile error as an error,
  never a result. Check: game-hard played a full 56.8-min game. Round 1 restarted with the same plan.
- 2026-12-24 round 1 result (Red Comet, seeds 1-5 swapped, 10 games each vs default BARb): control game-hard 8/10,
  c1 attack earlier 4/10, c2 attack later 8/10, c3 fight longer 5/10, c4 more build power 5/10
  (docs/bar-results/tune-r1/). No candidate beat the control. The control itself came out 8/10, not "about even":
  either chance (8/10 happens about 1 time in 9 for an even pair) or a real gap between our engine-folder copy of hard
  and the game's own hard. Checked: each candidate loads its own config folder (profile=<name> in the start script,
  quota.attack 90 in c2); the "hard AngelScript Rules!" log line is text copied into every profile, not proof of which
  one ran. Decision written before round 2: c1, c3 and c4 are dropped.
- Round 2 (written before it runs): control game-hard and c2 on the other design maps, Comet Catcher Redux and
  Altair_Crossing_V4.1, seeds 1-5 swapped (10 games each per map). If the control stays clearly above half on both, the
  copy itself differs from default BARb and every later comparison is made against the control, not against 50%.
  c2 goes on only if it beats the control over all three maps together.
- 2026-12-24 round 2 result (seeds 1-5 swapped vs default BARb): Comet Catcher Redux control 5/9, c2 3/9; Altair
  control 7/10, c2 5/10. One game per profile on Comet Catcher hit the 1500 s wall-clock cap (mean game there is
  ~55 game-minutes) and is recorded as an error, not a result. Over all three design maps: control 20/29, c2 16/29.
  Decision by the rule written before round 2: c2 is dropped (it does not beat the control). The control is not
  "clearly above half on both" new maps (5/9 and 7/10), so no conclusion that the engine-folder copy differs from
  default BARb; it stays the yardstick. No candidate has beaten the control yet: the next round needs new ideas (the
  four single-setting changes tried so far are all rejected). Comet Catcher games need a longer cap (2400 s) next
  time (docs/bar-results/tune-r2/).
- Honest scores (`honest_score.py`, 2026-12-24) on rounds 1+2 pooled: control 20/29 (95 % range 51-83 %), c2 16/29
  (38-72 %); chance they have the same win rate 42 %, so the gap is luck either way; both are INCOMPLETE because one
  Comet Catcher game each timed out.
- 2026-12-24: matches can run in parallel: `bar_match.py --slot` (own write folder per run) and
  `devtools/bar/tune_parallel.py --parallel N`. Check: two BARb-vs-SimpleAI matches at once on Red Comet, both
  finished with their own winner (263 s real time each). The old one-at-a-time wait in `tune_round.sh` is only needed
  without slots.

- Round 3 (written 2026-12-24 before it runs; levers not tried before, one change each vs the control game-hard):
  r3a quota.thr_mod.attack [0.8, 1.0] (choose targets more carefully; BARb's own notes call 0.8-1.0 a good range),
  r3b quota.thr_mod.defence [0.6, 0.8] (bigger groups when defending), r3c quota.raid [4.0, 100.0] (smaller, earlier
  raids). Games: Red Comet Remake 1.8 and Altair_Crossing_V4.1, seeds 1-5, sides swapped = 20 games per profile vs
  default BARb, control included, run in parallel slots (`tune_parallel.py --parallel 4`). A candidate goes on to a
  Comet Catcher check only if, over the 20 games, it wins at least 13 AND more than the control, and its score is
  COMPLETE (`honest_score.py`). Otherwise it is dropped and recorded.
- 2026-12-24 round 3 result (Red Comet + Altair, seeds 1-5 swapped, 4 profiles in parallel slots vs default BARb):
  control game-hard 8/20 (Red Comet 3/10, Altair 5/10); r3a careful targets 8/20 (4/10, 4/10); r3b bigger defence
  7/20 (4/10, 3/10); r3c early raids 10/19 + 1 error (5/9, 5/10). Decision by the rule written before the round: no
  candidate reaches 13/20, and r3c's score is INCOMPLETE (one Red Comet game hit the 1500 s cap: with 4 matches at once
  each runs far slower than 20x; that game had reached only ~10 game-minutes). All three are dropped. Seven
  single-setting changes have now been rejected (c1-c4, r3a-r3c); none beats the unchanged copy of hard. Lesson: with
  `--parallel 4`, give `--timeout 3000`. Next BAR work needs a bigger change than one setting (e.g. a different build
  or factory plan), designed with the command center (docs/bar-results/tune-r3/).
