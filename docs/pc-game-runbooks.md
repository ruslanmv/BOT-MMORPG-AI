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
