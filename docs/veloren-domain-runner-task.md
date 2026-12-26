# Veloren: the domain runner (clear one dungeon again and again) — plan and rule, written before any training

Owner's design (2026-12-26, relayed by the AI Video Studio session; approved: "Yes, send the Veloren plan to the BOT
session"): an AI clears one chosen dungeon or boss area again and again until a goal or a limit is reached, on **our own
Veloren server only**. Game: [Veloren](https://veloren.net/), GPL-3.0, 🟢 eligible. Nothing here touches a public server.

## What it does
1. **Enter** the dungeon (fixed start).
2. **Fight:** a skill rotation, skills when they are ready, switch target when one falls, dodge the boss's wind-up,
   pick the rotation up again after an interruption.
3. **Move:** follow waypoints, go around obstacles, get unstuck.
4. **Collect and count:** pick up the loot, check it against the server's own count.
5. **Repeat or stop:** at the goal or at a limit, then a summary: what was collected and why it stopped.
One recovery try when stuck or defeated, then it stops and says why.

## How it is built (reused, not new)
- **Mission Manager** (`src/bot_mmorpg/plugins/mission/`): tries, limits checked before every key press, saved progress,
  recovery, loot checks, report. A Veloren world plugs in with `reset / step / render / state`.
- **Event recognizer**: MobileNetV3 + causal TCN (passed in the mission world: macro-F1 0.78 on new worlds; wind-up
  0.91). Trained again on Veloren pictures for: boss wind-up, interrupted rotation, end of the fight, loot picked up.
- **Player network**: MobileNetV3 + causal TCN with a 3 x 3 picture map (passed farming in the mission world).
- **Recovery practice**: lessons from the student's own mistakes (the teacher says what it should have pressed), not
  only copies of good runs (that failed in Flare).
- **Inputs**: the screen and normal keys and mouse, as a player. The server's own commands and the headless player only
  set up runs and act as referee (position, kills, pickups). Never the game's memory. $0.

## Who does what
| Part | Where | Why |
|---|---|---|
| Headless player/referee (`devtools/veloren/questbot`), dungeon choice, teacher runs, recordings with per-step events, 30 fps capture for the videos | **Windows PC worker** | needs the Veloren source build and the graphics card (the cloud sandbox has too little disk for the Rust build) |
| Mission Manager world adapter, event recognizer and player training, benchmark, final test analysis | cloud sandbox (BOT session) | CPU training on the PC's recordings |

## The rule (fixed now; the dungeon and the human time are written in before any training)
On **10 new runs** (new seeds or start offsets never used for training), run once with the frozen player:
1. it clears the dungeon in **at least 8 of 10**, **and**
2. its **median clear time is at most 1.5 x a human's** (the owner's or the PC worker's own recorded clears), **and**
3. **at most 1 manual intervention per 10 runs**, **and**
4. **0 runs past the limit** (tries, time, actions), **and**
5. it clears **more runs than blind replay** of the same keys from a recorded clear.
Also reported whatever happens: clear rate, median clear time, interventions per 10 runs, loot checks.

## Before the rule is complete (to do first)
- Pick the dungeon: the closest low-level dungeon or camp to a fixed spawn in a fixed world seed, reachable on foot.
- Record the human time: 3 clears by a person; the median goes into rule 2.
- Then teacher runs, lessons, student, check runs, and only then the one final.
