# Robocode Tank Royale — 1-vs-1 tank bot (written before our bot was built, 2026-12-19)

**Why this game:** Robocode Tank Royale is a programming game where people write tank bots (bots
are the whole point; Apache-2.0). Official jars 1.6.0 from Maven Central: the runner (with the
embedded server and booter) and the Java bot API. Battles run locally and headless; nothing goes
online.

## Setup (checked)
- `devtools/robocode/fetch_lib.sh` downloads the jars into `devtools/robocode/lib/` and compiles: `robocode-tankroyale-runner.jar`, `robocode-tankroyale-bot-api.jar`
  (download from `repo1.maven.org/maven2/dev/robocode/tankroyale/…/1.6.0/`; Maven sometimes answers 429, retry).
- Bots live in `devtools/robocode/bots/<Name>/` (`<Name>.json`, `<Name>.sh`, `<Name>.java`).
- `devtools/robocode/Bench.java`: 1-vs-1 battles with the official runner, standard 800 × 600
  arena, as fast as possible; one JSON line per battle. ~2 s per round on CPU.

## Bots
| Bot | What it does |
|---|---|
| `Spinner` | baseline like the classic SpinBot: drives in circles, fires (power 3) at whatever it scans |
| `Walls` | baseline like the classic Walls bot: drives along the walls, gun facing inward, fires (power 2) when it scans |
| `Hunter` | ours (built on design battles only) |

Both baselines were written before `Hunter` and are not changed afterwards.

## Splits and pass rule (pre-declared)
- A battle = **10 rounds**; the winner is the bot with the higher total score. Start positions are
  random each round (the runner has no seed option), so every battle is new data.
- Design: up to **20 battles per baseline** per bot version (build and tune `Hunter`).
- **Final test, run once** after `Hunter` is frozen (sha256 of `Hunter.java` written here first):
  **30 new battles against each baseline.**
- **Pass:** `Hunter` wins **≥ 80 %** of the final battles against `Spinner` **and** against `Walls`.

## Design progress (design battles only; no final battle played) — 2026-12-19
| Version | vs Spinner | vs Walls | What changed / what we learned |
|---|---|---|---|
| v1 | 0 / 6 | 1 / 6 | Radar lock + straight-line aim + orbiting; the wall check flipped direction every turn, so the tank froze in place |
| v2 | 0 / 6 | 0 / 6 | Wall smoothing (turn the heading until a point ahead is inside the arena) |
| v3 | 0 / 6 | 0 / 6 | Circular aim (Spinner circles on the spot, straight-line aim always missed) |
| v4 | **6 / 6, then 20 / 20** | **6 / 6, then 20 / 20** | The real bug: the bot object lives through all 10 rounds and the turn number restarts each round, so after round 1 the radar never swept again. Memory is now reset on every round start |

## Frozen before the final test
`devtools/robocode/bots/Hunter/Hunter.java` sha256 `2c8d3dbbaef4ecf1…`; baselines unchanged.

## Final result (2026-12-19): **PASS**
30 new battles (10 rounds each) against each baseline, run once; `Hunter.java` hash unchanged
after the run (`2c8d3dbbaef4ecf1…`).

| Opponent | Hunter wins | Mean total score | Rule |
|---|---|---|---|
| Spinner | **30 / 30** | 1,531 vs 72 | ≥ 80 % |
| Walls | **30 / 30** | 1,606 vs 22 | ≥ 80 % |

Both baselines are simple (written by us, like the classic sample bots); the next step is to
test against stronger community bots. Entering an online Robocode league needs the owner's OK.
Data: `docs/robocode-results/`.
