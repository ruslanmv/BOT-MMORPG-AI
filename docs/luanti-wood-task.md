# Luanti: chop its first trees (G08, runnable; rule written before any training, 2026-12-25)

**Game:** [Luanti](https://www.luanti.org/) (formerly Minetest) 5.6.1 with its own Minetest Game: a free, open-source,
Minecraft-like block world. Local, offline, our own single-player world. 🟢 eligible (engine LGPL-2.1, art CC-BY-SA).
Tool: `devtools/luanti_wood/`.

**The task:** the AI is dropped into a world it has never seen, on open ground, with empty hands. It has **2 minutes** to
find trees and punch wood out of them, like every player's first minute. It sees **only the game picture** and presses
**real keys and moves the real mouse**.

**Why 4 logs:** 4 logs make 16 planks, enough for a full set of wooden tools (pickaxe, axe, shovel, sword and sticks).

## The player (hybrid, said so everywhere)
- **Learned eyes:** a small network marks, for each part of the picture (32 × 18 cells), what is there (tree trunk,
  leaves, other blocks, water, sky) and how far it is. Trained on pictures from training worlds, labelled by the
  game's own raycasts (a development mod). The mod is never read while the AI plays.
- **Hand-written rule:** look around → turn to the nearest trunk → walk to it → punch the logs it can reach → next tree.

## Baselines (same worlds, same start, same time, same keys)
- **walk and punch:** walk forward and punch whatever is in front, turn when stuck. The best simple strategy without eyes.
- **random:** random keys and mouse moves.

## Worlds (never mixed)
| Use | World seeds |
|---|---|
| Training pictures | 1001-1099 |
| Checking the eyes (pictures) | 2001-2010 |
| Practice for the whole player (tuning allowed) | 3001-3020 |
| **Final test (run once)** | the first 20 valid worlds from 7001 upwards |

A world is **valid** if a start spot exists, decided only from the game's own map, before any player runs: solid open
ground, the nearest tree trunk **10 to 30 blocks** away (so there is always something to find, never right in front),
at least 4 logs in reach of the ground near there. The search goes outward from the middle of the world; the start
direction is random (from the seed). Same start for every player. Fixed morning light, no damage, auto-jump on
(a normal game option), Minetest Game's normal digging speed by hand (3.5 s per log).

**Score:** logs in the inventory after 120 seconds, counted by the game. **Success in a world = at least 4 logs.**

## Pass rule (pre-declared)
On the 20 final worlds, run once with the frozen player:
1. the AI succeeds in **at least 15 of 20** worlds, **and**
2. in **at least 8 worlds more** than the better baseline.

Also reported whatever happens: logs per world, worlds with at least one log, time to the first log. If it fails, the
result is written here and nothing is published.

## Progress log
- 2026-12-25: feasibility in the sandbox (no training yet): real keys (W: 5.9 blocks in 1.5 s) and real mouse turns
  work; Luanti draws 60 pictures a second at 640 × 360 and 30 at 1280 × 720 on 4 CPU cores; the label grid takes
  8-54 ms per picture and lines up with the screen.
- 2026-12-25, test setup fixed before any practice result counted (training worlds only):
  - The game kept its fall damage although `enable_damage = false` was set for the world. One training run fell off a cliff
    and stayed on the "You died" screen. The rule says no damage, so the test mod now switches it off itself (checked: a
    45-block fall does nothing). The hearts are hidden too.
  - The game puts the mouse pointer back to the middle once per picture. Moves sent faster than that got lost, and the
    player's idea of where it looks drifted by up to 60 degrees. It now sends one move per picture (error 0 to 1.8 degrees).
- 2026-12-25, practice (worlds 3001-3020; 3012 and 3013 have no valid start):
  - Player v1 reached 4 logs in 9 of 12 worlds. It punched grey stone that looks a bit like bark, it aimed at the rim of
    stumps, and it took cracks seen through the see-through pocket bar for new wood.
  - Player v2 aims at the inside of a log, watches the numbers and things in the pocket bar, and walks away when nothing
    cracks: **18 of 18** worlds with 4 or more logs (6 to 20 logs).
  - Two test faults were found and fixed. A key still down from an earlier game moved the player off its start (the test
    now releases all keys and checks the place). One start lay inside a mountain (the map is only read up to height 110,
    so starts above 100 are not valid). Both worlds were run again.
  - v2 dug itself into a hole in world 3019 after 7 logs. Last change: it never punches below its own feet.

  - More rules were tried and dropped: staying away from cliffs and walking to the light in caves made it worse (the good
    trees are often down in the valley).
  - Kept: after being blocked it finishes its step to the side before it looks for trees again.
  - **Last practice run of the frozen player: 18 of 20 worlds**, 13.7 logs on average. (The list had two worlds more than
    planned, 3021 and 3022. They are not final worlds.) Its two misses start in or next to a deep ravine: it falls in and
    does not find the way out.

## Technical faults (rule written before the final test)
If a game does not start, crashes, or the player is not at its start when the clock should begin, there is no result. The
world is noted in `technical.jsonl` and run again, at most twice. A world with a result is never run again.

## Frozen for the final test (written before the final worlds were made)
| File | sha256 |
|---|---|
| `eyes.pt (weights)` | `e20b829fed5d7da80f525f49546ed984c696e5f379dfad601bd4729328c63431` |
| `devtools/luanti_wood/player.py` | `05aef3a218584e67817d5c88c9c0114f6b470cf683906aaada2f2267a786948e` |
| `devtools/luanti_wood/eyes.py` | `d3ea04d6b9058fe0cf2c3973c70f85249b8ff41879cd0a706a93bcce20744ae5` |
| `devtools/luanti_wood/play.py` | `4af559dd1ac94642ce7f675a8a788f207b0dbe9feb58380ee13b684afab67985` |
| `devtools/luanti_wood/game.py` | `c437ee3f83eebb2764981ddce3d37faf87586cf58d80d2ccd2273bd593381fdd` |
| `devtools/luanti_wood/film.py` | `3696f7183e6f652d791ae8224aa0f8797e999997112920f2896b045b1dea0c82` |
| `devtools/luanti_wood/record.py` | `345cc3ccf28a5490af492cac4040686d2d7b4eab0c8f63498a06951e2da939fa` |
| `devtools/luanti_wood/aiwood/init.lua` | `fb79d588abacf316e76121417263645f48f6e9e59be16154e1fc10bae698b052` |

## Final result (2026-12-25): PASS
| Player | Worlds with 4 or more logs | Worlds with at least 1 log | Logs per world |
|---|---|---|---|
| **AI** | **18 / 20** | 18 / 20 | 17.0 (0 to 25) |
| walk and punch | 1 / 20 | 6 / 20 | 1.0 |
| random | 0 / 20 | 0 / 20 | 0.0 |

- Rule: at least 15 of 20, and at least 8 worlds more than the better baseline (18 against 1). Both hold.
- Half of the 18 worlds had their first log within 8 seconds and the fourth within 24 seconds.
- The two misses: world 7009 starts in a desert and it never finds the trees; in world 7010 it falls into a ravine on its
  way to the trees and stays in the dark.
- Worlds: 7001 to 7021 (7007 has no valid start).
- **Technical fault:** the disk of the test machine filled up during the AI's runs in 7014, 7015 and 7016. No score could
  be read or was seen for these three, so they were run again, as the rule above says (`technical.jsonl`). The 12 worlds
  that already had a score, both misses included, were not touched.
- Files: `docs/luanti-wood-results/` (starts, all 60 results, technical notes, verdict).

## Published (2026-12-25)
Owner: "Yes publish the Luanti model". Public as a test-world model:
[ruslanmv/autoteach-luanti-wood](https://huggingface.co/ruslanmv/autoteach-luanti-wood) (weights `91c1957d…`, the same numbers
as the frozen file). It isn't on the approved list and has no store tag yet, because released apps can't load this network;
`load_bundle` can from the next version on. ▶ Play for Luanti in the app is not built yet.
Three test worlds played again from the package: 4, 14 and 22 logs (test: 16, 14 and 19). The verdict stays the first run.
The technology is saved for other games: [first-person-ai-kit.md](first-person-ai-kit.md).

