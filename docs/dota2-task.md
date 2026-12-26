# Dota 2: our team-fight bot scripts vs Valve's bots in local lobbies (draft rule, 2026-12-24)

Dota 2 (Valve, free to play) is installed on the owner's PC in `H:\SteamLibrary` (external games drive, owner
2026-12-24). Rights category: **research_only** (devtools/next_games/rights.py): we develop and test locally; nothing
about Dota 2 is published (no model, no video) unless the owner approves the exact material, and CLAUDE.md never allows
publishing a commercial game's model.

## Rules of play

- **Local lobbies only** (Custom Lobby, server location Local Host, all ten slots bots). Never matchmaking, never
  ranked, never anyone else's games. Valve's own bot scripting API only (Lua in
  `game/dota/scripts/vscripts/bots/`); no memory reading, no input injection, nothing that touches VAC.

## Our bot (v0)

`devtools/dota2/bots/` (copied into the game by `python devtools/windows_pc/prepare_game.py dota2-install-bots`):

- `mode_team_roam_generic.lua`: team-fight mode: focus the weakest enemy hero in range, join a fight only with three
  or more allies near.
- `mode_retreat_generic.lua`: retreat below 30 % health.

Everything else (laning, farming, items, pushing) stays Valve's default bot logic. v0 is hand-written, like the
first StarCraft II bot; a learned part (from logged games) can come after v0 passes or fails honestly.

## Rule (written before any match; to be confirmed by the command center)

- Our side: Radiant with "Local Dev Script" (our files). Opponent: Dire, Valve's default bots at **Hard**.
- Baseline first: Valve default bots on both sides (no files in `bots/`), Hard vs Hard, 6 lobbies, to measure the
  Radiant/Dire side bias.
- Design: up to 10 lobbies to tune (hero line-ups 1-10, logged), changes recorded here with the result of each.
- Freeze: sha256 of every file in `devtools/dota2/bots/` written here before the final.
- Final (run once): 10 lobbies with hero line-ups never used in design.
- **PASS if our scripts win at least 6 of 10 against Valve Hard.** A fail is recorded as a fail.

## Results and evidence

The winner comes from the console log (launch options `-console -condebug` write `game/dota/console.log`); each
lobby can be recorded with `devtools/windows_pc/game_record.py --title "Dota 2"`. Results go to
`docs/dota2-results/` (private material stays in the private handoff dataset).

## Progress log

- 2026-12-24: Dota 2 found by `prepare_game.py status dota2` (Steam library list), bot scripts copied into
  `H:\SteamLibrary\steamapps\common\dota 2 beta\game\dota\scripts\vscripts\bots`. Rule drafted.
- 2026-12-24: how a lobby works on this PC: PLAY DOTA > Custom Lobbies > Create; Server Location Local Host; Bot
  Settings: Fill Empty Slots With Bots, Hard, Default Bots (both sides); don't use Edit afterwards (it reset bots to
  NONE); the owner leaves the team slots through Toggle Broadcast Channels > join a channel (Spectators stays NO).
  The match log is console.<match_id>.log next to console.log; the winner line is "Match signout: ... Winning team = N"
  plus "winning_team: DOTA_GC_TEAM_GOOD_GUYS|BAD_GUYS".
- Baseline game 1 (match 9165350928): Dire won in 42:04, kills 29-26 (docs/dota2-results/baseline-valve-hard.jsonl).
- 2026-12-24: game_record.py films a screen rectangle, not the window's own pixels: the game 1 video shows the owner's
  desktop (other app windows were in front), so it is unusable and stays private on E:. Baseline games are not
  recorded (the result comes from the log). Our bot's games are filmed only with --on-top while the owner is not
  using the PC. devtools/dota2/watch_lobby.py finds each new match log and writes its result line.
- 2026-12-24: the PC worker can make a lobby itself with computer use (owner allowed it): Dota accepts only real mouse
  input, so it needs full-screen control for about a minute. Path: PLAY DOTA > Custom Lobbies > + CREATE (Dota
  remembers the last settings: Local Host, Hard/Hard, Fill Empty Slots) > the broadcast panel opens > NEW CHANNEL
  (joins it, both teams empty) > START GAME. Then release full control; watch_lobby.py scores the match from its log.
