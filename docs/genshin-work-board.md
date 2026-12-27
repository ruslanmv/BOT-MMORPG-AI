# Genshin explorer: who works on what

The owner asked for this on 2026-12-27, so that no two sessions build the same thing. **Look here before you start, and change your own rows only.**

**How it works**
1. One row, one owner. To start something new: add a row with "started", push it, and tell the BOT session. If a row exists already, ask its owner.
2. Change a file only if it is yours below. Need a change in another's file? Send its owner the lines.
3. The BOT session (orchestrator) merges everything into one branch for the PC. The PC pulls only that branch.
4. Finished work gets its commit and its numbers here.

**Sessions:** BOT = orchestrator in the cloud. PC = local session on the owner's Windows PC, the only one that touches the game. Studio = AI Video Studio session in the cloud.

| Work | Owner | State | Branch or commit |
|---|---|---|---|
| Walking explorer, safety, compass use, keys, helper, calibration, merging | BOT | working | `feature/outdoor-walk`, PR 421 and 422 |
| Route after a long fight, scored test on areas 9001-9010 | BOT | working | - |
| Live runs, numbers from them, private pictures | PC | waits for the owner's calibration check | `codex/outdoor-map-real` |
| Pretend world and comparisons | Studio | working | `outdoor-map-review` |
| **Obstacle detector 1: free labels from the walk, checker** | **Studio** | **done and tested in the pretend world, 2026-12-27** | `outdoor-map-review`, folder `devtools/outdoor_obstacles/` |
| Obstacle detector 2: one call in the walking explorer that hands over each look | BOT | ready to take: `devtools/outdoor_obstacles/drive_explore.patch` | - |
| Obstacle detector 3: collect at least 1,000 labelled pictures from 5 areas | PC | proposed, after a safe live run | stays on the PC |
| Obstacle detector 4: training and test scripts | Studio | proposed | - |
| Obstacle detector 5: use it when choosing a way | BOT | proposed | - |
| Enemy detector: report and walk around | BOT | planned | plan in [genshin-toolbox.md](genshin-toolbox.md) |
| Tree, plant and chest detector, picking up | Studio | later, after the obstacle detector | - |
| Caves with the maze memory | BOT | later | - |

**Files**

| Owner | Files |
|---|---|
| BOT | `devtools/outdoor_map/` except the two lines below, `devtools/pc_control/`, the connector |
| Studio | `devtools/outdoor_map/pretend.py`, `tests/test_outdoor_pretend.py`, `devtools/outdoor_obstacles/`, `tests/test_outdoor_obstacles.py` |
| PC | what it is asked to do live; changes to code go through BOT |

**Areas of the pretend world:** 1-240 are used up for tuning. 9001-9010 belong to the BOT session's scored test: do not open them.
