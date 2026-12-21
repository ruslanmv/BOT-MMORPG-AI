# Pokémon Showdown battle bot (rule written 2026-12-20, before any design battle)

**Game:** Pokémon Showdown's official battle simulator (`pokemon-showdown` 0.11.11, MIT licence), run
locally with no server and nothing online. Format: `gen9randombattle` (random teams, singles).
Pokémon is Nintendo / Game Freak / The Pokémon Company IP: **check with the owner before any public
video or page shows it**; the bot and results stay development work until then.

**Our bot:** `devtools/showdown/bot.js`, a hand-written battle player (no learning). It reads the
battle log the simulator sends (who is in play, types, HP) and picks moves and switches.
**Opponents (both built into this test):**
- `random`: the simulator's own `RandomPlayerAI`.
- `maxpower`: a classic baseline that always picks the move with the highest base power, ignoring
  types (never switches unless forced).

**Design (tuning allowed):** battle seeds `[1,2,3,s]` for s = 1-2000, any number of battles.
**Final (once, bot frozen first: sha256 of bot.js written here and committed):**
seeds `[7,7,7,s]` for s = 1-500 against each opponent. Our bot plays as p1 in half the battles and
as p2 in the other half (seed parity), so seat order can't decide it.

**PASS if both hold:**
1. vs `random`: we win at least **90 %** of 500 battles.
2. vs `maxpower`: we win at least **60 %** of 500 battles.

Ties/unfinished battles (turn limit 300) count as not won. Anything less is a FAIL, written down.

## Design results (2026-12-20): best 87.9 % vs random, so no final yet

Design seeds only. 300 battles = seeds 1-300; 1,000 battles = seeds 301-1300 (the same teams for every version,
so versions compare fairly). Our bot plays p1 and p2 equally.

| Version | Idea | vs random | vs maxpower |
|---|---|---|---|
| v1 | best move by base power x same-type bonus x type matchup x accuracy; switch when a teammate hits much harder | 255/300 (85.0 %) | 253/300 (84.3 %) |
| v2 | + our attack stat vs their defence, defensive switch when hit super-effectively | 258/300 (86.0 %) | 246/300 (82.0 %) |
| v3 | + the game's damage formula with the opponent's level (% of its HP per hit) | 263/300 (87.7 %) | 253/300 (84.3 %) |
| **v4** | + finishing blows: among moves that should knock out, prefer priority, then accuracy | 271/300 (90.3 %); **879/1000 (87.9 %)** | 242/300; 822/1000 (82.2 %) |
| v5 | v4 + boost moves when safe + heal when low + no switch when a KO is on | 865/1000 (86.5 %) | 827/1000 |
| v6 | v4 + only "no switch when a KO is on" | 864/1000 (86.4 %) | 839/1000 |
| v7 | v4 + switch on overall matchup incl. speed | 852/1000 (85.2 %) | 824/1000 |
| v8 | v4 with no voluntary switching | 858/1000 (85.8 %) | 829/1000 |
| v9 | v4 + the simulator's real random-battle sets: switch when the opponent is faster and its best real move could knock us out (`bot_v9_threat.js`) | 834/1000 (83.4 %) | 809/1000 |

**Reading:** the 1,000-battle runs are the honest measure; v4 is best at 87.9 % vs random (the 300-battle 90.3 % was
luck). Switching more gives a random opponent free hits; switching never is also worse. vs `maxpower` every version is
far above the 60 % bar. The final needs 90 % vs random, so **no final yet**; the final seeds `[7,7,7,1-500]` are unused.

**v9 tried the real sets:** planning for the opponent's *best* move is too pessimistic against a random player
(it rarely picks it), so the bot switched too often. Four switching ideas (v5-v9) all lost to v4.

**Next idea:** one-turn look-ahead with the simulator itself (copy the battle state, try each of our moves against
the opponent's likely replies, keep the best average), or learning from many self-play battles. `bot.js` stays v4.
