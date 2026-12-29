# Google Research Football: can our AI beat the built-in team? (rule written 2026-12-20, before any match)

**Game:** Google Research Football 2.10.2 (Apache-2.0, free; a full 3D football game made for AI
research), built here from source (`devtools/gfootball/setup.sh`): a 90-minute match (3,000 steps)
takes about 18 s without graphics; with 3D graphics at 1280x720 about 7 steps/s (CPU only).

**Our side:** `devtools/gfootball/agent.py`, a hand-written controller (no learning) that
controls our currently active player from the game's raw state (ball, players, who owns the
ball); the game moves our other players, as in a normal single-player match.
**Opponent:** the game's own built-in AI. Two levels: `11_vs_11_easy_stochastic` (easy) and
`11_vs_11_stochastic` (medium). Baselines: random actions and "do nothing".

**Design (tuning allowed):** engine seeds 1-200, any number of matches.
**Final (once, controller frozen first: sha256 of agent.py written here and committed):**
engine seeds 5001-5020 against each level (40 full matches).

**PASS if both hold:**
1. vs **easy**: we win at least **14 of 20** matches (70 %).
2. vs **medium**: our total goal difference over the 20 matches is **above 0**.

A draw is not a win. Anything less is a FAIL, written down as such.

## Design results (2026-12-20)

| Version | Level | Matches | Won-drawn-lost | Goals ours : theirs |
|---|---|---|---|---|
| v1 | easy | 20 | 9-5-6 | 30 : 14 |
| v1 | medium | 20 | 4-7-9 | 16 : 23 |
| v2 | easy | 20 | 4-7-9 | 13 : 21 |
| v2 | medium | 20 | 1-5-14 | 13 : 39 |
| v3 | easy | 20 | 8-6-6 | 28 : 16 |
| v3 | medium | 20 | 4-7-9 | 15 : 22 |

Baselines vs easy (10 matches each): random 0-0-10 (0 : 25), do nothing 0-6-4 (0 : 6).

- v1: run at goal, shoot near the box, pass when blocked, chase the ball, slide-tackle next to the ball carrier.
- v2 (v1 + no slides, goal-side defending, set pieces, wider shooting, pass when pressed): much worse. Goal-side defending let the AI run at us.
- v3 (v1 + set pieces only): no better than v1.
- v4 (v1 + game's dribble move under pressure + shoot only from central angles): **0-0-20 vs easy (1 : 38)**.
  The dribble action is "sticky" (stays on until released) and our player crawled; a bug in the idea, kept as a lesson.
- v5 (v1 + high ball forward when pressed in our own half): 6-4-10 vs easy (27 : 31), 1-5-14 vs medium. Worse.

| v4 | easy | 20 | 0-0-20 | 1 : 38 |
| v4 | medium | 20 | 0-2-18 | 2 : 52 |
| v5 | easy | 20 | 6-4-10 | 27 : 31 |
| v5 | medium | 20 | 1-5-14 | 7 : 37 |

**Paused after 5 versions (2026-12-20).** Best so far: v1 (45% wins vs easy, -7 goals vs medium). The rule needs 70% and a positive goal difference, so **no final yet**; seeds 5001-5020 are unused. Next ideas: keep the ball longer (dribble away from pressure), shoot from wider angles only when the keeper is out, and use the off-ball runs of teammates for through passes.

**Next step if we come back:** hand-written rules plateau around 45% vs easy. The next real step is learning:
imitation of v1 plus self-play or PPO on the `simple115v2` features (CPU is enough for small runs, about 166
steps/s per core), then the same honest final on seeds 5001-5020.

## Screen models (model factory, 2026-12-20)

Recorded with `devtools/sim_games/gfb_run.py` (our v1 controller vs the built-in AI): train matches seeds 1-8
(2,258 frames), fresh test matches seeds 1001-1003 (863 frames, never seen). Labels from the game state.

| Model | Gate | Fresh test (3 new matches) | Decision |
|---|---|---|---|
| **Where is the ball?** (defence / midfield / attack) | accepted (90.7 %) | **744/863 (86 %)**, macro-F1 0.86, guessing 0.19 | ✅ published `ruslanmv/autoteach-gfootball-ball` (🧪 Test world) |
| Who has the ball? (ours / theirs / loose) v1 | accepted (macro-F1 0.32) | 416/863 (48 %), macro-F1 0.334 vs bar 0.329 (guess 0.229 + 0.10); "theirs" F1 0.06 | ❌ not published: clears the bar by 0.005 and almost never spots the other team in possession |
| Who has the ball? v2 (centre crop) | rejected (0.286 < baseline + 0.10 and < v1) | not run | ❌ kept v1; the crop removed context |

Next idea for possession: higher resolution or the mini-map region as a second input (the ball and players
show as dots there), then the same fresh test.

## Clean presentation capture for the tutorial (2026-12-20)

`bot-mmorpg-ai-videos/presentation/autoteach-gfootball-ball.{mp4,json,events.jsonl}`: a new match (engine seed 2001),
1280x720, 1,800 frames at 30 fps in real time, no overlay. The engine ran 20 ms steps and every frame is the real
rendered step nearest its 1/30 s slot (at most 10 ms off; no interpolated frames). The approved model was run on
every frame: 1,619 of 1,715 scored frames right (frames outside normal play are not scored; consecutive frames are
correlated, so this is not the model card's score). Passed AI Video Studio's `check-presentation`
(150 distinct frames per 5 s, 135 required). Made with `devtools/showcase/gfb_clean_record.py` (stage 1, gfootball
venv) + `gfb_clean_finish.py` (stage 2).

## Second try as a player (restarted 2026-12-29)

The goal is a 🎮 Runnable player. **The rule at the top of this page does not change:** at least 14 wins of 20 against
easy, and a goal difference above 0 over 20 matches against medium, played once on seeds 5001-5020 (still never used).

- Kind of player: `scripted` (our own rules, no learning). Automatic tuning only changes the numbers in the rules.
- Practice seeds: 1-200 for tuning, as before. Seeds 201-400 are new and only used to choose between versions.
- `practice.py` plays many practice matches at once and refuses the final seeds.
- The final starts only when the frozen player has passed both parts on seeds 201-400 with room to spare.

### Practice log (2026-12-29, practice seeds only)

`practice.py`, our player vs the built-in team. W-D-L and goals.

| Player | Seeds | vs easy | vs medium |
|---|---|---|---|
| v6 (looks ahead before each move) | 41-56 | 9-5-2 (14:4) | 3-5-8 (3:8) |
| v6, less passing (pass_bias -1) | 41-56 | 9-6-1 (19:4) | 8-3-5 (15:9) |
| v6, less passing, shoots from further (shot_d 0.36) | 41-56 | 12-3-1 (21:4) | 4-8-4 (9:9) |
| v6, less fear of opponents (danger 1.5) | 41-56 | 14-1-1 (34:6) | 7-5-4 (23:15) |
| v6, slides when near the ball carrier | 41-56 | 5-5-6 (9:9) | 3-4-9 (8:16) |
| v6, pass_bias -1, shot_d 0.36 | 57-80 | 16-6-2 (27:2) | 10-7-7 (15:13) |
| v7 (keeps the dribbled ball), same numbers | 57-80 | 18-6-0 (30:0) | 8-10-6 (16:10) |
| v6, danger 1.5 | 57-80 | 23-1-0 (74:2) | 15-6-3 (36:15) |
| v6, danger 1.5, shot_d 0.36 | 57-80 | 22-1-1 (70:3) | 15-4-5 (50:23) |
| v6, danger 0.8, shot_d 0.36 | 57-80 | **24-0-0 (124:2)** | 18-3-3 (45:14) |
| v7, danger 1.5, shot_d 0.36 | 57-80 | 22-2-0 (69:5) | 15-4-5 (36:17) |

What it shows: the old player was too careful. Running at goal and shooting from a bit further out beats the built-in
team; sliding tackles give away free kicks. v7's dribble fix did not help, so v6 stays (simpler).
| v6, danger 0.8, shot_d 0.36 | 81-104 | — | 21-1-2 (58:13) |
| v6, danger 0.4, shot_d 0.36 | 81-104 | — | 17-6-1 (53:14) |
| v6, danger 0.0, shot_d 0.36 | 81-104 | — | 18-6-0 (55:15) |
| v7, danger 0.4, shot_d 0.36 | 81-104 | — | 19-2-3 (52:14) |

Chosen: **v6 with danger 0.8, shot_d 0.36, shot_y 0.25, pass_bias -0.5** (best on both levels), written into `P` in
`devtools/gfootball/agent_v6.py`.

### Check on unused practice seeds 201-240 (before the freeze)

| Player | vs easy (40) | vs medium (40) |
|---|---|---|
| v6 frozen | 39-0-1 (167:6) | 32-6-2 (101:29) |

### Freeze (2026-12-29, before the final)

Files the final runs (sha256):
- `devtools/gfootball/agent_v6.py` `69dda4785b9fa9a9fbd73c43467282affdc2dfbd4fd14e3689456bd77d2135f8`
- `devtools/gfootball/agent.py` (action names and helpers) `0697dacddbdfeca20fc286919d87a636bf26c1793d7a69777e79891d8d51a4bd`
- `devtools/gfootball/duel.py` (the match runner) `59cb1450ee82199f4c0d4267ebbb5b31219ba05a3122bcdfb04d17751955c940`

Final command (once): `duel.py --agent agent_v6 --level easy --seeds 5001-5020` and the same with `--level medium`,
saved to `docs/gfootball-results/final-{easy,medium}.jsonl`.

## Final result (2026-12-29, played once): PASS

Seeds 5001-5020, frozen v6 (hashes checked again after the run: unchanged).

| Level | Rule | Result | |
|---|---|---|---|
| easy | ≥ 14 wins of 20 | **20 won, 0 drawn, 0 lost** (goals 109 : 7) | ✅ |
| medium | goal difference > 0 | **+27** (12 won, 6 drawn, 2 lost; goals 36 : 9) | ✅ |

Saved games: `docs/gfootball-results/final-easy.jsonl`, `final-medium.jsonl` (one match per line). Baselines vs easy
from the first try: random 0-0-10 (0 : 25), do nothing 0-6-4 (0 : 6); the old v1 won 9 of 20.
Honest notes: the player is `scripted` (our own rules, no learning; numbers chosen by hand on practice seeds). It
controls the active player only; the game moves our other ten players, as in a normal single-player match. Hard level
was not part of the rule and was not tested.

## Evidence video (2026-12-29)

`devtools/gfootball/film_final.py`: final match 5001 vs easy, replayed **without graphics** (repeatable: it ends 6:2
like the saved game; checked twice) and drawn from the engine's own positions on a top-down pitch, 55 s around three
goals. A replay **with 3D graphics** is not repeatable (seed 5001 ended 3:2), so a 3D video can only show a new match;
that is left to the Studio's presentation capture.
