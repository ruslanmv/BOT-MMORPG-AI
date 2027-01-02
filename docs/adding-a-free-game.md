# Adding a free game (for Claude Code sessions)

For a downloadable player, follow the [playable model factory](playable-model-factory.md)
to record teacher actions, check paired trials, and publish the player and tutorials.

> **First-person game (block world, exploration)?** Start from the [first-person AI kit](first-person-ai-kit.md): working
> eyes, mouse, keys, test runner and filming from the Luanti wood player.

How the test-world models were made, step by step, with the problems we hit.
Development only: nothing here ships to players.

## 1. Pick a game and an honest label

- Free and open source, from the distribution (`apt`) or pip, run offline under Xvfb.
- The answer for every picture must come from the **game itself or from what the
  script controls**, never from a person or a guess. Examples that worked:

| Game | Label | Where the truth comes from |
|---|---|---|
| SuperTux | ice / forest / night | the level file's world folder |
| OpenTTD | climate | the config that started the map |
| Luanti | block under the crosshair | a server-side Lua mod (raycast) |
| Endless Sky | screen | the screen the script opened with a hotkey |
| Widelands | map theme | `theme=` in the map's `elemental` file |
| FlightGear | bank left/level/right | the simulator's roll angle |

- Avoid labels that only tiny details show (Wesnoth factions failed: units were a
  few pixels).

## 2. Write the recorder `devtools/sim_games/<game>_run.py`

Copy the closest one (`stx_run.py` for level files, `ottd_run.py` for config-started
maps, `es_run.py` for hotkey screens, `wl_run.py` for maps opened in an editor).
Every recorder:

- starts its **own Xvfb display** and its own HOME/config folder;
- writes `truth.jsonl` rows with **`frame`** (file name) and **`episode`**
  (level/map/game id) plus `scene` (the label), and a `summary.json` at the end;
- has `frames --split train|test` (or `--seed`) so **train and test use different
  levels, maps, worlds or star systems**; split by a stable hash of the name, and
  make sure every label appears in both splits (see `wl_run.maps`);
- **skips pictures that can't be labelled**: black loading/death screens, views off
  the map edge, open water, help dialogs (`usable()` / `mostly_water()`).

Then register it: `SIZE`, `BLOCK`, `SCENE_CLASSES` in `train_from_sim.py`; a case
in `setup.sh`; an entry in `catalog.json`; optionally `factory.py` and the connector;
and a label test in `tests/test_sim_games_labels.py`.

## 3. Check the pictures before training

Make a contact sheet of 8 frames with their labels and **look at it**. We caught:
help windows on top of the map, "landed" shots taken while still flying,
black frames before a map finished drawing, wrong faction ids.

## 4. Train, test on fresh data, publish

```bash
.venv/bin/python devtools/sim_games/train_from_sim.py <sim> .dev-data/sims/runs/<train> --dataset-id <id> --effort balanced > train.log
.venv/bin/python devtools/sim_games/batch/fresh_eval.py <sim> <test-run> --log train.log --label <id>
python3 devtools/sim_games/batch/card_images.py <test-run> a,b,c,d .dev-data/sims/hf/<repo-name> --cover <game>
HF_TOKEN=... .venv/bin/python devtools/model_store/admin.py publish <bundle> --name autoteach-<x> ... --audience dev
HF_TOKEN=... .venv/bin/python devtools/model_store/admin.py approve ruslanmv/autoteach-<x> --audience dev
```

- Publish only if the gate accepted it **and** fresh macro-F1 ≥ guessing + 0.10.
- **Every model gets an evidence video** (30-60 s on the fresh recording):
  `demo_video.py <sim> <test-run> local/model .dev-data/videos/<name> --bundle <bundle>`
  (the factory does this automatically for passing models). `admin.py publish` refuses
  a model without `--video` and uploads it as `evidence.mp4`.
- Write the honest fresh score on the card, including the weak answers.
- If a retry is rejected by the gate, keep the old model; don't loosen the gate.
- Then: Game Library card (`docs/games.html`), row in `docs/which-model.md`, line in
  `docs/claude-session-handoff.md`, evidence video
  (`batch/make_model_videos.sh` → `batch/upload_model_videos.py --cards`).

## Gotchas we hit

- **Freeciv refuses to run as root**: it needs a separate local user.
- **Endless Sky ignores mouse clicks under Xvfb**: drive it with hotkeys and write
  your own plain-text save (see `es_run.write_save`).
- **Hedgewars games start only through its Qt frontend**: skipped.
- **Widelands `--scenario` needs map scripts**: open maps with `--editor=<map>`,
  then `space` (building hints off) and `g` (grid off).
- **Some games need their config dir to exist first** (Endless Sky `-c dir/`, Widelands HOME).
- **Two Luanti/Minetest instances**: pass `--port`; the config value is ignored with `--go`.
- **Shell loops**: a `while read` loop that runs a program must give it `< /dev/null`,
  or the program eats the list. A `pgrep -f pattern` wait loop matches its own
  `sh -c` command line if the pattern is in it.
- **Long runs**: wall-time limits (balanced 30 min, advanced 60 min) can be hit when
  the CPU is shared; don't run two trainings at once.
- **Class imbalance**: the loader caps each answer at 2x the rarest; raise the ratio
  per game in `load_rows` when one answer is rare (Luanti, SuperTux).
