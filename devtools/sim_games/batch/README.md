# Batch helpers for the test worlds (development only)

| Script | What it does |
|---|---|
| `stk_record_tracks.sh` | Records SuperTuxKart track by track (each in its own process, 3 at a time) so a crashing track loses only itself |
| `stk_record_karts.sh` | Records the "kart close ahead" data: 10 training tracks and the 6 held-out test tracks |
| `md_ai_labels.py` | Measures how well a free OllaBridge vision route labels MetaDrive pictures against the simulator's truth |
| `flare_ai_labels.py` | The same for Flare screens |
| `factory_mcp.py` | Calls the connector's `factory_start` over the real MCP protocol (live check) |
| `factory_live.py` | Live run of `sim_frames` → `sim_train` → `sim_eval` → `store_search` through the connector |

Shell scripts write logs to `$OUT` (default `/tmp/ui-checks`). OllaBridge scripts use the
paired device in `~/.config/botmmo/pair.json` and free routes only.

## Added 2026-12-13

| Script | What it does |
|---|---|
| `fresh_eval.py` | Score a trained bundle on a fresh recording, print the honest numbers and the publish rule, append to the factory scoreboard |
| `card_images.py` | 2x2 example grid for the HF card + Game Library cover from a fresh recording |
| `make_model_videos.sh` | 30-60 s evidence video for every published model (fresh recording, published model) |
| `upload_model_videos.py` | Upload the videos to `ruslanmv/bot-mmorpg-ai-videos` and link them from each model card (`--cards`) |

Recorders added tonight (in `devtools/sim_games/`): `stx_run.py` (SuperTux), `ottd_run.py`
(OpenTTD), `es_run.py` (Endless Sky), `wl_run.py` (Widelands), `wesnoth_run.py` (Wesnoth, model failed),
`mt_run.py` (Luanti). Smart Base: `base_benchmark.py`, `base_factory.py`,
`devtools/model_store/smartbase_admin.py`. Recipe: `docs/adding-a-free-game.md`.

## Added 2026-12-19
| Script | What it does |
|---|---|
| `fg_steady_batch.sh` | G03 steady flight: the frozen FlightGear model flies 3 seeds at 3 new airports through gusts (`BUNDLE=`, `LOGS=`) |
| `stk_truth_height.py` | SuperTuxKart "kart close" truth: how many labels change if karts on another level are ignored |
| `zad_rl_probe.py` | 0 A.D. RL-interface probe (start headless, load a scenario, count units, time 50 steps); `ZAD_SRC=` |
| `../../showcase/batch_all.sh` | Re-make every published model's 30 fps showcase video (local; upload is separate) |
| `../../battlecode/run_design.sh` | Battlecode: botmmo vs examplefuncsplayer on the 8 design maps, both sides |
| `../../screeps/bench.js` | Screeps local-server benchmark (`--seeds`, `--ticks`, `--players`) |
| `../../battlesnake/duel.py` | Battlesnake duels with the official rules engine (`--engine`, `--seeds`, `--opponent`) |
| `../hedgewars/hw_shots.py` | Hedgewars shot grid: place scenarios, fire every angle/power/wind, record hits and terrain |
