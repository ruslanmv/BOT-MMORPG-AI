# Battlesnake — first task: win 1-vs-1 duels (written before any test, 2026-12-19)

Local only: the official engine (`battlesnake play`, see `docs/battlesnake-feasibility.md`) and
our snakes on 127.0.0.1. No public arena.

## Players
| Snake | What it does |
|---|---|
| `random` | any move |
| `safe` | any move that does not hit a wall or a body right now |
| `planner` | ours: avoids walls/bodies and risky head-to-heads, prefers the move with the most room (flood fill), goes for food when hungry or shorter than the rival |

## Games
Standard rules, 11×11 board, 1 vs 1, 500 ms timeout. Each seed is one game; snake order
alternates with the seed (even: planner first) so neither side gets the first spot every time.
**Score:** win = 1, draw = 0.5, loss = 0.

## Splits
Design seeds 1-200 (build and tune `planner`). **Final test seeds 10001-10200, run once**, after
the planner is frozen (file hash written here before the test).

## Pass rule (pre-declared)
On the 200 final games against `safe`: planner score **≥ 0.70**. And on 200 final games against
`random`: score **≥ 0.90**.

## Before the final test (2026-12-19)
Design seeds 1-200: planner vs safe **0.98** (195 wins, 2 draws), vs random **1.00** (200/200).
No tuning was needed. Frozen: `devtools/battlesnake/snakes.py` sha256 prefix `8fc0af75e33ed4d5`;
runner `devtools/battlesnake/duel.py`.

## Result (2026-12-19): PASS
Final test, seeds 10001-10200, run once (snake file hash unchanged, `8fc0af75e33ed4d5`):

| Opponent | Games | Planner score | Wins | Rule |
|---|---|---|---|---|
| safe | 200 | **0.97** | 194 | ≥ 0.70 ✅ |
| random | 200 | **1.00** | 200 | ≥ 0.90 ✅ |

Honest scope: these are simple local baselines, not the public arena's strong snakes. Next
(new rule first): duels against stronger open-source snakes, 4-snake free-for-all, and, with the
owner's OK, a public arena entry. Data: `docs/battlesnake-results/`.

## Online (owner's OK, 2026-12-20)
The planner snake is hosted for free as a Hugging Face Space (`devtools/battlesnake/space/`:
`snakes.py planner` in a Docker image, listening on port 7860 with `BIND=0.0.0.0`; the move
code is the tested one, only the bind address is new). To enter the public arena the owner
adds the Space's URL as a Battlesnake in their own play.battlesnake.com account.

**Deployed 2026-12-20:** https://ruslanmv-botmmo-battlesnake.hf.space (Space
`ruslanmv/botmmo-battlesnake`, free `cpu-basic` hardware, $0). Checked: `GET /` returns the
snake info and `POST /move` returns a move. Arena entry: the owner adds this URL in their
play.battlesnake.com account (Create Battlesnake → URL), then picks a game mode (an account
login can't be done from here).
