# Paths, fighting on the way, and loot: one way for any MMORPG (analysis, 2026-12-28)

The owner's question: can the character recognise paths ("caminos") in any MMORPG like Genshin Impact, with a combat mode while it explores, and pick up flowers and what enemies drop?
**Yes for the method, no for one ready-made program that knows every game.** The rules are the same everywhere; each game needs its own small set of pictures and colours. Nothing here was tried in a second MMORPG yet.

## What exists (Genshin)
| Part | State |
|---|---|
| Road on the small map | works: colour measured in the game; `road_step` walks along the road pixels to its unknown end. **Used only when she is boxed in**, not as the normal way to explore |
| Way ahead in the picture (open or closed) | trained and passed on Luanti land (76 % of closed ways found, 7.5 % false alarms); needs about 750 "not open" pictures of the game, 180 were there |
| Own trail | every place walked is on her own map; the way back is known |
| Combat mode | risk, level, focus on the weakest, healing, getting away: built, passed with made-up fights; **off** until 20 levels and 50 real meetings are checked. Bars found so far: 17 of 19, 0 false in 32 |
| Loot | the F panel is found; colourful icon = item, white icon = talk, chest and so on. Live 2026-12-27: 7 items and 1 chest, no wrong F. **Off** until 20 new item panels and 30 others are checked without one mistake |
| Walking to a flower or a drop seen from afar | not built; today only what she happens to pass |

## A path: four signs, from the most to the least general
1. **Where she has walked** is walkable. True in every game, costs nothing, fills by itself.
2. **The picture ahead**, learned from her own walking: got through = open, stuck, swimming or climbing = closed. The method works in every game, the training is per game. Robots do the same
   ([Wild Visual Navigation](https://arxiv.org/abs/2404.07110): walkable ground learned in under 5 minutes from a short walk, on top of ready-made picture features).
3. **Roads on the small map**: nearly every MMORPG has one, but colours, size and turning differ. Per game: where it is, does it turn, road and water colour.
4. **The road in the picture** (sand, stones between grass): a hint only. It fails at night, in snow and in towns.
Decide by agreement: small map and picture both say yes = walk fast; only one = walk and watch; the place says stuck = closed, whatever they say.

## One loop for every game
`safe? -> hurt or enemy: risk -> item panel: take it -> loot in sight: go there, 8 s at most -> road with an unknown end -> open way to new ground -> old trail -> jump`
Loot after a won fight only, never next to an enemy, never into water or up a rock. After fight or loot she goes back to the way she was on.

## What each new game needs (one profile)
Small map (place, turns or not, road and water colour), health bar, enemy bar, the panel for "take" with examples of what is NOT an item, the keys, a picture of "walking normally". About an hour with calibration, then the same checks
as here before it may fight or press "take". Games that forbid bots: only where the owner names that game on his own PC; never published.

## Others
[Lumine](https://arxiv.org/abs/2511.08892) plays Genshin from pictures only and learned in the order: touching things, fighting, finding the way. It is one large trained model; the paper shows that it can be done, not that we can train one at $0.
[A 2026 study](https://arxiv.org/abs/2602.18981) of screen-only path finding in 3D action games: a simple version works in part, and fails where the picture is unclear. So: small eyes plus a map of her own, as here.

## Order of work (proposed)
| # | Step | Who | Test, rule written first |
|---|---|---|---|
| 1 | **Roads first**: follow roads with an unknown end from the start, not only when boxed in | Studio in the pretend world, then BOT | new squares a minute on new areas; climbs an hour; the pretend roads must first look like the PC's real ones |
| 2 | Finish the check of item panels, then `--items` | PC + owner | the rule in `AUTOLOOT.md` |
| 3 | Finish the check of levels and meetings, then fight weak single enemies | PC + owner | the rules in `genshin-survival-mode.md` |
| 4 | Go to drops after a won fight | Studio eyes, BOT walking | found from pictures of the PC, by number of items a fight |
| 5 | Flowers and plants on purpose | Studio | after 4 |
| 6 | The profile, tried on a second game where bots are allowed (Veloren on our own server) | BOT + Studio | same loop, only the profile changes |
