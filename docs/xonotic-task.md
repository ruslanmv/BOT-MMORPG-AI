# Xonotic arena bot (next game 5): rule written before any design match

**Game:** Xonotic 0.8.6 (GPLv3, free, fast arena shooter), run on our own local dedicated
server in this sandbox, with no humans and nothing online.
**Our bot:** the game's own bot (havocbot) with our changes in its server code (QuakeC, built
from the source shipped in the release, `devtools/xonotic/`). Our bots are picked out by name
(`MMO-...`) from a custom bot list. Everything else is the same for both sides: skill, the
per-bot skill offsets in the bot list (all 0), weapons, maps.
**Opponent:** the unchanged havocbot (`STOCK-...`), at the same skill.

## Match setup
- Free-for-all deathmatch, 4 bots: 2 ours + 2 stock, `skill 6`, timelimit 5 minutes of game
  time, no fraglimit, no warmup. Matches may run faster than real time (`slowmo`); game time
  is what counts.
- Score per match: frags of our two bots minus suicides, against the same for the stock bots
  (from the server event log, `:kill:frag` and `:kill:suicide`).
- The bot-list order alternates every match (`MMO-A,STOCK-A,...` then `STOCK-A,MMO-B,...`).
  Reason (found in design, before any change to the bot): with a fixed order, 30 stock-vs-stock
  matches came out 11 wins / 18 losses for the MMO-named pair, while 6 with the order swapped
  came out 5 / 1, and 24 more with alternating order still 7 / 14 (accidents: 40 vs 25).
  The cause was not found, so the setup cancels it instead: **which name group gets our code
  also alternates** (cvar `g_botmmo_prefix`, every 2 matches), and the score always counts the
  group running our code. Any name or list-position effect then falls on both sides equally.
- The engine has no fixed match seed, so each match is a fresh random game. Repeats give the
  variety.

## Design (tuning allowed)
Maps **stormkeep, solarium, afterslime**, as many matches as needed.

## Final (once, bot frozen first: sha256 of the changed QuakeC files written here and committed)
4 maps never used in design: **dance, implosion, silentsiege, vorix**, 5 matches each
(20 matches).

**PASS if both hold:**
1. Our bots score more than the stock bots in at least **14 of 20** matches (70%).
2. Total frags ours / stock across the 20 matches is at least **1.15**.

Anything less is a FAIL, written down as such.

## Design results so far (2026-12-20): no version beats the stock bot yet

All on the design maps with the setup above (order and name group alternating).
Kill totals are steadier than match wins, which swing a lot.

| Version (patch in `devtools/xonotic/`) | Matches | Wins-losses | Kills ours : stock | Ratio |
|---|---|---|---|---|
| Fairness check: stock vs stock | 36 | 12-20 | 219 : 222 | 0.99 |
| v1: pick the easiest target (health+armor vs distance), heal when hurt | 30 | 14-13 | 181 : 193 | 0.94 |
| v2: item control (new weapons x2, health/armor x1.5-3), avoid fights when weak | 29 | 9-18 | 114 : 161 | 0.71 |
| v3: random strafing + projectile dodging in fights | 31 | 10-18 | 171 : 206 | 0.83 |

(v1 ran before the name group alternated: as "MMO-" it won 5/16, as "STOCK-" 9/14.)

| Fairness check 2: stock vs stock (run alongside v5) | 36 | 18-16 | 261 : 240 | 1.09 |
| v4a: heal when hurt only | 36 | 20-15 | 215 : 183 | 1.17 |
| v4b: easiest target only | 36 | 17-13 | 259 : 221 | 1.17 |
| v4c: press the attack when 50+ health/armor stronger | 36 | 21-13 | 270 : 226 | 1.19 |
| v5: v4a + v4b + v4c | 36 | 19-14 | 255 : 222 | 1.15 |

**Reading (2026-12-20):** pure luck moves the ratio by about ±0.1 over 36 matches (two stock-vs-stock
checks: 0.99 and 1.09). The four v4/v5 variants all land at 1.15-1.19, so there is likely a real but
modest gain (about 10-15 % more kills), and combining the changes adds nothing. They win only about
55-60 % of matches, while the final needs 70 % (14 of 20) plus a 1.15 ratio, so a final now would
very likely fail. The rule stays as written; the bot needs a bigger improvement first.

No final has been run, so nothing passed or failed yet. The 4 final maps are still unused.
Ideas not tried yet: weapon choice by distance, keeping the high ground, ambushing at item
spawns, better rocket leading.

## Screen model: which arena is this? (model factory, 2026-12-21)

Separate from the bot task above. **Recorder:** `devtools/sim_games/xonotic_run.py` (official 0.8.6 client, llvmpipe
under Xvfb, local listen server with built-in bots; we spectate and switch player every 7 s via a `botcam.cfg`
alias; `togglemenu 0` sent three times because the welcome dialog can open late). Label = the map loaded:
`stormkeep`, `solarium`, `glowplant`, `afterslime`, `catharsis`.

| Split | Sessions | Bots / skill | Pictures |
|---|---|---|---|
| Train | 10 (2 per arena) × 90 s | 4 / 6 | 1,292 |
| Fresh test | 5 (1 per arena, new matches) × 90 s | 3 / 8 | 494 |

AutoTeach gate **accepted**. Fresh test **316 / 494 (64%)**, macro-F1 **0.63**; guessing 0.07 (bar 0.17). Per arena F1:
solarium 0.81, catharsis 0.66, afterslime 0.64, stormkeep 0.61, glowplant 0.43. 5.8 ms per picture.

✅ Published `ruslanmv/autoteach-xonotic-arena` as **public** (✅ Recommended): Xonotic is a modern-looking 3D game,
so under the owner's rule (2026-12-20 22:20 UTC) it gets a public model and a tutorial. Evidence video uploaded;
tutorial: clean 30 fps capture still to be made (`devtools/showcase` presentation mode), then AI Video Studio.

### Clean presentation capture for the tutorial (2026-12-21)

`bot-mmorpg-ai-videos/presentation/autoteach-xonotic-arena.{mp4,json,events.jsonl}`: a new bot match on catharsis,
1,800 frames (60 s at 30 fps, 1280x720), made with `devtools/showcase/xon_clean_capture.py`. The model was right on
1,237 of 1,800 frames (69%; neighbouring frames are correlated, so this is not the card's score).
Timing, honestly: llvmpipe renders only ~12 distinct fps while following bots (a first real-time capture failed the
smoothness check with 59 distinct frames per 5 s). So the game runs at `slowmo 0.3` and the window is grabbed at 9 fps:
each frame is 1/30 s of game time and 30 fps playback is real game speed; no interpolated frames. Passed AI Video
Studio's `check-presentation` (150 distinct frames per 5 s, 135 required).
