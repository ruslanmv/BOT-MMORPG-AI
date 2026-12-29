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

## Worlds version 2 (2026-12-26, before any training; the pass rule above is unchanged)

Practice with the simple players on the version 1 worlds (13001-13020): **run** arrived in 7 of 12 so far, **run and slip**
in **14 of 20**. The AI would have needed 20 of 20, so those worlds cannot show learning. Every miss was a world where
something stood in the way (the walkable way was much longer than the straight line). So version 2 asks for exactly that:

- the straight distance is 70 to 150 m; the shortest walkable way is **at least 1.25 times** and at most 2.2 times as long
  (a hill, water or a wall is in between, and going around it is possible);
- everything else as above (solid ground, no damage, daylight, auto-jump, 2 minutes, 4 m around the marker).

New seeds, never used before:

| Use | World seeds |
|---|---|
| Training pictures and lessons | 21001-21199, since 2026-12-29 also 21200-21299 |
| Checking what was learned | 22001-22020 |
| Practice for the whole player (tuning allowed) | 23001-23040 |
| **Final test (run once)** | the first 20 valid worlds from 27001 upwards |

Pass: the AI arrives in **at least 15 of 20** final worlds, **and** in **at least 6 more** than the better simple player.
If the simple players reach more than 14 of 20 on version 2 practice worlds, the worlds get harder again in a new section
with new seeds, before any final.

Correction (2026-12-26, before any training or final): the map was read only up to height 76, so a mountain taller than
that looked like a flat walkable top, and some "valid" worlds had no real way. Cells whose top is at that height now count
as not walkable, the version 2 places are made again with the same seeds and rule, and the simple players' practice runs
start over.

Practice check of the worlds (2026-12-26, version 2 places after the map fix, seeds 23001-23021): the stronger simple
player (**run and slip**) reached the marker in **7 of 20**, well under the 14 that would make the worlds too easy, so
version 2 stays. The map-reading teacher reached 23 of its first 30 training worlds while recording lessons.

## Third student result and decision (2026-12-26)
30 check worlds (22001-22030), the same as before: **0 of 30 arrived** (second student: 1 of 30; first: 0 of 10). Mean
closest distance to the marker 73 m, before 60 m, of 89 m at the start. `compare_runs.py`: "not shown" better, one loss,
no win. More corrections of the same kind did not help.

**Decision:** this line stops here. The student is a network that reacts to a short history and keeps no map; the
owner also asked for an engine that explores and remembers ([explore-engine.md](explore-engine.md)). Models and runs are
kept (backed up) as the example of what does not work. Open country comes back as a test world for the new engine.


## Fourth player: eyes and a map of its own (written 2026-12-29, before any lesson or practice)
Three students without a map failed (0 of 30). A map without eyes hits every wall first. This player has both:
- **Eyes:** one small network says for the ways 45 degrees left, straight ahead and 45 degrees right whether they are open
  (`outdoor_obstacles/way_eyes.py`), taught with pictures seen from behind (`luanti_walk.py --third`, worlds 21001-21120).
- **Its own map:** where it is comes only from its own keys and turns; walls it saw or ran into stay on the map, with their place.
- **A plan:** the shortest way over its own map to the marker, chosen again when something new is known. A detour keeps its side
  until it is nearer to the marker than where the detour began.
No position from the game, no teacher and no person during a run, as before.

**Three players on the same practice worlds (23001-23040), to see what each part brings:** run and slip; map without eyes; map with eyes.
**The pass rule is the one above, unchanged:** at least 15 of 20 final worlds and at least 6 more than the better simple player; the final once.
**The final is started only if** map with eyes reaches at least 14 of 20 practice worlds. The eyes are used only if they pass on worlds
22001-22020 first: at least 70 % of the closed ways found, at most 10 % false alarms, better than always saying "open".
**Two failures with this idea, and the method changes again.**

### Changed in practice (2026-12-29; the pass rule and the bar for the final stay as they are)
- **Her place** now also comes from the marker itself: its direction and the metres written under it (`metres.py`). Still only the picture.
  Read in about half of the pictures; of those read, 98.9 % within 1.6 m, none more than 3 m wrong (1,292 pictures).
- **Whether she stands** comes from the round map over 0.8 seconds with a steady view; the big picture changes even when she stands.
- **Practice round 1, map without eyes: 6 of 20** (`open-world-results/map-practice-1.jsonl`; run and slip had 7). Of nine end pictures looked
  at, she was under water in four and in a dark hole in three. A map made only from walls was not the missing part.
- **Practice round 2, water on the map: 9 of 20** (`map-practice-2.jsonl`), the first time above run and slip (7). It sees water on the round map
  (1 pixel = 1.4 m) and plans round it. Three misses ended near the marker (2 to 15 m) with it above or below the picture.
- **Practice round 3, she also looks up and down for a near marker: 6 of 20** (`map-practice-3.jsonl`). So the 9 of round 2 was partly luck:
  6, 9 and 6 are 7 on average, the same as run and slip. **The map without eyes is not better.** One round of 20 cannot tell 6 from 9;
  a change counts only when it holds over at least two rounds.
- **The main cause (rounds 2 and 3, from the recorded heights):** in 13 of 25 failed runs she fell more than 3 metres at once, in the 15
  arrivals only 2 did. She falls into pits and off edges and cannot climb out. The eyes must see edges, not only walls.
- **Eyes with edges (written 2026-12-29 before the lessons were recorded):** `outdoor_obstacles/luanti_ground.py` puts her on the ground,
  takes a picture, and the practice world itself answers for the three ways: open, wall or edge (more than 3 m down). Lessons: worlds
  21161-21192, the best round chosen on 21193-21198 (21199 was the trial). Check, played once on worlds 22001-22020: the rule for the eyes
  above (wall and edge together are "closed"), and also at least 70 % of the edges found. Not passed: the eyes do not steer.
  First training (2026-12-29, 38 worlds): on the choosing worlds 72 % of the closed ways and 71 % of the edges found, 7 % false alarms.
  Only just over the bar and still rising, so before the check is played: 48 more lesson worlds (21001-21048), two networks, a new choice on
  21193-21198. Worlds 22001-22020 are recorded, not looked at. One check, then the answer stands.
- **The one check, 2026-12-29: NOT passed, by a hair.** 20 unseen worlds, 12,065 answers: 76.5 % of the closed ways found (rule 70), 6.4 % false
  alarms (rule at most 10), but only **69.8 % of the edges** (rule 70; walls 81.7 %). The answer stands: these eyes do not steer. (A first start of
  the check ran out of time before it wrote or showed any number.) Raw result: Hugging Face `repo-archive/docs/open-world-results/eyes-ground-check.json`.
  The next eyes change the method instead of adding more of the same lessons, with new check worlds (22021-22040) and a rule written first.
- **Getting out of pits (pull request #503), written before it is played:** the 20 practice places twice. It stays when both rounds together
  reach more than 14 of 40, which is what the map had without it (6, 9 and 6 of 20), and neither round is below 6.
- **Result, 2026-12-29: it stays.** 8 and 10 of 20, together 18 of 40 (rule: more than 14, neither under 6). Before: 6, 9 and 6 of 20. After a fall
  35 % still arrived (20 of 40 runs had one), before 15 % (26 of 60). Falls are not rarer, she only gets out more often. Practice, not the final;
  14 of 20 are needed. Rows: `docs/open-world-results/map-pit-practice.jsonl` on Hugging Face.
