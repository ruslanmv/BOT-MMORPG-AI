# Quick probes (dev only)

Small scripts used once to learn how a game's interface behaves before writing its task. Kept so
a new session doesn't have to rediscover the same facts; each prints what it learned.

| Script | What it checked |
|---|---|
| `sc2_smoke.py` | StarCraft II headless package + python-sc2 start a game (needs `SC2PATH`, `Maps` symlinked to `maps`) |
| `sc2_replay.py` | saving a replay from a python-sc2 game |
| `zad_probe.py` | 0 A.D. RL interface (pyrogenesis `--rl-interface`) answers and runs a scenario |
| `nmmo_probe4.py` | Neural MMO tile materials (passable / habitable) |
| `lux_probe.py` | Lux AI S3 gym env reset time and observation layout |

Batch scripts live next to each game (`devtools/sc2/batch/run_games.py`, `devtools/kore/sweep.py`,
`devtools/sim_games/batch/`, `devtools/xonotic/`, `devtools/video_handoff/`, `devtools/windows_pc/`).
