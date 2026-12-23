# PC runbooks: Rocket League and Dota 2 (next games 3 and 7)

These two games need the game client, which only runs on a Windows PC (Dota 2 also on Linux
with Steam and a GPU). The sandbox can't run them, so the work is split:
**the bot code and its tests are written here; the owner's PC runs the matches.**
Same honest-test process as every other game: rule first, design matches, freeze, one final
on new settings, record pass or fail. Offline and private matches only, never ranked or
public matchmaking.

## Rocket League + RLBot (game 3)

RLBot is the community framework for Rocket League bots. It plays in **local, offline
matches** against Psyonix's own bots. Before the first run, check rlbot.org's rules page that
this is still allowed.

1. Install Rocket League (free on Epic Games), start it once and close it.
2. Install RLBot from rlbot.org. Its installer sets up Python and the GUI.
3. In the RLBot GUI, add the Python starter bot and one Psyonix bot (Rookie / Pro / All-Star),
   then start a 1v1 match. RLBot starts the game in a local match.
4. Our bot: `devtools/rlbot/` (to be written here). It's a normal RLBot Python bot. It gets
   the car, ball and boost state each tick and returns throttle, steer, jump and boost.
   No screen reading, no memory reading.
5. Rule (draft, to fix before any design match): 1v1, 5-minute matches. Design: 10 matches
   vs Psyonix Pro on DFH Stadium. Final: 20 matches on 4 new arenas.
   PASS if our bot wins at least 60% against Pro.
6. Evidence: RLBot can save replays (the match's Replays folder). Send `.replay` files and
   the match log to the AI Video Studio session for the video.

## Dota 2 bot scripting (game 7)

Valve supports custom bot scripts written in Lua, in `game/dota/scripts/vscripts/bots/`.
They play in **local lobbies** (Create Lobby, fill empty slots with bots), never in
matchmaking.

1. Install Dota 2 (free on Steam).
2. Put our script folder (`devtools/dota2/bots/`, to be written here) in
   `...\steamapps\common\dota 2 beta\game\dota\scripts\vscripts\bots\`.
3. Create a lobby: server location Local Host, Radiant bots = local dev script,
   Dire bots = Valve's default bots at Hard.
   Add `-console` to the launch options to see the script log.
4. First experiment ("AI understanding team fights"): our team-fight logic (focus the weakest
   enemy in range, retreat under 30% health, join a fight only with 3 or more allies close)
   against Valve's default bots.
5. Rule (draft): design 5 lobbies; final 10 lobbies with new hero line-ups.
   PASS if we win at least 60% against Hard bots.
6. Evidence: lobbies can record `.dem` replays. Send them plus the console log.

## What the owner sends back

For each match: the replay file, the console or match log, and the result. Our side records
them in `docs/<game>-results/` like every other game, and freezes the bot (sha256) before
the final.

## Ready before you install (owner's PC, 2026-12-23)

**Install every new game on E:** (owner, 2026-12-23: E: has the space; C: is small). Everything that does not need the game or an account is prepared and tested. Check what is still missing with
`python devtools/windows_pc/prepare_game.py status all` (it finds each game where its official installer puts it).
Matches are always local and offline, against the game's own bots. Recording: `devtools/windows_pc/game_record.py`.

**Rocket League (RLBot v5).** Ready: our Python env `.dev-data/sims/venv-rlbot` with `rlbot` 2.0.0b58 (v5),
the striker ported to v5 (`devtools/rlbot/v5/bot.py`, decisions in `striker_logic.py`, tested without the game),
`match_1v1_vs_pro.toml` (1v1, DFH Stadium, 5 min, vs Psyonix Pro, replay saved) and `run_match.py`.
Your steps: 1) Epic Games Launcher, sign in. 2) Get Rocket League (free) and install it on E: (`E:\Epic Games`), start it once, close it.
3) Install RLBot v5 from rlbot.org (it adds `RLBotServer.exe`). 4) Tell Claude "Rocket League ready".

**Dota 2 (Lua bot scripts).** Ready: `prepare_game.py dota2-install-bots` copies `devtools/dota2/bots/` into
`dota 2 beta\game\dota\scripts\vscripts\bots\` (backs up what is there first).
Your steps: 1) Steam, sign in. 2) Steam > Settings > Storage > add drive E: (`E:\SteamLibrary`), install Dota 2 (free) there, start it once, close it. 3) Tell Claude "Dota 2 ready".
4) Launch option `-console`. 5) Custom Lobbies > Create: Local Host, Radiant bots = Local Dev Script,
Dire bots = Hard, fill with bots, Start.

**Beyond All Reason (Recoil engine).** Ready: `prepare_game.py bar-script` writes an offline AI-vs-AI skirmish
(`BARb` vs `SimpleAI`, we only spectate). The default map name and the `rapid://byar:test` game tag are untested until
BAR is installed: after install, `status` shows the engine and we pick a map that BAR downloaded.
Your steps: 1) Official installer from beyondallreason.info, install folder `E:\Beyond-All-Reason`. 2) Start BAR once and let it download the game
(no account needed for offline play). 3) Tell Claude "BAR ready".
