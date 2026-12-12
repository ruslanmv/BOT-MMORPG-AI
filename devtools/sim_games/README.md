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
`catalog.json` lists the candidates; only `metadrive` is wired up so far.

| Mode | What it does |
|---|---|
| `frames` | Saves every Nth driver's-view picture plus `truth.jsonl`: speed, steering, route progress, crashes, and whether a car is close ahead in our lane |
| `window` | Opens a 1280x720 window and keeps driving, so GamePilot's screen capture can watch it |

Measured here (Linux, no GPU, Xvfb + Mesa software rendering): about 1 s per step.
