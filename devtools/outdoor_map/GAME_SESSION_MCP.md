# Design: one connector for live game sessions (2026-12-27)

The owner asked for a plug-in in our connector (`devtools/claude_connector/server.py`, `bot-mmorpg-dev`) so that an AI
coder can start a game session and do everything we did by hand today with a few tool calls: see, move, map, record,
train and test, with stuck and wall detection and every safety check built in. This is the design; nothing below is
built yet unless it says so.

## What we want to achieve
An AI coder (Claude Code, Codex, any OllaBridge vision model) opens a session on the owner's PC and says, in effect:
"explore this area for ten minutes and bring back the map", "record five walks from A to B", "train the walker on them and
test it on new starts". The connector does the fiddly parts in fast local code; the AI only decides.

## What was tried today, and what it taught
| Tried | Result | Lesson for the design |
|---|---|---|
| pc_* tools from a normal session | Genshin ignored every key: it runs as administrator | an **administrator helper** is needed; the owner approves it once (built: `pc_control/host.py`) |
| keys with a controller connected | ignored; keyboard mode fixed it | the session must **check the input mode** and tell the owner |
| automatic minimap finders | missed on 2 of 2 real pictures | **one calibration per layout**, measured once, confirmed by the owner (built) |
| health bar | numbers cover the middle | read the fill from the top and bottom rows: 49.5% read, 49.3% true (built) |
| matching the real minimap | a walk measured, a camera turn = no move | the map engine works on real pictures (built) |
| holding S | walked into a lake | **look before walking**: water ahead on the minimap (built) |
| fixed key directions | the camera turns by itself | read the **camera direction** from the minimap cone every step (built) |
| walking into rocks | started to climb | detect the climbing HUD, let go, step back, mark the way blocked (built) |
| 1.5-second steps | covered only a few metres | longer steps on a clear road, keep the direction, never straight back (built) |
| one screenshot per step | ~1 s per step, the AI waits | a **continuous local loop** with its own 10 Hz picture stream, the AI only gets summaries |

## The tools (proposed)
All of them only for the game the owner named on that PC (`BOTMMO_PC_GAMES`, `BOTMMO_PC_CONTROL`), single player, logged.

| Tool | What it does |
|---|---|
| `game_session_start` | checks the switch, starts the administrator helper (Windows asks the owner), finds the window, reports input mode and window size |
| `game_session_stop` | lets go of every key, stops the helper (also the Pause key, 12 quiet hours, 15 minutes after the game closed) |
| `game_calibrate` | finds or loads the layout, draws the overlay for the owner, saves it after the owner says yes |
| `game_state` | one call, no picture needed: position on the map, camera direction, health, mode (walking, swimming, climbing, menu, loading, fight), road and water around, stuck or not; a small picture only when asked |
| `game_move` | "go 45 degrees for 3 seconds" in compass terms; turns keys into the right ones for the camera; refuses when water or a drop is ahead |
| `game_explore` | runs the explorer as a background job (steps, time limit, area limit); returns a job id |
| `game_job` | progress and result of a job: steps, distance, why it stopped, the map picture path |
| `game_map` | builds or loads the map from the session's recordings; returns size, routes, unexplored exits, picture |
| `game_route_record` | walks a known route smoothly and films it with exact key labels (uses `route_walk.py`) |
| `game_train` / `game_test` | the existing trainer and the honest test (new starts, written rule first), as background jobs |

## Detectors in the local loop (fast, no AI model)
| Detector | How | Action |
|---|---|---|
| **Stuck** | keys held but the minimap position moves less than 1 pixel in 1.5 s | mark that way blocked from here; try the next best; after 3 ways, step back |
| **Wall** | stuck, and the scene picture hardly changes while walking (optical flow near zero) | same as stuck, plus remember the wall on the map |
| **Climbing / swimming / gliding** | the corner with the skill keys changes to that mode's keys (template per mode) | climbing: let go and step back; swimming: turn to the nearest land on the minimap; gliding: wait |
| **Water or a drop ahead** | minimap colours along the planned way; later a depth cue from the scene | choose another way |
| **Health falling** | health bar read every picture | stop exploring, report "an enemy?"; later: fight or retreat |
| **Menu, dialogue, loading, chat** | HUD missing, a big panel, a black picture | let go of everything; wait; never press keys into a menu or a chat |
| **Lost** | the minimap cannot be matched for 2 s | stop, ask for a look around, never draw a line across |
| **Enemy** | not built: needs marked pictures; first try a vision model through OllaBridge on a few pictures a minute | report only, until a detector passes its own test |

## How fast it can be
One picture stream at 10 a second runs in the helper's process: minimap matching (~10 ms), health and mode (~2 ms),
colour checks (~2 ms). Decisions every 0.3-0.5 s. The AI coder calls `game_state` or `game_job` only when it needs to
decide something, so a ten-minute exploration costs a few calls instead of hundreds of screenshots.

## Safety, the same for every tool
Only the named game; only while its window is in front; never Alt or the Windows key; never chat, shops or purchases;
never co-op or anything with other players; a Stop that lets go of every key at once; if the game ignores the keys, stop;
never work around the game's protection; nothing of the game leaves the PC except numbers.

## Steps
1. Move the explorer's loop into the helper process (one picture stream, no screenshot per step); add `game_state`. Test: 10 Hz for 10 minutes, no stale picture.
2. Stuck and wall detectors with their own tests on recorded walks (a wall walk, a free walk): no false "stuck" on the free walk.
3. `game_explore` / `game_job` / `game_map` in the connector, with tests that need no game (fake helper).
4. Swimming recovery and the mode templates per game, from short recordings.
5. A vision model through OllaBridge for enemies and quest markers, scored on marked pictures before it may act.
