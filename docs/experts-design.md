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
