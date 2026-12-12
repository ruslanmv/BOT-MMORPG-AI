# Test worlds (development only)

Free, open-source simulators used to test BOT-MMORPG-AI and GamePilot with a
moving, GTA-like game. **Never shipped to players**: not in the Python package,
not in the desktop installer. Data and installs go to `.dev-data/sims/` (git-ignored).

Bots may drive these local simulators. They never send input to GTA V/VI, a
console, or any online server.

```bash
devtools/sim_games/setup.sh metadrive          # once, a few minutes
xvfb-run -a -s "-screen 0 1280x720x24" .dev-data/sims/venv-metadrive/bin/python \
  devtools/sim_games/metadrive_run.py frames --steps 300 --every 5 --out .dev-data/sims/runs/md1
```

Claude Code: use the connector tools `sim_catalog`, `sim_setup`, `sim_frames`.
`catalog.json` lists the candidates; `metadrive` (GTA-like driving) and `flare`
(MMORPG-like screen) are wired up.

| Mode | What it does |
|---|---|
| `frames` | Saves every Nth driver's-view picture plus `truth.jsonl`: speed, steering, route progress, crashes, whether a car is close ahead (our lane or the next), and nearby cars |
| `window` | Opens a 1280x720 window and keeps driving, so GamePilot's screen capture can watch it |

Measured here (Linux, no GPU, Xvfb + Mesa software rendering): about 1 s per step.

## Flare (MMORPG-like)

```bash
devtools/sim_games/setup.sh flare     # apt: flare-game xdotool imagemagick xvfb
python3 devtools/sim_games/flare_run.py frames --rounds 20 --out .dev-data/sims/runs/flare1
```

Starts Flare offline on its own virtual screen, loads the character saved in
`flare_profile/` (made here; skips the intro), walks around and opens one panel
at a time. Each screenshot's label is the panel the script opened: `walking`,
`inventory`, `character`, `powers`, `log`, `game_menu`. Flare is installed from
the system packages or flarerpg.org; this project never redistributes it.

## Model factory (Claude Code connector)

The simple way, one job in the background:

```text
factory_status                              every game: installed, current model, published
factory_start {sim, mode: "make"}           record + train + test on a fresh recording
factory_start {sim, mode: "optimize"}       try to beat the current model (bounded: 2 trainings)
factory_job   {job}                         progress, gate, fresh score, ready_to_publish
```

The same from a shell: `.venv/bin/python devtools/sim_games/factory.py make crafter`.
A model is "ready to publish" only if the gate accepts it, it beats guessing by 0.10
macro-F1 on a fresh recording with a new seed, and (when optimizing) it beats the
current model on those same fresh pictures.

Step by step, when you need control:

```text
sim_setup    {sim}                         install a test world
sim_frames   {sim, name, steps, seed}      record frames + truth (training run)
sim_frames   {sim, name, steps, seed: new} record a separate test run
sim_train    {sim, runs: [train run]}      train with AutoTeach (gate decides)
sim_eval     {sim, bundle: job id, runs: [test run]}   score on unseen data
model_publish {..., confirm: true}         admin: publish ruslanmv/autoteach-...
model_approve {repo_id, confirm: true}     admin: put it on the approved list
store_search {query}                       what players see (Official or not)
```
