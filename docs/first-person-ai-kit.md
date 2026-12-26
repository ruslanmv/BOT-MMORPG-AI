# First-person AI kit: teach an AI to play a game like Luanti

This is the technology of the Luanti wood player (**18 of 20 new worlds**, [task and result](luanti-wood-task.md)), saved
so that the next similar game starts from working code. It fits games where you look through the player's eyes, walk, and
do something to what you see: block worlds, exploration, simple shooters against the game's own bots.

Only for free games on our own computer, or servers whose rules allow bots. No game memory is ever read.

## The idea in one picture

```
game picture ──► learned eyes ──────────► short fixed rule ──► real keys and mouse ──► game
 (640 x 360)     what is in each of the    "nearest tree?        W, space, punch,
                 32 x 18 squares, and      walk. In reach?       smooth mouse turns
                 how far away it is        punch."
                      ▲
                      └── trained on pictures the GAME labels for us (free, exact, thousands per hour)
```

**Why it works:** seeing is the hard part, and it's easy to teach, because the game itself knows what is in every square.
Planning is short, so a person writes it. We call this a **hybrid** and always say so.

## Start a new game or task

```bash
python devtools/first_person_kit/new_game.py luanti_stone --game "Luanti" --task "mine 5 stone in 3 minutes"
```

You get `devtools/luanti_stone/` with all the scripts and `docs/luanti-stone-task.md` with the rule to fill in.

| Step | What you do | File |
|---|---|---|
| 1 | Write the pass rule and the world numbers **before** training | `docs/<name>-task.md` |
| 2 | Make the game start, take a picture, press W, turn the mouse | `game.py` (another game: use `first_person_kit/screen.py`) |
| 3 | Get free labels from the game | `aiwood/init.lua`, `record.py` |
| 4 | Train the eyes (about 4,000 pictures from 40 or more worlds) | `eyes.py train`, then `eyes.py check` on other worlds |
| 5 | Write the rule | `player.py`, class `WoodPlayer` |
| 6 | Tune on practice worlds only, and watch the film of every bad run | `batch.py ... --film` |
| 7 | Freeze: commit, note the sha256 of code and weights | `docs/<name>-task.md` |
| 8 | Final test, once, against two simple players | `batch.py --players ai,punch,random` |
| 9 | Back up the weights, make the package, the page and the video | see below |

## What to keep and what to change

| Part | Where | Another task in Luanti | Another game |
|---|---|---|---|
| Private screen, picture, real keys and mouse | `first_person_kit/screen.py` | keep | keep |
| Smooth mouse, one move per game picture (`Hand`) | `player.py` | keep | change `DEG_PER_PX`; check that the game puts the pointer back to the middle |
| Holding keys (`Keys`) | `player.py` | keep | change the key names |
| "Do I really move?" (`Feet`) | `player.py` | keep | change the view angle; mask the hand and the bars |
| Eyes: MobileNetV3-Small with 32 x 18 squares, 13 ms on a normal CPU | `eyes.py` | change `KINDS` | change `KINDS` |
| Free labels (rays from the camera) | `aiwood/init.lua` | change `kind_of` | the game's own scripting, a segmentation picture, or labels by hand |
| "Did I get it?" (`Pocket`, `Cracks`) | `player.py` | change the item | new: find the sign a person would look at |
| The rule | `WoodPlayer` | rewrite | rewrite |
| Test runner, retries, simple players, verdict | `play.py`, `batch.py` | change the score | change the start and the score |
| Filming, also in slow motion without a graphics card | `film.py`, `--speed 0.5` | keep | slow motion needs a game setting |

`devtools/luanti_wood/` itself is **frozen** with its final test: copy it, don't change it.

## The exact commands of the Luanti player
```bash
D=.dev-data/luanti-wood; T=devtools/luanti_wood; PY=.venv/bin/python
# round 1: pictures with labels (one worker per group of worlds, up to 4 side by side), then the first eyes
$PY $T/record.py --seeds 1001-1015 --out $D/train --worker 0      # the same for more worlds, --worker 1, 2, 3
$PY $T/record.py --seeds 2001-2005 --out $D/check --worker 0 --places 5 --per-place 11
$PY $T/eyes.py train --data $D/train --check $D/check --out $D/eyes-tmp --epochs 12 --batch 16
# round 2: the AI plays in other training worlds and keeps its own views, labelled by the game; then train again
$PY $T/play.py starts --seeds 1061-1099 --out $D/train-starts.json
$PY $T/play.py run --player ai --weights $D/eyes-tmp/eyes.pt --starts $D/train-starts.json --keep-pictures --keep-every 0.45 --out $D/own1
$PY $T/eyes.py train --data $D/train $D/own1/pictures --check $D/check --out $D/eyes-v1 --epochs 12 --batch 32
```

**Round 2 matters:** a player stands with its nose against a trunk, looks up into the leaves and down at stumps. Pictures
taken from random spots hardly show that. Letting the AI play and labelling what *it* sees fills the gap.

All 4,711 pictures are kept in the owner's private archive (`ruslanmv/ai-video-studio-media`,
`archive/play-videos/luanti-wood/2026-12-25/training/`).

## Settings that worked
- Pictures 256 x 144, five kinds + distance, 12 epochs, start from ImageNet weights. In new worlds: trunks F1 0.92.
- 10 decisions a second. Three games fit side by side on 4 CPU cores, films included.
- 20 practice worlds and 20 final worlds, never mixed with the training worlds.

## Traps we fell into
- **A key was still pressed** from the game before → `release_all()` at every start.
- **Mouse moves got lost** and the AI forgot where it was looking (up to 60 degrees wrong) → one move per game picture.
- **It dug itself into a hole** → never punch below your own feet.
- **It punched grey stone that looks like bark** → wood cracks, stone doesn't: check for cracks, then leave.
- **The pocket bar is see-through** → watch the numbers and icons, not the whole bar.
- **Clever extra rules made it worse** (cliffs, "walk to the light") → test every rule on all practice worlds.
- **The disk filled up during the final test** → `df` first. Note and repeat only runs without a score.
- **The download didn't run at first** → play one game from the finished package, outside the repository.

More in [lessons-learned.md](lessons-learned.md).

## From the shooter (`devtools/luanti_shooter`, 2026-12-26)
- **Did my step really happen?** Walls stop you, and then the map in the head is wrong. `steps.py` compares two pictures: full step, only
  one direction (sliding along a wall), or no step. Without it the position was 50 to 130 blocks off.
- **Friend or enemy is a second look:** first find people, then cut out each one and look at the sleeves with a small extra network.
- **Not sure? Don't shoot.** Vote over several looks. In 20 test games it never hit a friend.
- **Film slowly, play back fast:** without a graphics card, slow down the whole world (`play.py --speed 0.25`). The film is smooth in
  Full HD, and the AI gets as many looks per second of the game as normal.
- **Seeing well is not enough:** it failed its test (11 of 20) because it got lost. Test the way-finding alone before the whole game.

## Package, page and publish
`package_player.py` and `card.py` in `devtools/luanti_wood/` show how (not copied: write them for your game). If the network
has a new shape, add it to `load_bundle` (`src/bot_mmorpg/plugins/ai_training/export.py`), like `gameplay/luanti_eyes.py`,
with a test. Publish with `devtools/model_store/admin.py publish ... --also play_manifest.json --also code`; add
`--not-in-store` while released apps can't load it. Only after the owner says yes.

## The video
In [AI Video Studio](https://github.com/ruslanmv/ai-video-studio): `tools/luanti_hud.py` (glowing outlines, keys, counter),
`tools/luanti_scenes.py` (what the AI sees, wall of all test worlds), `tools/luanti_wood_tutorial.py` (the whole video from a
plan). Recipe: `docs/VIDEO_RECIPES.md`, example plan: `examples/play-videos/luanti-wood/plan.json`.
