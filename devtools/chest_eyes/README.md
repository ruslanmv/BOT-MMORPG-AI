# Seeing a chest, and following the game's pointer to one

The owner, 2026-12-27: use a chest that is close while exploring, and use the arrow or other help the game shows. Pressing F stays with the explorer and its own check
(`outdoor_map/prompts.py`, `AUTOLOOT.md`). This folder only answers: **in which direction is a chest?**

| Part | State |
|---|---|
| `looks.py`: when the explorer stands at a chest, its earlier pictures get labels for free (where in the picture it was) | built, tested without a game |
| A small network: picture in, "a chest is there" for 16 columns out | next, tried in Luanti first |
| The game's pointer (arrow, chest icon): where it is on the screen -> compass way (`way_of`) | the sum is built and tested; **finding** the pointer needs real examples from the PC, nobody has saved one yet |
| Going there: a target for the explorer that wins over exploring, with its three endings | designed in `AUTOLOOT.md`, "Chest pointer"; the explorer is the BOT session's |

Decided before any network was finished (2026-12-27): the six choosing worlds gave only 79 pictures with a chest and 240 without, so twelve more are recorded, 63101-63112. The limit comes from all 18.

`fov` is the width of the game's view in degrees. For Genshin it must be measured once on the PC: turn the camera by a known angle and see how far a distant point moves.

## The rule for the Luanti trial (written 2026-12-27, before any picture)
Chests stand in free Luanti land. The explorer's walk makes the training labels, by `looks.py` alone. The game's own knowledge (is a chest in view, and where) is used for
scoring only, never for training.

| Worlds | Seeds |
|---|---|
| Training | 63001-63030 |
| Choosing | 63031-63036 |
| **Test, once** | **64001-64010** |

**Pass, on the test worlds, both:**
1. a chest really in view, 6 to 30 metres away: at least **70 %** are pointed at within one column (about 6 degrees),
2. pictures without a chest in view: at most **5 %** get one anyway.

At least 100 pictures of each kind, or the test doesn't count. A pass says that the method works. Genshin's chests look different: the network must learn them from the pictures
of the owner's PC, with its own rule and test there.
