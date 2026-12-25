# Learned eyes + a simple plan: how to teach an AI to play a 3D world

The recipe behind the Luanti wood player (18 of 20 new worlds, `docs/luanti-wood-task.md`), written so the next session
can use it for a similar game: Luanti with other jobs, VoxeLibre, Veloren, Miniworld, ViZDoom and other first-person games.
Everything is saved in `devtools/luanti_wood/`; the frozen weights are in the private backup (`e20b829fed5d7da8`).

## The idea
1. **Eyes (learned).** A small network (MobileNetV3-Small, 0.9 million numbers) cuts the picture into 32 x 18 squares.
   For each square it says **what is there** and **how many blocks away** it is.
2. **Plan (hand-written).** A short list of rules uses that map: look around → walk to the nearest target → use it → next.
3. **Hands (real).** Real keys and real mouse moves. While it plays, the AI gets the picture and nothing else.

Why it works: "where is a tree?" is the same question everywhere, so it carries over to new worlds. Learning keys straight
from pictures needs far more lessons and gets confused when the same view needs different keys (see the Flare quest).

## Files, in the order you use them
| Step | File | What to change for another game |
|---|---|---|
| Start the game, keys, mouse, picture | `game.py` | start command, settings, mouse degrees per pixel |
| Truth for training and scoring only | `aiwood/init.lua` | what each block counts as; for another engine: its own official way to ask |
| Record labelled pictures | `record.py` | where to stand and look; which worlds are for training |
| Train and check the eyes | `eyes.py train`, `eyes.py check` | the list of kinds (sky, solid, leaves, trunk, water) |
| The plan | `player.py` (`WoodPlayer`) | the target, the reach, what "it worked" looks like |
| Simple opponents | `player.py` (`Baseline`) | the best strategy without eyes, and random keys |
| Start places, one game, verdict | `play.py starts / run / verdict` | what counts as a point |
| Many worlds side by side | `batch.py` | nothing |
| Smooth film without a graphics card | `film.py` | nothing (the world runs slowly, the film plays at normal speed) |
| Package and card | `package_player.py`, `card.py` | names, licence, limits |
| Load it in the app | `src/bot_mmorpg/plugins/gameplay/block_eyes.py` | the list of kinds, if it changed |

Parts to reuse as they are: `Hand` (one mouse move per picture, knows where it looks), `Keys`, `Feet` (notices from the
picture that it is stuck), `Pocket` (notices a new item in the bar), `Cracks` (notices that a hit is working).

## Commands
```bash
P=.venv/bin/python; D=.dev-data/luanti-wood
$P devtools/luanti_wood/record.py --seeds 1001-1099 --out $D/train --worker 0      # training worlds
$P devtools/luanti_wood/record.py --seeds 2001-2010 --out $D/check --worker 1      # other worlds, to check the eyes
$P devtools/luanti_wood/eyes.py train --data $D/train --check $D/check --out $D/eyes-v1 --epochs 14
$P devtools/luanti_wood/play.py starts --seeds 3001-3020 --need 18 --out $D/practice.json
$P devtools/luanti_wood/batch.py --players ai,punch,random --weights $D/eyes-v1/eyes.pt --starts $D/practice.json --out $D/practice --workers 3
```
Then: write the rule, freeze the files (sha256 in the task doc), make the final worlds, run them **once**.

## What we learned (saves days)
- **Label with the game's own answer** (a raycast per square), and drop a picture if the view was still moving.
- **Teach distance too.** Without it the plan can't choose the nearest target or know when to stop walking.
- **Send one mouse move per drawn picture.** Faster moves get lost and the AI's idea of where it looks drifts by up to 60°.
- **Check that an action worked, from the picture:** cracks on the block, a new thing in the bar. Leave when nothing happens.
- **Aim at the inside of the target**, not its edge. Never dig below your own feet.
- **Switch damage off inside the game** and check it: the world setting alone did not do it.
- **Release every key and check the start place before the clock starts.**
- **Decide what a technical fault is before the final** (disk full, crash), and re-run only games without a result.
- More rules are not always better: avoiding cliffs and walking to the light were tried and made it worse.

## Rules that stay
Use only free games or the owner's own copy, on our own local world. Label mods and scoring never reach the player.
Never read a game's memory. Say "hybrid" when the plan is hand-written.

## Good next jobs with the same eyes
1. Luanti: collect stone or sand (same kinds, new target), then wood → planks → tools (needs a memory of the step).
2. VoxeLibre (free, looks closer to Minecraft): record new pictures, keep the plan.
3. Veloren: new kinds (creature, path, water), and its own way to get the truth.
4. ViZDoom: kinds "monster, door, item", with ViZDoom's own official labels.
