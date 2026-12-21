# Game queue (owner's order, 2026-12-19)

**Focus changed (owner, 2026-12-19):** online multiplayer automation where bots are allowed
(see CLAUDE.md). New videos and model publishing are paused unless the owner asks. First online
candidates: Screeps (programmable MMO; local server works, `docs/screeps-feasibility.md`), Battlesnake (local engine works, `docs/battlesnake-feasibility.md`), MIT Battlecode, Robocode Tank Royale, Lux AI,
and our own servers for OpenTTD / Warzone 2100 / Wesnoth / Luanti. Each needs a check of its bot
rules and official API, a local test first, and the owner's OK before going online.

Every game: check it runs in the sandbox (CPU only, no GPU, ~8 GB disk free), find an official or
research interface, write the pass rule first, test once on new maps/seeds, report honestly.
Free and open source; online only on bot-competition platforms that allow bots (CLAUDE.md).

## Now
| # | Game | Task | Status |
|---|---|---|---|
| 1 | Warzone 2100 | Strategy picker (which AI playstyle vs an opponent) | running (`docs/wz2100-strategy-picker.md`) |
| 2 | Battle for Wesnoth | Faction picker (counter-pick) | queued (`docs/wesnoth-faction-picker.md`) |
| 3 | Hedgewars | Feasible (whole bot game ~17 s headless, winner printed); task proposal: learned bazooka shot | rule next (`docs/hedgewars-feasibility.md`) |

## From the owner's research list (order to be refined by sandbox checks)
| Game | Why | Interface | First check |
|---|---|---|---|
| Mindustry (blocked for now, `docs/mindustry-feasibility.md`) | Top new pick (4.8/5 itch.io, ~30k GitHub stars), factory + tower defence | headless server + scripting (Java) | server jar size, Java, headless speed |
| Craftium / VoxeLibre | 3D voxel survival research env (Luanti based) | Gymnasium | pip install, CPU frame rate |
| SuperTuxKart soccer | Car football with pystk2 (not driving; driving retries stay dropped) | pystk2 soccer mode | soccer state in pystk2 here |
| Google Research Football | Real 3D football for AI research (repo archived) | Python | build on Ubuntu 24.04 / Python 3.13 |
| DareFightingICE | Fighting-game AI competition | Python + Java | Java, headless mode |
| Lux AI Season 3 | Strategy game made for AI agents | Python/JAX | pip, CPU speed |
| Speed Dreams | Realistic racing, robot drivers | C++ robots | not in apt: download size |
| TORCS | Racing sim with robot interface | C/C++ (+ Python wrappers) | apt, headless race |
| SlimeVolleyGym | Tiny self-play volleyball | Python (old Gym) | pip + Gymnasium wrapper |
| Godot RL Agents games | Modern small 3D games made for AI | Python | env download size, CPU speed |
| The Powder Toy | Physics sandbox (98% Steam) | Lua | custom challenge + score |
| Unciv | Civ-like, big mobile audience | Kotlin simulation | build effort |
| Neural MMO 2.0 | Many-agent world | Python | pip, Python 3.13 |
| **Online bot platforms** (bots allowed) | | | |
| Battlesnake | Free online bot competition | HTTP API + local engine | local engine first; online entry needs owner OK |
| MIT Battlecode | Robot-team strategy competition | Java/Python | local matches first; check eligibility |
| Robocode Tank Royale | Tank bot battles | bot API, headless runner | local runner first |

Already done or covered: SuperTuxKart (published), OpenTTD (G09 pass), Crafter, ViZDoom, CarRacing,
MiniGrid-like worlds. Too heavy here: Beyond All Reason, Zero-K; Xonotic experimental; 0 A.D. in
progress (varied fights running).
