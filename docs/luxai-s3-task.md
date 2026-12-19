# Lux AI Season 3 — relic bot (written before any bot was built, 2026-12-19)

**Why this game:** Lux AI is a strategy game made for AI agents (Kaggle / NeurIPS 2024
competition, bots are the whole point). Official engine `luxai-s3` 0.2.1 from PyPI (Apache-2.0),
run locally here; nothing goes online.

## Setup (checked)
- `uv venv .dev-data/sims/venv-lux && uv pip install luxai-s3 six` (JAX on CPU, ~900 MB).
- A game = 5 matches of 100 steps on a 24 × 24 map; each team has up to 16 units. Units score a
  point per step on hidden tiles near relic nodes; the team with more points wins the match, the
  team that wins more matches wins the game. Game rules (move cost, sensor range, …) are drawn at
  random per seed. One game takes ~2-3 s on CPU.
- Runner: `devtools/lux/duel.py` plays both bots in-process with the official environment
  (`LuxAIS3GymEnv`), each bot sees only its own team's observation.

## Bots
| Bot | What it does |
|---|---|
| `random` | every unit moves in a random direction |
| `seeker` | baseline, like the official starter kit: every unit walks to the nearest relic it has seen, else explores toward a random spot |
| `planner` | ours (built on the design seeds only) |

## Splits
- Design seeds **1-50** (build and tune `planner`).
- **Final test seeds 5001-5050, run once**, each seed played twice with the sides swapped
  (100 games per opponent), after `planner` is frozen (its sha256 written here first).

## Pass rule (pre-declared)
`planner` wins **≥ 70 %** of the final games against `seeker` **and ≥ 95 %** against `random`
(a game is won by winning more of its 5 matches; there are no draws in a 5-match game).

## Design progress (seeds 1-50 only; no final seed played) — 2026-12-19
| Version | vs seeker | vs random | What changed |
|---|---|---|---|
| v1 | 9 / 20 (seeds 1-10) | 15 / 20 | Learned scoring tiles from the point change, but credited the tiles units stood on one step earlier |
| v2 | **98 / 100** | **100 / 100** | The engine scores the tiles units stand on *after* the move: learning now uses the current tiles (each tile once, units with negative energy excluded) |

## Frozen before the final test
`devtools/lux/bots.py` (all three bots), sha256 `c22e90fb533a00de…` (after ruff formatting only; design seeds 1-5 re-checked identical).

## Final result (2026-12-19): **PASS**
Seeds 5001-5050, each played twice with sides swapped, run once; `bots.py` hash unchanged after
the run (`c22e90fb533a00de…`).

| Opponent | planner wins | Rule |
|---|---|---|
| seeker (starter-kit style) | **99 / 100** | ≥ 70 % |
| random | **100 / 100** | ≥ 95 % |

What makes it work: it remembers relics and their mirror images, works out which tiles score from
the team's point changes, parks one unit per scoring tile and sends the rest to explore unseen
tiles. Limits: both opponents are simple; a real Lux AI entry would also need fighting (sap) and
energy management. Entering the online Kaggle/Lux competition needs the owner's OK.
Data: `docs/luxai-results/`.
