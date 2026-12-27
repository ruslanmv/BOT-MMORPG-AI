# What we already have for the Genshin explorer (2026-12-27)

Asked by the owner: collect the technology of all our games that can help with Genshin Impact, so the sessions can plan together.
**Nothing in this list has passed a test in Genshin itself.** The results are from the games named. Rules stay as they are: only on the owner's
PC and account, single player, the owner names the game; its rules forbid bots, so the account is at risk; nothing read from memory;
pictures and models of the game stay private and are never published.

## The parts

| # | Part | Comes from | How sure are we? | What it would do in Genshin | What must be made new |
|---|---|---|---|---|---|
| 1 | **Eyes on a grid**: what is in each of 32 x 18 squares and how far (MobileNetV3-Small, 13 ms on a CPU) | Luanti wood (`devtools/luanti_wood/eyes.py`, [kit](first-person-ai-kit.md)) | Passed: 18 of 20 new worlds, 4 logs in 2 minutes | See trees, rocks, water, cliffs, grass **before** walking into them | New training. The Luanti network has never seen a Genshin tree |
| 2 | **Find, turn, walk to, act, check** (a short fixed rule) | Luanti wood (`player.py`) | Same test | Walk to a tree, plant or chest, press the pick-up key, look whether it was taken | The key, and the sign for "taken" |
| 3 | **Friend or enemy, aim, shoot** | Luanti shooter (`devtools/luanti_shooter`) | Not passed (11 of 20, 14 needed); hits: 22 of 22 on enemies, 0 on friends | Aim at an enemy with a bow; tell enemies from other characters | New pictures; finding the way to a fight was its weak part |
| 4 | **Map of places in memory**, with the open ways of each and the way back | Maze explorer (`devtools/explore/maze_memory.py`) | Passed: 19 of 20 mazes never seen, 10 of 10 with a blocked way | Know caves, ruins and dungeons, where the minimap helps little | Places are recognised by pictures: train again on the game |
| 5 | **Look again before giving up; remember what fooled you** | Maze explorer | Part of the same test | Already used here: look again when the minimap is not recognised | Nothing |
| 6 | **Minimap as position**, squares seen, targets at the edge of the known | Outdoor explorer (`devtools/outdoor_map`) | Ran live once; numbers from a pretend map otherwise | In use | Live measurements |
| 7 | **Stuck or wall?** two different signs must agree | Outdoor explorer (`detect.py`), Luanti (`Feet`) | Live and tests | In use | Nothing |
| 8 | **Walk a shown way from the picture alone** | Veloren picture walker | Passed: 20 of 20 and 11 of 12, each on its **one** learned way; a longer way needed more lessons | A fixed way the owner walks often, e.g. to a boss or a farm | About 10 lessons for each way. It knows no other way |
| 9 | **Coming blows** ("wind-up"), hit taken, down | Mission world (`plugins/mission/temporal.py`: MobileNetV3 + TCN) | Seen well enough (F1 0.78); **fighting itself failed**: 37 % | Dodge, or walk away from a fight in time | Lessons with the owner's own fights |
| 10 | **Health bar reader** | App (`plugins/gameplay/health_bar.py`), checked in Flare | At most 5 points off on nine readings | In use: let go when health falls | The owner's calibration |
| 11 | **Missions**: goal, limits, save, try again, check the loot | Mission Manager | Farming passed (63 %), travel just missed (58 %) | "Bring 10 of this plant, stop after 15 minutes" | A reader for the bag or the pick-up line |
| 12 | **Practise in a pretend world first**, on areas never used before | `outdoor_map/pretend.py` | Found six mistakes that never reached the PC | Every change to the explorer | Climbing and enemies are missing in it |
| 13 | **Steady hand**: one mouse move per picture, small corrections | Luanti, CarRacing | Passed there | Turning the camera without wobble | Degrees per mouse step |

The bots of Zero-K, Beyond All Reason, Mindustry, StarCraft II, OpenTTD, Naev and others get their information from the game's own bot interface. Genshin has none,
so their code does not help here; only the way of testing does.

## The tree and obstacle detector: how to teach it without labels from the game

In Luanti the game told us what is in each square. Genshin does not. Three sources, cheapest first:

1. **The walk itself labels the pictures.** The explorer already knows, for every step: the picture before, the way it went, and whether it moved, got stuck,
   started to climb or came to water. So each picture gets a label for free: *this way was open / blocked / climbing / water*. That is what the explorer
   needs most, and it gets better with every run. Label only what was really tried; "not tried" is not "blocked".
2. **The owner's own play**: records of a few minutes of walking and picking things up show where to go and what is worth picking.
3. **A person marks trees, plants and chests** in a few hundred pictures. Only for things the walk cannot tell. No outside service gets the pictures.

Then: train on the PC's graphics card, test on areas that gave no training picture, and compare with the lazy answer "always open" (in the Luanti land that was already
right in 83 % of cases). Look at 40 labelled pictures before the first training. Half of our mistakes outdoors came from the step being below the edge of the picture.

## Proposed plan (to be agreed; the owner decides)

| Step | What | Who | Ready when |
|---|---|---|---|
| 1 | One safe explorer that walks while it looks, with the guard, the compass and "look again" | BOT session; tested in the pretend world by the Studio session | On fresh pretend areas: more new squares a minute than with stops, no more runs lost |
| 2 | Live run after the owner's calibration check | PC session, owner present | Numbers for: squares a minute, lost, let go, way against went |
| 3 | Save picture + way + what happened on every step (private, on the PC) | PC session writes it; Studio session gives the format and the checker | 1,000 tried steps from at least 5 areas |
| 4 | "Is this way open?" network from those steps | Studio session writes training and test; it runs on the PC, because the pictures stay there | Better than "always open" on areas never used, rule written before training |
| 5 | Use it: choose open ways, go around trees and rocks | BOT session | Fewer stuck steps than without it, same areas, live |
| 6 | See and pick up one kind of plant or tree | Studio session (from the wood player), PC session | Rule to be written first |
| 7 | Walk away from fights; later, fight | BOT session | Its fight-recovery test on the pretend areas first |
| 8 | Caves and ruins with the maze memory | BOT session | After 1 to 5 work |

Steps 1 to 5 make the explorer faster and safer everywhere; 6 to 8 add abilities. No step publishes anything.
