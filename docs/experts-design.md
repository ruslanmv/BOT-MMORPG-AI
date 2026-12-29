# One pair of eyes, many small experts (owner's idea, 2026-12-29)

**Idea:** one shared picture network (the eyes), and on top a small expert for each skill: walls, edges, enemies, health, chests.
A boss decides which expert matters now; rules and physics check every move last. Experts are trained one at a time, so a new
skill cannot spoil an old one. (A true "mixture of experts" trains everything together and needs far more data than we have.)

## Small test, rule written before the first run
Luanti pictures; the game itself says wall, edge or open for each of three ways. Two experts: walls and edges.
Training worlds 21001-21024, limits from 21041-21044, tested on 21193-21198, three seeds, same training for all.
- **Sharing works** when the mean AUC of both experts is at most 0.02 below two separate networks, AND one shared look takes at
  most 70 % of the time of two networks.
- **Adding later works** when an edge expert, put on eyes that learned only walls and are then frozen, is at most 0.02 below the
  separate edge network.

It is a feasibility test with few pictures, not a final. Code: `devtools/outdoor_obstacles/experts_test.py`.

## Result, 2026-12-29 (three seeds; 5,272 training pictures, 1,319 test pictures from six other worlds)

| Mean AUC | Walls | Edges |
|---|---|---|
| Two separate networks | 0.922 | 0.907 |
| One pair of eyes, two experts | 0.917 | 0.907 |
| Edge expert added later on frozen wall eyes | - | 0.875 |

- **Sharing works: passed.** At most 0.005 below, and one look takes 48 % of the time of two networks.
- **Adding later: not passed.** 0.032 below, 0.02 allowed; the same in all three seeds.
- **What we learn:** the shared eyes must learn from many different things first. Eyes that only ever saw "wall or not" have thrown away part
  of what an edge expert needs. Next test, with its own rule first: eyes taught several skills together, then a new skill added while frozen.
- **Limits:** one game, two related skills, few pictures. Nothing here shows that it works in Genshin Impact.

## Second test: eyes that learn the terrain (rule written 2026-12-29, before any picture for it was used)
The edge eyes missed their check with 69.8 % of the edges, and frozen wall eyes were too narrow for a new expert. Same cure for both? The world
knows more than "wall, edge or open": the height of the ground after 1 to 8 m in nine directions (`luanti_ground.py`, heights.json).
Both kinds of eyes get the same pictures, steps and walls-and-edges experts. **Plain** eyes learn only these. **Terrain** eyes also answer, for each
of the 72 places: 1 m up or more, 2 m up or more, 2 m down or more, 4 m down or more.
Training worlds 21201-21224, limits from 21225-21228, tested on 21229-21236, three seeds (`terrain_test.py`).
- **Terrain helps** when the mean edge AUC is at least 0.01 higher than plain, higher in all three seeds, and walls at most 0.01 lower.
- **Adding later works** when a water expert, a skill neither kind ever learned, on frozen terrain eyes is at most 0.02 below a water network
  that trained its own eyes. Reported next to it: the same on frozen plain eyes.
  Added before the first run, after seeing that water is rare: fewer than 100 water ways in the test worlds means no verdict on this point.
- Only if terrain helps, the final eyes are trained this way and checked once on worlds 22021-22040 with the old rule: 70 % of the closed ways,
  70 % of the edges, at most 10 % false alarms. **Not helped:** no more of this; the next try is eyes that already learned from other games.

### Result, 2026-12-29 (three seeds)
- **Terrain helps: no.** Edges only 0.003 to 0.004 better (0.01 needed), walls 0.001 better. Knowing the ground height 72 times over did not make the eyes see edges better.
- **Adding later works: yes for water.** On frozen eyes the water expert is 0.005 below a network of its own (0.02 allowed), on terrain eyes and on plain eyes alike.
  So eyes that learned walls **and** edges were enough for this new skill. Water is easy to see, a harder skill may still fail. 125 water ways in the test.
- **As the rule says:** no more of this, no final eyes, worlds 22021-22040 stay unused. Next try: eyes that already learned from other games.
