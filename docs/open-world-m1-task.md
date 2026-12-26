# Open world, step 1: walk to the marker (rule written before any training, 2026-12-25)

Part of [open-world-rpg-blueprint.md](open-world-rpg-blueprint.md). Practice for skills that big open-world games need, in our
own free world: [Luanti](https://www.luanti.org/) 5.6.1 (engine LGPL-2.1, art CC-BY-SA) with our small mod `aiquest`.
Local, offline, single player. 🟢 eligible. Tool: `devtools/open_world/`.

## M0: does it run well enough? Yes (measured 2026-12-25)
Third person with the game's own camera key (C), a yellow goal marker with metres, a round map, real keys and mouse.
**19 to 43 new pictures a second** in three worlds, at 640 x 360 on 4 CPU cores, while a training used the same cores (goal: 15). No newer
Luanti is needed: 5.6.1 has the camera key, the marker and the map.

## The task
A character stands in a world the AI has never seen, looking in a random direction. A yellow marker shows where to go, 60 to
150 m away, also through hills. Reach it (4 m around it) within **2 minutes**. The AI sees **only the game picture** and
uses real keys and the real mouse.

## Worlds (never mixed)
| Use | World seeds |
|---|---|
| Training pictures and lessons | 11001-11199 |
| Checking what was learned | 12001-12020 |
| Practice for the whole player (tuning allowed) | 13001-13040 |
| **Final test (run once)** | the first 20 valid worlds from 17001 upwards |

A world is **valid**, decided from the game's map before any player runs, when: start and goal stand on solid open ground;
the straight distance is 60 to 150 m; and a walkable way exists (steps up of 1 block, down of at most 3, no water) that is
at most twice the straight distance. Start, goal and first direction come from the seed and are the same for everyone.
No damage, fixed daylight, auto-jump on (a normal game option).

## Players to beat (same picture, same keys)
- **run:** find the marker by its colour, turn to it, run straight.
- **run and slip:** the same, and when it stops moving, jump and walk sideways for a moment, left or right by chance.

## Pass rule
On the 20 final worlds, run once with the frozen player:
1. the AI arrives in **at least 15 of 20**, **and**
2. in **at least 6 more** than the better of the two simple players.

Also written down whatever happens: time to arrive, metres walked, how far the others got. If the simple players turn out so good
in practice that rule 2 cannot be met (more than 14 of 20), the *worlds* must get harder in a new task page with new
seeds, before any final. This rule is not changed.
