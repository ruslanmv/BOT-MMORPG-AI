# Hedgewars — feasibility (2026-12-19)

Hedgewars 1.0.2 (GPL-2.0, apt, https://hedgewars.org/), offline. Probe script:
`devtools/sim_games/hedgewars/aivsai.lua`.

- The engine `/usr/lib/hedgewars/bin/hwengine` runs a game from a Lua script with
  `--lua-test <script> --prefix /usr/share/games/hedgewars/Data --nosound --nomusic` (needs a
  virtual screen: `xvfb-run`). The script sets the map, seed and teams (`AddTeam`, `AddHog` with a
  bot level), and `onGameResult(clan)` prints the winner, then `EndLuaTest`.
- Speed: a whole bot-vs-bot game (~13 min of game time) ran in **~17 s**.
- Result is clear: `BOTMMO_RESULT winner_clan=<n>`.
- In 4 games (seeds a, b; bot levels 1 vs 5 swapped) clan 0 won every time, and with seed
  botmmo1 clan 1 won: the seed (map layout, turn order) matters more than the bot level in so few
  games, so any bot-level comparison needs many games per setting.

## Proposed task (rule to be written before training)
A learned **bazooka shot**: from the target's offset (dx, dy) and the wind, a small model picks
the angle and power. Data and truth come from the engine itself (Lua sets up a shot, reads where
it lands). Score: hit rate on new maps/seeds vs random shots and vs the built-in bot. Clear,
fun to watch, and a real skill rather than a picker.
