# What we can reuse for Genshin Impact (2026-12-27)

Everything our other games taught us, with its real test result, and what it can do in Genshin. **The way of building carries
over; the trained networks mostly do not**, because every game looks different. They have to be trained again on the owner's PC,
with the owner's own pictures. Nothing of Genshin leaves that PC except numbers, and no Genshin model is published.

| Technology | Where it comes from | Real result there | In Genshin |
|---|---|---|---|
| Finding the way with a map in the head | Luanti mazes | **PASS**: 19 of 20 new mazes, 10 of 10 with a blocked way | The memory idea is used in the live explorer; the maze eyes need corridors |
| Reading the minimap, place, roads, water | Genshin explorer | Live: up to 129 map pixels from the start | In use |
| Walking without stopping | Genshin explorer | Made-up maps: 19.7 new squares a minute (12.75 with stops) | Ready to try live |
| Route after a long fight | Outdoor map | Practice so far 8 of 8 on made-up maps; the scored test is still to come | Next |
| Learning one route from the player | Veloren | **PASS**: 20 of 20 on a learned route; **0 of 6** on another route | Good for a daily route, not for new land |
| Finding trees and cutting them | Luanti wood | **PASS**: 18 of 20 new worlds | Same recipe for ore, plants and chests |
| Finding people, friend or enemy | Luanti shooter | 22 of 22 hits on enemies, no friend hit; the whole game **not passed** (11 of 20, it got lost) | Best start for an enemy detector |
| Fast enemy eyes and aiming | Xonotic fighter | 15 answers a second; **not ready** (a kill in 7 of 16 matches, 13 needed) | Lessons on delay and turning |
| Missions with limits and recovery | Mission Manager | One of three farming networks passed (63%); fights and travel **not passed** | The manager fits, the skills must come from Genshin |
| Reading mission text | Mission reader | Works on test pictures, no scored test in a real game | Quest text |
| A whole quest from pictures only | Flare | **FAIL**: 0 of 10, it had no memory | Shows that a quest needs a memory and a plan |
| Learning a new outdoor place again | Luanti landscape | Two of three rules passed; no walking yet | Not yet |

## Enemy detector: the plan
**Yes, a small fast network fits.** Recipe: `devtools/luanti_shooter/eyes.py` (MobileNetV3-Small, 448 x 256, one picture in, who is
where out). The Luanti weights are only a starting point: blocky soldiers look nothing like Genshin's monsters.

1. **Look first, no network:** the red health bar above a monster that has noticed the player. Fast and easy to check, but it comes
   late and does not see a monster that is still calm.
2. **Labels with little work:** the health bar tells where the monster is; pictures from a few seconds *before*, while it was calm,
   are marked by the owner. About 500 pictures with monsters and as many without, from different places and times of day.
3. **Train on the PC's graphics card**, keep whole places apart for the check, never single pictures.
4. **Rule, written before the test:** in new places it finds at least 80% of the monsters nearer than about 20 m, with at most one
   false alarm a minute, at 10 answers a second or more.
5. **First only report and walk around them**, like water. Fighting comes later and needs its own test.

What we must not repeat: labels that are older than the picture (Xonotic), checks with only a few enemies in them (Xonotic),
and calling it done because the picture score is good (ViZDoom: 97% right pictures, still a failed game).
