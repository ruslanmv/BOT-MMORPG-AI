# Free games our AI can play — plan

BOT-MMORPG-AI grows from a **model maker** into a **model maker and player**: it trains
an AI for a game, and it also runs that AI so it plays the game on your PC.

![SuperTuxKart 1.5 running inside the Claude Code sandbox, the built-in AI driving](images/free-games/supertuxkart-sandbox.jpg)

*SuperTuxKart 1.5, rendered on a CPU-only cloud sandbox (no graphics card), with the
game's own AI driving. Art: SuperTuxKart team, CC-BY-SA.*

## The two-speed brain

| | Fast keys (our models) | Smart brain (OllaBridge) |
|---|---|---|
| What | Small models made with AutoTeach | Big AI models through one gateway |
| Speed | a few milliseconds per picture, on CPU | about 1 to 6 seconds per answer |
| Where | On the PC, offline | OllaBridge Local (Ollama) or OllaBridge Cloud (OpenAI, Anthropic, Gemini and others) |
| Good at | Seeing and acting in real time: steer, aim, dodge | Plans, advice, turn-based moves, labelling pictures, talking |
| Measured | 97–99% on new recordings in the test worlds | Scene questions 90% right; picking fast actions only 9/20 |

Real-time play always runs on the fast keys. OllaBridge is the one gateway for the
smart brain, so a game works the same with any provider the player chooses. Cloud
use needs the player's consent; free routes first; the cost ceiling stays $0 unless
the owner says otherwise.

## Rules (these never change)

- Only **free games whose licence allows it** (open source, or free with an AI/bot
  interface the makers provide). We credit each game and keep its licence terms.
- The AI plays **offline**: against the computer, or on a private server on the
  player's own PC. Never on public online servers, never around anti-cheat.
- Models for commercial games (GTA, Genshin Impact, …) are **never shared**. Players
  may train their own, on their own PC, for single-player modes only. Online-only
  games whose rules forbid automation (Genshin Impact) are out of the AI-plays list.
- The retro test worlds in `devtools/sim_games/` stay **dev**: visible under
  🧪 Test worlds, never among the recommended games.

## The game list

Checked on 2026-12-12. "Runs here" means it ran in this CPU-only sandbox.

### Wave 1: start now

| # | Game | Genre | Licence | Bot interface | Runs here | First AI that plays | Smart brain role |
|---|---|---|---|---|---|---|---|
| 1 | **SuperTuxKart 1.5** | Kart racing | GPL-3 code, CC-BY-SA art | `pystk2` / `pystk2-gymnasium` (race state, controls) | ✅ 40 steps/s, full graphics | Drives laps from the picture alone | Item tactics, race commentary |
| 2 | **0 A.D.** | Real-time strategy | GPL-2 code, CC-BY-SA art | Official RL interface (`--rl-interface`, Python `zero_ad`) | Ubuntu package exists (3.2 GB), not run yet | Unit micro: fight, retreat | Build order and strategy |
| 3 | **Luanti + VoxeLibre** | Minecraft-like survival | LGPL/GPL code, CC-BY-SA art | Craftium (Gymnasium) | pip wheel missing here; needs a build | Gather, survive the night | Goals: "build a shelter" |
| 4 | **Godot RL example games** | Small modern 3D games | MIT (some assets CC-BY) | `godot-rl` (prebuilt games from Hugging Face) | ✅ package installs | Ball chase, jumping, flying | — |

### Wave 2: next

| # | Game | Genre | Licence | Bot interface | Notes |
|---|---|---|---|---|---|
| 5 | **Speed Dreams** | Racing simulator | GPL-2+ code, Free Art Licence | Robot API (throttle, brake, steer) made for AI drivers | Realistic cars; needs a bridge to Python |
| 6 | **Unciv** | Civilization-like, turn-based | MPL-2.0 | Mod/AI hooks in Kotlin | Turn-based: ideal for an OllaBridge player |
| 7 | **Battle for Wesnoth** | Turn-based fantasy strategy | GPL-2 | Lua AI | Free on Steam (app 599390) |
| 8 | **OpenTTD** | Transport tycoon | GPL-2 | Official AI scripts (Squirrel) | Free on Steam (app 1536610) |
| 9 | **Veloren** | Open-world voxel RPG | GPL-3 | None; singleplayer runs a local server | Closest to an open-world RPG feel; heavy |
| 10 | **Ryzom Core** | A real open-source MMORPG | AGPL-3 code, CC-BY-SA art | Private server on your PC | The true "MMORPG" for BOT-MMORPG; big setup |

Steam app numbers were checked with Steam's store search.

### Flying (drones and planes), checked 2026-12-12

| Game | Licence | Runs here | Looks | Plan |
|---|---|---|---|---|
| **FlightGear 2020.3** | GPL-2 | ✅ ~12 fps on CPU under Xvfb (needs `dbus-run-session`), 35 s start-up, 0.25 s per screenshot; property tree over its loopback web server | Real flight simulator, whole-world scenery | Recording: "banking" model (bank left / level / bank right) from the chase view; fresh test at other airports and times of day (`fg_run.py`) |
| **PyFlyt** (drones + fixed-wing) | MIT | ✅ pip, ~160 steps/s | Basic (plain shapes on a checkerboard) | Test world only (dev), not a featured game |
| gym-pybullet-drones | MIT | ❌ no install for Python 3.11/3.12 here | — | skipped |

## Game Library page

`docs/games.html` (linked from a new section on the home page) is the Steam-like
catalog: a featured game with a video, a "Ready now" shelf (every downloadable model,
honestly marked 🧪 Test world while they come from test worlds), a "Coming soon"
shelf of good-looking free games, genre filters and 3 steps. Every card links to the
game's official site (or its free Steam page) and to the model on Hugging Face. It
goes live at ruslanmv.com/BOT-MMORPG-AI/games.html when `ultimate` is merged.

## The player ("Play" mode)

1. **Pick a game and a model** from ModelHub → Download models (or your own).
2. **Connect** through the game's own bot interface (for example `pystk2`, the 0 A.D.
   RL interface, Craftium). Screen capture plus key presses only for allowed free games
   running on this PC.
3. **Play loop:** picture → fast key (local model) → controls, many times a second.
4. **Optional smart brain:** every few seconds, OllaBridge sees the screen and sets a
   goal or gives advice, shown on screen and spoken with SonicAgent.
5. **Safety:** an allowlist of games, an offline check, a big Stop button and hotkey,
   and nothing ever runs for commercial or online games.

## Steps

| Step | Done when |
|---|---|
| 1. SuperTuxKart recorder and track-following teacher | Frames + the teacher's controls recorded; labels checked by eye |
| 2. Student that drives from the picture | Passes the gate, then **finishes laps by itself** on tracks it never saw, faster than a simple baseline |
| 3. Play mode for SuperTuxKart in the app | Pick model → Play → the kart races; Stop works; tests for the allowlist |
| 4. Steam-like game catalog | Featured games with real screenshots, "Get the game", "Get the AI"; admin list on Hugging Face |
| 5. Smart brain hook | One OllaBridge call every few seconds; consent; free routes; shown and spoken |
| 6. 0 A.D., Luanti, Godot games | One playing model each, published **public** only with the owner's OK |

## Sources

- [Speed Dreams (Wikipedia)](https://en.wikipedia.org/wiki/Speed_Dreams), [Speed Dreams robots](https://sourceforge.net/p/speed-dreams/wiki/RobotsMain)
- [0 A.D. reinforcement learning guide](https://trac.wildfiregames.com/wiki/GettingStartedReinforcementLearning), [0 A.D. RL client](https://sources.debian.org/src/0ad/0.28.0-3/source/tools/rlclient/python/zero_ad/api.py)
- [pystk2-gymnasium](https://github.com/bpiwowar/pystk2-gymnasium), [pystk2](https://github.com/bpiwowar/pystk2)
- [Veloren](https://www.github.com/veloren/game/), [Veloren manual](https://book.veloren.net/print.html)
- [Ryzom Core](https://www.Github.com/ryzom/ryzomcore), [Ryzom Core wiki](https://wiki.ryzom.dev/)
- [Unciv](https://github.com/will-ca/unciv)
- [Craftium docs](https://craftium.readthedocs.io/), [Craftium paper](https://arxiv.org/abs/2407.03969v1)
- [Godot RL Agents](https://github.com/edbeeching/godot_rl_agents), [godot-rl on PyPI](https://pypi.org/project/godot-rl/)
