# Design: picking up drops and herbs while exploring (2026-12-27)

The owner asked for an "auto-pickup" mode: after a fight, take what the enemy dropped (press F), and collect herbs,
without disturbing the exploration. This is the analysis and the design; the first part (seeing the prompt and collecting
examples) is built, pressing F is not switched on until the examples pass the test below.

## How the game shows something to pick up
When the character is close to an item, the game shows a small panel to the right of the middle of the screen: the F key,
an icon and a name ("F  Sweet Flower"). Several items give a list; F takes the highlighted one, the mouse wheel moves the
highlight. **The same F also talks to people, opens chests, starts challenges, reads signs and activates waypoints.** So
"a panel with F is visible" is not enough to press F.

## What must never happen
- Pressing F on "Talk", "Open" (a chest may start a fight or a challenge), "Activate", "Read", a teleport waypoint, a shop or a
  co-op request. Only items lying on the ground.
- Walking into water, off cliffs or into a fight to reach an item.
- Slowing exploration down: the check runs on the pictures the explorer already has.

## The parts
| Part | How | Cost |
|---|---|---|
| **See the panel** | the F key icon to the right of the middle, found by template matching in a narrow strip | ~2 ms per look |
| **Is it an item?** | the icon on that row: item icons are drawn on a coloured square (rarity colour); talk shows a speech bubble, open a chest symbol. A small set of examples of each, collected during exploration, then template matching. Later a picture-reading model via OllaBridge can read the name when unsure | ~3 ms |
| **Take it** | press F up to 5 times while the panel shows an item, 0.25 s apart; stop as soon as it disappears or is not an item | 0.25 s per item |
| **Go to a drop** | after a fight: drops shine (white/blue/purple light beams). Walk towards the brightest beam within a few metres, up to 3 s, never into water or rock (the explorer's own checks), then take it | a few seconds per fight |
| **Herbs** | herbs only show the panel when close. While exploring, the panel appears by itself when passing one: take it if it is an item. Steering towards herbs needs eyes for them (a later step, with marked pictures or a vision model) | none extra |

## How it fits the explorer
One more check in each look of `drive_explore.py`, after safety (health, climbing, enemies) and before choosing the way:
1. Panel visible and its row is a known item → stop driving, press F, look again; at most 5 presses, then go on.
2. Panel visible but not an item → ignore it and save a small picture of it (local only), to learn more examples.
3. After a fight that was won → "go to the drop" for at most 3 s, then the panel step.
Switched by an option (`--loot`), off by default until it passes its test; the owner switches it on.

## The test before it may press F
On saved panel pictures from real play (collected by step 2), split into examples and a held-out set:
item panels recognised in at least 95 of 100, and **zero** non-item panels (talk, open, activate, waypoint) taken for an item.
Then a live run: count items picked up per minute and check that the exploration's new squares per minute stay the same.

## Chests (added 2026-12-27)
The owner's PC session taught the explorer the chest icon from 8 real panels (0.93-1.0 on the icon, at most 0.43 on text). `--chests` opens
them, off by default, and only after `prompts.py check` has passed with **new** panels: 20 chests from different places, 30 others, 95% of
the chests recognised, **not one** other panel taken for a chest. Never next to an enemy, in a menu, or a third time at one spot. A chest can
start a fight or a challenge: survival mode judges that as always. Items keep the test above.

## Steps
1. Collect panel pictures during exploration (built: `detect.f_prompt` finds the F key; the explorer saves each panel).
2. Sort the first examples with the owner (item / not an item).
3. The item check from those examples, with the test above.
4. Press F on items only (`--loot`), live run measured.
5. Go to drops after fights.
6. Herbs on purpose: eyes for herbs, then steer to them.

## Built so far (2026-12-27, measured on real panels)
- The F key is found on 13 of 13 real panels (the template made before any example worked).
- Item or not: a full-colour picture next to the F is something lying on the ground (mushroom, sweet flower, apple, mint,
  sunsettia: 15-32% colourful); chests, talking, waypoints and other actions have white line icons (chests 0%). The chest
  icon itself is a template kept on this PC only (`.dev-data/game_sessions/prompt_kinds/chest.png`; game pictures never go
  into the project); a `never_*.png` there (e.g. talking) always wins. 13 of 13 panels sorted right (8 chests, 5 items).
- These 13 panels were used to **make** the finder, so they prove nothing about new ones. The explorer presses F on chests (`--chests`) and
  items (`--items`) only when switched on **and** when `prompts.py check` has passed with new panels, each kind apart: 20 of it, 30 others,
  95% right, not one other panel pressed. At most twice at one spot; every other panel is collected.

## Chest pointer (owner, 2026-12-27)
Sometimes the game shows an arrow towards a chest. The tool: find the arrow, turn its place on the screen into a compass way
(with the camera direction read from the minimap), make it a short-lived target that wins over exploring, walk towards it
with every safety check (water, rocks, enemies, health). It ends in one of three ways:
1. a chest panel appears: open it (F), then explore on;
2. no closer in 8 s, two climbs, or 30 s gone: the chest is out of reach (a cliff, a puzzle, a locked chest): give it up,
   remember its way from here, explore on;
3. the arrow disappears without a panel: explore on.
No example of the arrow has been seen yet: the explorer saves three pictures after every won fight (when chests appear),
locally, so the arrow can be measured before the detector is built. Then the same test as for panels: found on the
examples, never on pictures without it.

