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

## Technical faults (rule written before the final test)
If a game does not start, crashes, or the player is not at its start when the clock should begin, there is no result. The
world is noted in `technical.jsonl` and run again, at most twice. A world with a result is never run again.
