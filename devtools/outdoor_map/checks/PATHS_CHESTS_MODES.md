# Paths, chest markers and the three modes: practice results (2026-12-28)

Made-up worlds, no game. They find mistakes in the logic; they do not show how well she plays in Genshin.

| What | Before | Now | Worlds |
|---|---|---|---|
| Time on a path (`path_compare.py`) | 72 % | **97 %** | 441-448, not used for building |
| New squares in 2 minutes, same runs | 37.6 | 35.1 (7 % fewer) | 441-448 |
| Chests opened in 3 minutes (`chest_compare.py`) | 0 | **7** | before: 401, 403, 405, 407; now: 401-404; used for building |
| Counted wins that were beaten enemies (`modes_compare.py`) | 0 of 9 | **8 of 9** | before: 461-464, used for building; now: 471-474, new, both modes |
| Clicks at a level-30 enemy that had not hit her | - | 0 | 471-474, both modes |

Chests in the first version: 4 of 8 followed markers were given up, because she circled round them.
Lowest health on the new worlds: exploration 85 %, berserker 43 % (it stopped there by itself).

## Options
- `--paths`: takes a path on the small map as soon as one nearby leads somewhere new. Leaves it after 20 s without new ground.
- `--chest-marker`: needs `map_icons/chest_marker.png` on the PC. Goes to the marker for at most 40 s, only above 60 % health and with
  nobody near. Opens nothing by itself: F needs `--chests` and its passed check.
- `--mode exploration|farming|berserker` switches both on.

## To try in the game, in this order
1. `--mode exploration` without `--fight`, 5 minutes, twice; the same place twice without `--paths` and `--chest-marker`.
   Compare: climbs, new squares, health lost, markers followed and reached.
2. With the owner at the PC: the same with fighting. Does she close in faster, and does she turn round when the enemy is behind her?
3. With the owner at the PC: `--mode berserker`, 3 minutes, in an area with low-level enemies.
