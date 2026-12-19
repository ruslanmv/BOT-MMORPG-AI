# Screeps — local private server feasibility (2026-12-19)

Screeps is an online MMO where every player's units are run by code the player writes: bots are
the game. The official online world needs a paid game licence (over our $0 limit), so we start on
a **local private server** built from the open-source Screeps server packages.

Setup (`devtools/screeps/`, dev only, not shipped):
```
cd devtools/screeps && npm install && node smoke.js
```
- `screeps-server-mockup` 1.5.1 runs a headless server that our script ticks directly, with no
  Steam key (the normal private server asks for one).
- **Version pin needed:** `@screeps/engine` 4.4.x (Nov-Dec 2026) needs `driver.terminalNodes`,
  which the newest published `@screeps/driver` (5.3.0) does not have: every room crashed with
  "Cannot read properties of undefined (reading 'findNodePosition')" and no actions happened.
  `package.json` pins `@screeps/engine` to `~4.3.4` through npm `overrides`; then rooms process
  without errors.
- Node 22, install ~207 MB. Speed here: about **4 game ticks per second** (300 ticks ≈ 74 s).
- `smoke.js` adds a bot to a stub world (room W0N1): it spawns workers, harvests and upgrades the
  room controller, and logs counts every 50 ticks. Verified: workers spawn and carry energy.

Next: a bounded task with a rule written first (for example controller progress by tick 1500 on
new rooms, our bot vs a naive bot and an idle player), then playing against other bots on the
local server. Going to any public Screeps server needs the owner's OK.
