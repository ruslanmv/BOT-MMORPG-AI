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

More parts that help (added by the Studio session):

| Technology | Where it comes from | Real result there | In Genshin |
|---|---|---|---|
| Look again before giving up; remember what fooled you | Luanti mazes | Part of the test above | In use when the minimap is not recognised |
| Seeing a blow coming, a hit, a monster down | Mission world (`plugins/mission/temporal.py`, MobileNetV3 + TCN) | Seen well enough (F1 0.78); the fighting itself failed (37%) | Get away in time; needs the owner's own fights as lessons |
| Health bar reader | The app, checked in Flare | At most 5 points off on nine readings | In use: let go when health falls |
| Trying every change in a made-up world first | `outdoor_map/pretend.py` | Showed six mistakes before they reached the PC | In use; it has no climbing and no enemies yet |
| Steady hand: one mouse move per picture, small corrections | Luanti wood, CarRacing | Part of tests that passed | Turning the camera without wobble |

The bots of Zero-K, Beyond All Reason, Mindustry, StarCraft II, OpenTTD and Naev get their information from the game's own bot interface. Genshin has none, so their
code does not help here; only the way of testing does. All sessions' limits stay: the owner's PC and account, single player, the owner names the game. Its rules
forbid bots, so the account is at risk.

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
| 7 | Enemy detector as planned above: first report and walk around; fighting much later | BOT session | The rule in its plan |
| 8 | Caves and ruins with the maze memory | BOT session | After 1 to 5 work |

Steps 1 to 5 make the explorer faster and safer everywhere; 6 to 8 add abilities. No step publishes anything.
